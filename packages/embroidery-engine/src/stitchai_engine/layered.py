"""Local foundation layers and directional compensation, in design millimeters."""

import math
from dataclasses import asdict, dataclass, replace

from shapely import affinity, get_num_coordinates
from shapely.geometry import LineString, Polygon, mapping
from shapely.ops import unary_union

from .satin_coverage import measure_coverage
from .satin_generation import _result as regenerate_satin
from .satin_generation import generate_satin_from_explicit_rails
from .satin_models import SatinStitchConfig, stable_satin_id
from .stitch_generation import StitchSourcePath, generate_running_stitches
from .stitch_models import RunningStitchConfig, StitchPath
from .tatami import components, generate_tatami
from .tatami_models import TatamiFillConfig
from .tatami_validation import coverage_shapes


@dataclass(frozen=True)
class Settings:
    profile: str = "neutral"
    version: int = 1
    length: float = 2.5
    spacing: float = 2.0
    inset: float = 0.5
    zigzag_spacing: float = 3.0
    left: float = 0.0
    right: float = 0.0
    max_compensation: float = 1.0
    minimum: float = 0.5
    maximum: float = 7.0
    angle: float = 0.0
    relative_angle: float = 90.0
    top_angle: float = 0.0
    direction: float | None = None
    holes: bool = False
    max_stitches: int = 100000
    max_vertices: int = 20000
    max_paths: int = 2000
    density_cell: float = 0.5
    density_limit: int = 16
    center_walk_width: float = 5.0
    tatami_min_area: float = 25.0
    coverage: float = 0.95
    fill_pitch: float = 0.4
    fill_length: float = 3.0

    def __post_init__(self):
        if (
            self.profile
            not in ("neutral", "woven", "knit", "denim", "piqué", "fleece", "custom")
            or self.version != 1
        ):
            raise ValueError("unknown profile or version")
        for k, v in vars(self).items():
            if k in ("profile", "holes") or (k == "direction" and v is None):
                continue
            if type(v) not in (int, float) or not math.isfinite(v):
                raise ValueError("invalid " + k)
        if (
            not 0.3 <= self.fill_pitch <= 0.6
            or not 0.5 <= self.fill_length <= 4
            or not 0 < self.minimum <= self.length <= self.maximum
            or min(
                self.spacing,
                self.zigzag_spacing,
                self.density_cell,
                self.center_walk_width,
                self.tatami_min_area,
            )
            <= 0
            or min(self.left, self.right, self.inset, self.max_compensation) < 0
            or not 0 <= self.coverage <= 1
        ):
            raise ValueError("invalid geometry settings")
        if type(self.holes) is not bool or any(
            type(v) is not int or v < 1
            for v in (
                self.max_paths,
                self.max_stitches,
                self.max_vertices,
                self.density_limit,
            )
        ):
            raise ValueError("invalid limits")


def profile(name="neutral", **overrides):
    presets = {
        "knit": {"spacing": 2.4},
        "denim": {"length": 3.0},
        "fleece": {"spacing": 2.5},
        "piqué": {"spacing": 2.2},
        "woven": {"spacing": 2.1},
    }
    return Settings(profile=name, **(presets.get(name, {}) | overrides))


@dataclass(frozen=True)
class StitchLayer:
    role: str
    strategy: str
    order: int
    paths: tuple[StitchPath, ...]
    permitted_geometry: dict


def walk(lines, cfg, region, color, name):
    src = [
        StitchSourcePath(tuple(line.coords), line.is_ring, name, region, color)
        for line in lines
    ]
    if sum(line.length for line in lines) / cfg.maximum > cfg.max_stitches:
        raise ValueError("running complexity limit")
    r = generate_running_stitches(
        src,
        RunningStitchConfig(
            target_length_mm=cfg.length,
            minimum_length_mm=cfg.minimum,
            maximum_length_mm=cfg.maximum,
            simplify_tolerance_mm=0,
            max_paths=cfg.max_paths,
            max_stitches=cfg.max_stitches,
            max_vertices=cfg.max_vertices,
        ),
    )
    # Retry a deviation failure on the same source with denser arc stations.
    # Corner anchors, length bounds and the independent validator still apply.
    if not r.validation.passed and any(
        p.statistics.maximum_geometry_deviation_mm
        > r.config.path_deviation_tolerance_mm
        for p in r.paths
    ):
        for scale in (0.75, 0.5, 0.375):
            target = cfg.length * scale
            if (
                target < cfg.minimum
                or sum(line.length for line in lines) / target > cfg.max_stitches
            ):
                break
            trial = generate_running_stitches(
                src, replace(r.config, target_length_mm=target)
            )
            if trial.validation.passed:
                r = trial
                break
    if not r.validation.passed:
        raise ValueError(str(r.validation.errors))
    return r.paths


def inset_walk(permitted, cfg, region, color):
    """Bounded inner guide for stair-stepped exteriors. Never alter the top."""
    guides = []
    if cfg.holes or get_num_coordinates(permitted) > 4000:
        raise ValueError("inner guide requires bounded exterior walk")
    for part in components(permitted):
        for offset in (0.18, 0.28, 0.36):
            inset = part.buffer(-offset)
            if inset.is_empty or inset.geom_type != "Polygon":
                continue
            trial = inset.simplify(offset, preserve_topology=True)
            if (
                trial.geom_type != "Polygon"
                or not trial.is_valid
                or len(part.interiors) != len(trial.interiors)
                or not part.covers(trial.exterior)
                or part.exterior.hausdorff_distance(trial.exterior) > 0.6
            ):
                continue
            if any(
                math.dist(a, b) < cfg.minimum
                for a, b in zip(trial.exterior.coords, list(trial.exterior.coords)[1:])
            ):
                continue
            guides.append(trial.exterior)
            break
        else:
            raise ValueError("no contained inner foundation guide")
    return walk(guides, cfg, region, color, "EDGE_WALK")


def sweep(poly, left, right, angle):
    """Minkowski sum of exterior with a segment, minus fixed protected holes."""
    dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    shell = Polygon(poly.exterior)
    pieces = [
        affinity.translate(shell, -left * dx, -left * dy),
        affinity.translate(shell, right * dx, right * dy),
        shell,
    ]
    for a, b in zip(poly.exterior.coords, list(poly.exterior.coords)[1:]):
        q = Polygon(
            [
                (x + t * dx, y + t * dy)
                for (x, y), t in ((a, -left), (b, -left), (b, right), (a, right))
            ]
        )
        if q.area:
            pieces.append(q)
    return unary_union(pieces).difference(
        unary_union([Polygon(h) for h in poly.interiors])
    )


def rails(column, left, right):
    a = []
    b = []
    for s in column.correspondence.cross_sections:
        x, y = s.rail_a_mm
        X, Y = s.rail_b_mm
        dx, dy = (X - x) / s.width_mm, (Y - y) / s.width_mm
        if s.width_mm + left + right <= 0:
            raise ValueError("rail inset collapses column")
        a.append((x - left * dx, y - left * dy))
        b.append((X + right * dx, Y + right * dy))
    return a, b


def plan(
    source,
    strategy,
    *,
    cfg=None,
    underlays=None,
    satin=None,
    neighbors=None,
    bounds=None,
    region="region-layer",
    color="color-fill",
    fragmented=False,
    outline_inset=0.0,
    junction=False,
    grid_rows=False,
    station_phase=None,
    branch_axis=None,
    retained_grid_paths=None,
    fabric_bands=False,
):
    from .layered_validation import validate

    cfg = cfg or Settings()
    original = source
    geom = source
    layers = []
    issues = []
    selection = "explicit"
    original_paths = ()
    top_paths = ()
    coverage = {}
    col = None
    strategies = list(underlays or ())

    def issue(code, message):
        issues.append(dict(code=code, message=str(message)))

    status = "supported"
    insets = []
    vectors = []
    footprint = None
    try:
        if (
            source.geom_type not in ("Polygon", "MultiPolygon")
            or source.is_empty
            or not source.is_valid
            or get_num_coordinates(source) > cfg.max_vertices
        ):
            raise ValueError("invalid source or vertex limit")
        if (
            neighbors is not None
            and sum(get_num_coordinates(n) for n in neighbors) > cfg.max_vertices
        ):
            raise ValueError("neighbor vertex limit")
        if max(cfg.left, cfg.right) > cfg.max_compensation:
            raise ValueError("compensation exceeds maximum")
        # Offline underlay trials may reproduce an existing grid exactly.
        # Changing even one penetration invalidates this opt-in path.
        retained = retained_grid_paths is not None
        if fabric_bands and (
            not (cfg.left or cfg.right)
            or strategy != "tatami"
            or grid_rows != "bands"
            or neighbors is None
            or cfg.profile == "neutral"
            or retained
            or strategies not in (["EDGE_WALK"], ["TATAMI"])
        ):
            raise ValueError("invalid directional foundation trial")
        if retained and (
            strategy != "tatami"
            or not retained_grid_paths
            or strategies not in (["EDGE_WALK"], ["TATAMI"])
            or cfg.left
            or cfg.right
            or fragmented
            or junction
            or neighbors is None
            or cfg.profile == "neutral"
        ):
            raise ValueError("retained grid requires an uncompensated foundation study")
        if station_phase is not None and (
            strategy != "tatami"
            or grid_rows
            or cfg.left
            or cfg.right
            or (strategies != ["NONE"] and not retained)
            or fragmented
        ):
            raise ValueError("station grid requires a plain fill")
        tg = TatamiFillConfig(
            row_spacing=cfg.fill_pitch,
            target_length=cfg.fill_length,
            angle=cfg.top_angle,
            minimum_coverage=cfg.coverage,
            max_stitches=cfg.max_stitches,
            max_vertices=cfg.max_vertices,
        )

        def fill(g):
            return generate_tatami(
                g,
                tg,
                source_region_id=region,
                color_id=color,
                fragmented=fragmented,
                phase=station_phase,
            )

        if strategy == "mixed":
            if (
                cfg.left
                or cfg.right
                or strategies != ["NONE"]
                or fragmented
                or not isinstance(satin, SatinStitchConfig)
            ):
                raise ValueError(
                    "Mixed plans require an uncompensated, unfragmented top layer"
                )
            from .mixed import mixed_paths

            if branch_axis == "section_fill":
                from .section_fill import section_paths

                original_paths, footprint, coverage["original"] = section_paths(
                    source, region, color, tg
                )
            elif branch_axis is None:
                original_paths, footprint, coverage["original"] = mixed_paths(
                    source, region, color, tg, satin
                )
            else:
                from .branches import branch_paths

                original_paths, footprint, coverage["original"] = branch_paths(
                    source, region, color, tg, satin, branch_axis
                )
        elif strategy == "satin":
            if satin is None or satin.status != "supported" or len(satin.columns) != 1:
                raise ValueError("validated single satin column required")
            col = satin.columns[0]
            if col.source_region_id != region or col.color_id != color:
                raise ValueError("satin provenance mismatch")
            if not Polygon(col.polygon_exterior_mm, col.polygon_holes_mm).equals(
                source
            ):
                raise ValueError("satin source mismatch")
            original_paths = satin.stitch_paths
            footprint = measure_coverage(col, satin.config)[1][1]
            coverage["original"] = asdict(satin.coverage_assessments[0])
        elif strategy == "tatami" and grid_rows in ("variable", "neck", "bands"):
            from .variable_rows import grid_fill

            if (
                fragmented
                or junction
                or (
                    not fabric_bands
                    and (
                        (strategies != ["NONE"] and not retained)
                        or cfg.left
                        or cfg.right
                    )
                )
            ):
                raise ValueError("unmodified automatic top only")
            original_paths, footprint, coverage["original"] = grid_fill(
                source, tg, region, color, grid_rows
            )
        elif strategy == "tatami":
            t = fill(source)
            if grid_rows:
                from .row_planning import fitted_rows

                t = fitted_rows(
                    source,
                    t,
                    lattice=grid_rows == "lattice",
                    guarded=grid_rows == "guarded",
                )
                if t is None:
                    raise ValueError("No validated inward station plan")
            status = t.status
            original_paths = tuple(f.path for f in t.paths)
            coverage["original"] = t.coverage
            footprint = coverage_shapes(components(source), t.paths, tg.row_spacing)[1]
            for msg in t.validation["warnings"] + t.validation["errors"]:
                issue("original_top", msg)
            if status == "unsupported":
                raise ValueError("unsupported original top")
        elif strategy == "running":
            outline = source
            if outline_inset:
                if (
                    not 0 < outline_inset <= 0.05
                    or source.geom_type != "Polygon"
                    or source.interiors
                    or not source.equals(source.envelope)
                ):
                    raise ValueError("inset requires a simple rectangle")
                outline = source.buffer(-outline_inset, join_style="mitre")
                if (
                    outline.is_empty
                    or not source.covers(outline)
                    or source.boundary.hausdorff_distance(outline.boundary) > 0.071
                ):
                    raise ValueError("invalid outline inset")
            original_paths = walk(
                [p.exterior for p in components(outline)],
                cfg,
                region,
                color,
                "running-top",
            )
        else:
            raise ValueError("unknown top strategy")
        top_paths = original_paths
        if (
            grid_rows
            and grid_rows not in ("variable", "neck", "bands")
            and strategy == "tatami"
        ):
            from .row_planning import split_banks

            if grid_rows == "lattice":
                from .row_planning import split_wide

                top_paths = split_wide(top_paths, region, color)
            else:
                top_paths = split_banks(top_paths, region, color)
        if (
            junction
            and strategy == "tatami"
            and not (cfg.left or cfg.right)
            and strategies == ["NONE"]
        ):
            from .decomposition import split_junction

            top_paths = split_junction(original_paths, region, color)
        if retained:
            actual = [
                [(pt.x_mm, pt.y_mm) for pt in path.needle_positions]
                for path in top_paths
            ]
            if actual != retained_grid_paths:
                raise ValueError("recovered top paths changed")
        coverage["top"] = coverage.get("original")
        if cfg.left or cfg.right:
            if strategy == "running":
                raise ValueError("running compensation unavailable")
            if col:
                a, b = rails(col, cfg.left, cfg.right)
                strip = Polygon(a + b[::-1])
                if not strip.is_valid:
                    raise ValueError("twisted compensated rails")
                geom = source.union(strip)
                vectors = [
                    (s.rail_a_mm, x)
                    for s, x in zip(col.correspondence.cross_sections, a)
                ] + [
                    (s.rail_b_mm, x)
                    for s, x in zip(col.correspondence.cross_sections, b)
                ]
                # Preserve the validated station pairing while changing the rails.
                # Normalized arc-length re-pairing can twist curved terminal cells.
                corr = col.correspondence
                if (
                    not geom.is_valid
                    or geom.geom_type != "Polygon"
                    or LineString(a).intersects(LineString(b))
                ):
                    raise ValueError("invalid compensated rail geometry")
                sections = tuple(
                    replace(s, rail_a_mm=x, rail_b_mm=y, width_mm=math.dist(x, y))
                    for s, x, y in zip(corr.cross_sections, a, b)
                )
                corr = replace(
                    corr,
                    cross_sections=sections,
                    rail_a=replace(corr.rail_a, points_mm=tuple(a)),
                    rail_b=replace(corr.rail_b, points_mm=tuple(b)),
                )
                newcol = replace(
                    col,
                    column_id=stable_satin_id(region, color, a, b),
                    correspondence=corr,
                    polygon_exterior_mm=tuple(geom.exterior.coords),
                    polygon_holes_mm=tuple(tuple(h.coords) for h in geom.interiors),
                )
                cs = regenerate_satin((newcol,), satin.config, {region: geom})
                if cs.status != "supported":
                    status = "review"
                    issue(
                        "compensated_satin",
                        list(cs.validation.errors) + list(cs.validation.warnings),
                    )
                col = cs.columns[0]
                footprint = measure_coverage(col, cs.config)[1][1]
                top_paths = cs.stitch_paths
                coverage["top"] = asdict(cs.coverage_assessments[0])
            else:
                angle = cfg.direction if cfg.direction is not None else cfg.top_angle
                geom = unary_union(
                    [sweep(p, cfg.left, cfg.right, angle) for p in components(source)]
                )
                if fabric_bands:
                    from .adaptive_fill import bands

                    # Preserve the source and freeze shared boundaries. Only
                    # the outward allowance can be clipped by a neighbor.
                    extra = geom.difference(source).difference(unary_union(neighbors))
                    if extra.area <= 1e-8:
                        raise ValueError("no exposed edge for compensation")
                    geom = source.union(extra)
                    if (
                        not geom.is_valid
                        or geom.geom_type != "Polygon"
                        or not geom.covers(source)
                    ):
                        raise ValueError("compensation displaced source")
                    top_paths, footprint, coverage["top"] = bands(
                        geom, tg, region, color
                    )
                    selection = "local compensated grid with protected neighbors"
                else:
                    t = fill(geom)
                    if t.status != "supported":
                        status = "review"
                        issue("compensated_top", t.validation)
                    top_paths = tuple(f.path for f in t.paths)
                    coverage["top"] = t.coverage
                    footprint = coverage_shapes(
                        components(geom), t.paths, tg.row_spacing
                    )[1]
                for p in components(source):
                    for x, y in p.exterior.coords:
                        for amount in (-cfg.left, cfg.right):
                            vectors.append(
                                (
                                    (x, y),
                                    (
                                        x + amount * math.cos(math.radians(angle)),
                                        y + amount * math.sin(math.radians(angle)),
                                    ),
                                )
                            )
        if get_num_coordinates(geom) > cfg.max_vertices:
            raise ValueError("compensated vertex limit")
        if underlays is None:
            strategies = (
                ["CENTER_WALK"]
                if col
                and max(s.width_mm for s in col.correspondence.cross_sections)
                < cfg.center_walk_width
                else ["ZIGZAG"]
                if col
                else ["TATAMI"]
                if strategy == "tatami" and source.area >= cfg.tatami_min_area
                else []
            )
            selection = f"automatic: satin width threshold {cfg.center_walk_width:g} mm, tatami area threshold {cfg.tatami_min_area:g} mm²"
        if "NONE" in strategies and len(strategies) > 1:
            raise ValueError("NONE cannot accompany another foundation")
        if len(strategies) > 8 or len(set(strategies)) != len(strategies):
            raise ValueError("duplicate or excessive layers")
        total = sum(len(p.commands) for p in top_paths)
        for kind in strategies:
            if kind == "NONE":
                continue
            permitted = geom
            if kind in ("EDGE_WALK", "TATAMI"):
                parts = components(geom)
                inset = [p.buffer(-cfg.inset, join_style="mitre") for p in parts]
                permitted = unary_union(inset)
                insets.append(mapping(permitted))
                if any(g.is_empty for g in inset):
                    raise ValueError("inset component collapsed")
                if any(
                    len(components(g)) != 1
                    or sum(len(q.interiors) for q in components(g)) != len(p.interiors)
                    for p, g in zip(parts, inset)
                ):
                    status = "review"
                    issue("inset_topology", "inset changed component or hole count")
            if kind == "CENTER_WALK" and col:
                paths = walk([LineString(col.centerline_mm)], cfg, region, color, kind)
            elif kind == "EDGE_WALK":
                rings = [
                    r
                    for p in components(permitted)
                    for r in (p.exterior, *(p.interiors if cfg.holes else ()))
                ]
                try:
                    paths = walk(rings, cfg, region, color, kind)
                except ValueError:
                    if not (retained or fabric_bands):
                        raise
                    paths = inset_walk(permitted, cfg, region, color)
                    selection += " with inset guide"
            elif kind == "TATAMI":
                u = generate_tatami(
                    permitted,
                    replace(
                        tg,
                        row_spacing=cfg.spacing,
                        target_length=cfg.length,
                        minimum_length=cfg.minimum,
                        maximum_length=cfg.maximum,
                        angle=cfg.top_angle + cfg.relative_angle + cfg.angle,
                        minimum_coverage=0,
                        stagger_cycle=1,
                    ),
                    source_region_id=region,
                    color_id=color,
                )
                if u.status != "supported":
                    status = "review"
                    issue("underlay_fill", u.validation)
                paths = tuple(f.path for f in u.paths)
            elif kind == "ZIGZAG" and col:
                a, b = rails(col, -cfg.inset, -cfg.inset)
                permitted = Polygon(a + b[::-1])
                z = generate_satin_from_explicit_rails(
                    a,
                    b,
                    polygon=permitted,
                    config=SatinStitchConfig(
                        same_rail_spacing_mm=cfg.zigzag_spacing,
                        alternating_progression_mm=cfg.zigzag_spacing / 2,
                        minimum_stitch_length_mm=cfg.minimum,
                        maximum_stitch_length_mm=cfg.maximum,
                        max_stitches=cfg.max_stitches,
                    ),
                    source_region_id=region,
                    color_id=color,
                )
                if not z.validation.passed:
                    raise ValueError("invalid zigzag correspondence")
                paths = z.stitch_paths
            else:
                raise ValueError("incompatible underlay " + kind)
            total += sum(len(p.commands) for p in paths)
            if total > cfg.max_stitches:
                raise ValueError("combined movement limit")
            layers.append(
                StitchLayer(
                    "UNDERLAY", kind, len(layers), tuple(paths), mapping(permitted)
                )
            )
        layers.append(
            StitchLayer(
                "TOP_STITCH", strategy, len(layers), tuple(top_paths), mapping(geom)
            )
        )
    except ValueError as exc:
        status = "unsupported"
        issue("generation", exc)
    checked_neighbors = (
        neighbors
        if neighbors is None
        or sum(get_num_coordinates(n) for n in neighbors) <= cfg.max_vertices
        else None
    )
    stats, errors = validate(
        original, geom, layers, cfg, region, color, checked_neighbors, bounds
    )
    if errors and status == "supported":
        status = "review"
    issues.extend(dict(code="validation", message=m) for m in errors)
    stats.update(
        supported_count=int(status == "supported"),
        review_count=int(status == "review"),
        unsupported_count=int(status == "unsupported"),
    )
    for name, geometry in (("original", source), ("compensated", geom)):
        widths = []
        for part in components(geometry):
            if part.is_valid and part.area > 0:
                coords = list(part.minimum_rotated_rectangle.exterior.coords)
                widths.append(min(math.dist(a, b) for a, b in zip(coords, coords[1:])))
        stats[name + "_component_widths_mm"] = widths
    return dict(
        status=status,
        region=region,
        color=color,
        strategy=strategy,
        profile=asdict(cfg),
        experimental=cfg.profile != "neutral",
        original=mapping(source),
        compensated=mapping(geom),
        insets=insets,
        original_paths=[asdict(p) for p in original_paths],
        layers=[asdict(layer) for layer in layers],
        selection=selection,
        strategies=strategies,
        coverage=coverage,
        statistics=stats,
        footprint=mapping(footprint) if footprint is not None else None,
        issues=issues,
        compensation_vectors=vectors,
        neighbor_check="unchecked" if checked_neighbors is None else "checked",
    )
