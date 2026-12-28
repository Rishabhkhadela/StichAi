"""Pure engine integration. Only the caller publishes results."""

import csv
import math
from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO, StringIO
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image
from shapely.geometry import MultiPolygon, Polygon
from stitchai_engine import controller
from stitchai_engine.compact import compact_pass, local_skeleton
from stitchai_engine.controller_cli import package
from stitchai_engine.decomposition import column, cuts, partition, taper
from stitchai_engine.grid_planning import capability, compile_planned
from stitchai_engine.image import load_image
from stitchai_engine.layered import plan, profile
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.models import PreprocessConfig
from stitchai_engine.object_conversion import rare_collection
from stitchai_engine.recent import forget_all
from stitchai_engine.recovery import full_fill
from stitchai_engine.reliability import features, preprocess, select_satin, simplify
from stitchai_engine.satin_cli import _source_region
from stitchai_engine.satin_generation import generate_satin_for_region
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.segmentation import (
    SegmentationComplexityError,
    SegmentationConfig,
    segment_image,
)
from stitchai_engine.simulation import load_scene
from stitchai_engine.simulation_cli import page
from stitchai_engine.simulation_render import render
from stitchai_engine.stai import (
    canonical,
    make_document,
    parse,
    verification_scope,
    verify,
)
from stitchai_engine.stitch_generation import StitchComplexityError
from stitchai_engine.topology import adjacency, restore_ink
from stitchai_engine.vectorization import vectorize_segmentation
from stitchai_engine.vectorization_models import (
    VectorizationComplexityError,
    VectorizationConfig,
)

from .config import ENGINE, Problem


def digest(b):
    return sha256(b).hexdigest()


def limit(ok):
    if not ok:
        raise Problem("RESOURCE_LIMIT_EXCEEDED", 413)


def validate(data, s):
    if len(data) > s.max_upload_bytes:
        raise Problem("UPLOAD_TOO_LARGE", 413)
    try:
        if not (
            data.startswith(b"\x89PNG\r\n\x1a\n")
            and data.endswith(b"IEND\xaeB`\x82")
            or data.startswith(b"\xff\xd8\xff")
            and data.endswith(b"\xff\xd9")
        ):
            raise ValueError
        with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as im:
            if max(im.size) > s.max_side or im.width * im.height > s.max_pixels:
                raise Problem("IMAGE_DIMENSIONS_EXCEEDED", 413)
            if getattr(im, "is_animated", False):
                raise ValueError
        return load_image(data, PreprocessConfig(s.max_upload_bytes, s.max_pixels))
    except Problem:
        raise
    except Exception as exc:
        raise Problem("INVALID_IMAGE") from exc


def choose(g, c):
    rect = g.minimum_rotated_rectangle
    x = list(rect.exterior.coords)
    width = min(math.dist(a, b) for a, b in zip(x, x[1:]))
    slim = (
        g.geom_type == "Polygon"
        and not g.interiors
        and g.area / rect.area > 0.8
        and rect.area > 3 * width**2
    )
    if c.strategy != "auto":
        if c.strategy == "running" and not (slim and width <= c.running_max_mm):
            return "unsupported", "running requires a thin simple outline"
        return c.strategy, "explicit"
    if slim and 0.5 <= width <= c.running_max_mm:
        return "running", "thin unbranched outline"
    if 1 <= width <= c.satin_max_mm and g.geom_type == "Polygon" and not g.interiors:
        return "satin", "narrow, subject to skeleton checks"
    if width > c.satin_max_mm and g.area >= 25 and g.area / rect.area >= 0.4:
        return "tatami", "wide fill"
    return "unsupported", "ambiguous dimensions or topology"


def png(im):
    b = BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def machine(doc, c, s, files, *, planned=False):
    try:
        data, decoded, steps, chart, stats = (
            compile_planned if planned else compile_export
        )(doc, Profile(width=c.hoop_width, height=c.hoop_height, records=s.records))
    except ValueError as e:
        return "REJECTED", str(e)
    table = StringIO()
    writer = csv.DictWriter(table, fieldnames=list(chart[0]))
    writer.writeheader()
    writer.writerows(chart)
    files["thread_chart.csv"] = table.getvalue().encode()
    files.update(
        {
            "design.dst": data,
            "thread_chart.json": canonical(chart),
            "quantization.json": canonical(steps),
            "roundtrip.json": canonical(
                {"records": len(decoded["rows"]), "statistics": stats}
            ),
        }
    )
    return "EXPORTED", None


def controller_test(doc, c, s, files, status):
    """Optional test package for one controller. It never counts as an export.

    Only a deployment for qualified operators turns this on. The package holds its
    warning, the controller settings and the decoded movements beside the DST.
    """
    if not c.controller or status == "EXPORTED":
        return None
    note = dict(profile=c.controller, status="REJECTED", warning=controller.WARNING)
    note["settings"] = controller.PROFILES[c.controller][1]
    if not s.experimental:
        return dict(note, status="DISABLED", reason="EXPERIMENTAL_DISABLED")
    limits = Profile(width=c.hoop_width, height=c.hoop_height, records=s.records)
    try:
        candidate = controller.prepare(doc, c.controller, limits)
    except ValueError as error:
        return dict(note, reason=str(error))
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        for name, content in package(doc, c.controller, limits, candidate).items():
            # A fixed date keeps equal input byte-identical.
            z.writestr(ZipInfo(name, (1980, 1, 1, 0, 0, 0)), content, ZIP_DEFLATED)
    files[f"experimental-{c.controller}.zip"] = out.getvalue()
    return dict(note, status="EXPERIMENTAL", reason=None)


def process(
    data, c, s, stage=lambda *args: None, *, export=True, recovery=False, shelf=None
):
    """Report and files of one job. `shelf` keeps object readings for later versions."""
    try:
        with rare_collection():
            return _processed(data, c, s, stage, export, recovery, shelf)
    finally:
        # A worker serves many people. Nothing of one job stays for the next one.
        forget_all()


def _processed(data, c, s, stage, export, recovery, shelf):
    limit(c.size <= s.preview)
    # Only the local Studio settings carry this field. Every other caller, saved
    # version and benchmark keeps the region path unchanged.
    mode = getattr(c, "interpretation", "regions")
    if mode != "regions":
        from .objects import process_auto, process_objects

        # Color regions know no cloth, so a named one always needs the object reading.
        named = getattr(c, "cloth_rgb", None) or getattr(c, "surroundings_rgb", None)
        # Neither do they know which shades belong to one thread.
        named = named or getattr(c, "shades", "few") == "close"
        with verification_scope():
            if mode == "objects" or named:
                return process_objects(data, c, s, stage, export, shelf=shelf)
            return process_auto(
                lambda: _regions(data, c, s, stage, export, recovery),
                data,
                c,
                s,
                stage,
                export,
                shelf=shelf,
            )
    return _regions(data, c, s, stage, export, recovery)


def _regions(data, c, s, stage, export, recovery):
    try:
        with verification_scope():
            return _process(data, c, s, stage, export, recovery)
    except (
        SegmentationComplexityError,
        VectorizationComplexityError,
        StitchComplexityError,
    ) as exc:
        raise Problem("RESOURCE_LIMIT_EXCEEDED", 413) from exc


def _process(data, c, s, stage, export, recovery):
    files = {}
    times = {}
    marks = {}
    start = perf_counter()
    prev = None

    def tick(name, sample=b""):
        nonlocal prev, start
        if prev:
            times[prev] = round((perf_counter() - start) * 1000, 3)
            marks[prev] = digest(sample)
        stage(name)
        start = perf_counter()
        prev = name

    tick("validating_source")
    pre = validate(data, s)
    tick("preprocessing", data)
    files["normalized.png"] = png(pre.image)
    pre, transform = preprocess(pre)
    files["processed.png"] = png(pre.image)
    files["preprocessing.json"] = canonical(transform)
    tick("segmenting", files["processed.png"])
    segmentation_cfg = SegmentationConfig(
        max_colors=c.max_colors,
        color_merge_delta_e=c.merge_delta,
        max_regions=s.regions,
        max_pixels=s.max_pixels,
    )
    admitted = s.regions
    try:
        seg = segment_image(pre, segmentation_cfg)
    except SegmentationComplexityError as err:
        if err.warning.code != "region_complexity_exceeded":
            raise
        recovered = restore_ink(pre, transform)
        if recovered:
            pre, transform = recovered
            files["processed.png"] = png(pre.image)
            files["preprocessing.json"] = canonical(transform)
            marks["preprocessing"] = digest(files["processed.png"])
            seg = segment_image(pre, segmentation_cfg)
        elif s.compact_regions:
            extra = compact_pass(pre, segmentation_cfg, s.edges, staged=recovery)
            if extra:
                seg, transform["admission"] = extra
            elif recovery:
                from stitchai_engine.adaptive_ink import classify

                classified = classify(pre, segmentation_cfg)
                if not classified:
                    raise
                seg, transform["pigment"] = classified
            else:
                raise
            admitted = max(s.regions, seg.statistics.region_count)
        else:
            raise
    if not seg.supported or seg.excluded_mask.any() or not seg.color_masks:
        raise Problem("UNSUPPORTED_GEOMETRY")
    # A reconstructed or merged pigment is not evidence of intended thread
    # ownership. Keep the existing decision path for these reviewed cases.
    exact_source = (
        "pigment" not in transform
        and transform.get("changed_pixels") == 0
        and seg.statistics.algorithm == "exact"
        and seg.statistics.source_unique_color_count == seg.statistics.color_count
    )
    transform["topology"] = adjacency(seg)
    files["preprocessing.json"] = canonical(transform)
    colors = {m.candidate.color_id: m.candidate.rgb for m in seg.color_masks}
    preview = Image.new("RGBA", pre.image.size)
    for m in seg.color_masks:
        preview.paste(
            (*m.candidate.rgb, 255), (0, 0, *preview.size), Image.fromarray(m.mask)
        )
    files["segmented.png"] = png(preview)
    tick("vectorizing", files["segmented.png"])
    v = vectorize_segmentation(
        seg,
        VectorizationConfig(
            target_width_mm=c.width_mm,
            bounds_mode=c.bounds,
            max_pixels=s.max_pixels,
            max_regions=admitted,
            compact_collinear=admitted > s.regions,
            max_boundary_edges=s.edges,
            max_vertices=s.vertices,
        ),
    )
    files["vectors.json"] = canonical(v.to_dict())
    if (
        not v.supported
        or not v.validation_report.passed
        or len(v.regions) != sum(len(m.regions) for m in seg.color_masks)
    ):
        raise Problem("INVALID_GEOMETRY")
    tick("selecting_strategies", files["vectors.json"])
    shapes = []
    graphs = []
    choices = []
    base = c
    overrides = getattr(base, "overrides", {})
    if overrides.keys() - {r.source_region_id for r in v.regions}:
        raise Problem("STALE_REGION_SELECTION")
    regions = []
    settings = []
    source_colors = colors
    colors = {}
    for original in v.regions:
        r = original
        c = base
        opt = overrides.get(r.source_region_id)
        rgb = source_colors[r.color_id]
        if opt:
            c = base.model_copy(
                update={
                    **opt.model_dump(
                        exclude_none=True, exclude={"thread", "foundation"}
                    ),
                    "underlays": [opt.foundation],
                }
            )
            if opt.thread:
                rgb = tuple(bytes.fromhex(opt.thread[1:]))
                # Preserve ownership even if two independent assignments look alike.
                r = replace(
                    r,
                    color_id="color-thread-" + digest(r.source_region_id.encode())[:16],
                )
        colors[r.color_id] = rgb
        regions.append(r)
        settings.append(c)
        parts = [
            Polygon(p.exterior_mm, p.interior_rings_mm) for p in r.geometry.components
        ]
        g = parts[0] if len(parts) == 1 else MultiPolygon(parts)
        limit(g.bounds[3] - g.bounds[1] <= 500)
        source = _source_region(seg, r.source_region_id)
        if len(v.regions) > 96 and len(shapes) % 32 == 0:
            stage("selecting_strategies")
        g, comparison = simplify(g)
        shapes.append(g)
        kind, why = choose(g, c)
        graph = widths = None
        if kind == "satin" or (
            pre.image.width * pre.image.height * len(v.regions) <= 500000
            and source.pixel_count <= 100000
        ):
            graph, widths = local_skeleton(source, v.coordinate_transform)
        graphs.append((graph, widths))
        f = features(g, graph, widths)
        reference = kind
        partition_info = None
        if (f["branches"] or f["holes"] or kind == "unsupported") and len(
            v.regions
        ) <= 16:
            partition_info = partition(g, r.source_region_id, r.color_id)
            if (
                c.strategy == "auto"
                and kind == "unsupported"
                and partition_info["verified"]
                and 1 < len(partition_info["cells"]) <= 12
                and f["branches"]
                and not f["holes"]
                and all(
                    cell["candidate"] != "review" for cell in partition_info["cells"]
                )
                and g.area >= 25
            ):
                kind, why = (
                    "tatami",
                    "Verified branch partition. Cover the shared junction once with oriented fill.",
                )
        if (
            c.strategy == "auto"
            and kind in ("unsupported", "tatami")
            and graph
            and f["endpoints"] == 2
            and not f["branches"]
            and not f["holes"]
            and f["components"] == 1
            and f["width_min_median_max_mm"]
            and 1 <= f["width_min_median_max_mm"][0]
            and f["width_min_median_max_mm"][2] <= c.satin_max_mm
            and f["skeleton_mm"] > 4 * f["width_min_median_max_mm"][1]
        ):
            kind, why = "satin", "Long open skeleton with bounded local width"
        if (
            c.strategy == "auto"
            and kind == "unsupported"
            and g.geom_type == "Polygon"
            and g.interiors
            and g.area >= 25
            and len(g.interiors) <= 8
            and f["components"] == 1
            and g.area / g.envelope.area >= 0.15
        ):
            kind, why = (
                "tatami",
                "Closed contour trial with all source holes and short intervals retained",
            )
        f["suitability"] = kind
        choices.append(
            dict(
                region=r.source_region_id,
                strategy=kind,
                reason=why,
                features=f,
                simplification=comparison,
                reference=reference,
                partition=partition_info,
                tip=taper(g) if kind == "satin" else None,
                skeleton=dict(nodes=graph.nodes_mm, edges=graph.edges)
                if graph and len(graph.nodes_mm) <= 512
                else None,
            )
        )
    tick("generating_stitches_underlay_compensation", canonical(choices))
    near = None
    if len(shapes) > 96:
        from shapely import STRtree

        near = STRtree(shapes)
    plans = []
    for i, (r, g, choice) in enumerate(zip(regions, shapes, choices, strict=True)):
        if len(shapes) > 96 and i % 32 == 0:
            stage("generating_stitches_underlay_compensation")
        c = settings[i]
        satin = None
        kind = choice["strategy"]
        if kind == "satin":
            graph, widths = graphs[i]
            satin = generate_satin_for_region(
                r,
                graph,
                observed_widths_mm=widths,
                config=SatinStitchConfig(
                    same_rail_spacing_mm=c.satin_spacing,
                    alternating_progression_mm=c.satin_spacing / 2,
                    max_stitches=s.stitches,
                ),
            )
            satin, choice["candidates"] = select_satin(
                satin, g, graph, r.source_region_id, r.color_id
            )
            if (
                c.strategy == "auto"
                and c.optimized
                and not c.compensation_mm
                and c.underlays == ["NONE"]
                and not choice["tip"]
                and not choice["features"]["branches"]
                and (len(v.regions) == 1 or exact_source and len(v.regions) <= 96)
                and not overrides
                and r.quality_assessment.classification
                != "potential_compression_artifact"
            ):
                # Retain the continuous plan if strict rounding or normal DP works.
                feasible = False
                if satin.status == "supported":
                    from shapely.geometry import Point
                    from stitchai_engine.grid_planning import neighbors

                    guard = g.buffer(1e-8)
                    feasible = all(
                        any(
                            guard.covers(Point(x / 10, y / 10))
                            for (x, y), _ in neighbors(
                                pt.as_tuple(),
                                Profile(width=c.hoop_width, height=c.hoop_height),
                            )
                        )
                        for pt in satin.stitch_paths[0].needle_positions
                    )
                if not feasible:
                    alt = column(g, r.source_region_id, r.color_id, satin.config)
                    if alt:
                        accepted = alt.status == "supported" and alt.validation.passed
                        if accepted:
                            satin = alt
                            for entry in choice["candidates"]:
                                entry["selected"] = False
                            choice["reason"] += (
                                ". Selected an inward grid-aware station plan."
                            )
                        choice["candidates"].append(
                            dict(
                                candidate="slab-grid-1",
                                eligible=accepted,
                                selected=accepted,
                                status=alt.status,
                                coverage=alt.coverage_assessments[
                                    0
                                ].geometric_area_coverage_ratio,
                                errors=alt.validation.errors,
                                warnings=alt.validation.warnings,
                            )
                        )
            if satin.status != "supported":
                choice["reason"] += (
                    ". Check terminal width, curvature and coverage before reprocessing."
                )
        inset = 0.0
        if (
            kind == "running"
            and g.equals(g.envelope)
            and g.geom_type == "Polygon"
            and not c.compensation_mm
            and c.underlays == ["NONE"]
        ):
            if any(abs(v) * 10 - round(abs(v) * 10) < -1e-8 for v in g.bounds):
                inset = 0.05
                choice["reason"] += (
                    ". Outline inset 0.05 mm to avoid outward grid rounding."
                )
        choice["outline_inset_mm"] = inset
        p = plan(
            g,
            kind,
            outline_inset=inset,
            junction=bool(
                choice["partition"]
                and choice["partition"]["verified"]
                and choice["features"]["branches"]
                and not choice["features"]["holes"]
                and c.optimized
            ),
            cfg=profile(
                length=c.running_length,
                left=c.compensation_mm,
                right=c.compensation_mm,
                top_angle=c.tatami_angle,
                max_vertices=s.vertices,
                max_stitches=s.stitches,
            ),
            underlays=c.underlays,
            satin=satin,
            neighbors=shapes[:i] + shapes[i + 1 :]
            if near is None
            else [
                shapes[j] for j in sorted(near.query(g.buffer(2.01).envelope)) if j != i
            ],
            region=r.source_region_id,
            color=r.color_id,
            fragmented=r.quality_assessment.classification
            == "potential_compression_artifact",
        )
        if (
            r.quality_assessment.classification == "potential_compression_artifact"
            and p["status"] == "supported"
        ):
            p["status"] = "review"
            p["issues"].append(
                dict(code="fragment", message="possible compression artifact")
            )
        # A failed open skeleton may still have a complete areal fill.
        # Never replace a user-selected stitch, taper, or compression warning.
        facts = choice["features"]
        if (
            kind == "satin"
            and p["status"] == "unsupported"
            and c.strategy == "auto"
            and len(shapes) == 1
            and c.optimized
            and c.underlays == ["NONE"]
            and not c.compensation_mm
            and not choice["tip"]
            and not facts["branches"]
            and facts["endpoints"] == 2
            and not facts["holes"]
            and facts["width_min_median_max_mm"]
            and facts["width_min_median_max_mm"][0] >= 1
            and r.quality_assessment.classification != "potential_compression_artifact"
        ):
            from stitchai_engine.layered import Settings as LayerSettings

            trial = plan(
                g,
                "tatami",
                cfg=LayerSettings(**p["profile"]),
                region=p["region"],
                color=p["color"],
                neighbors=[],
                underlays=["NONE"],
            )
            choice["areal_trial"] = dict(
                status=trial["status"], issues=trial["issues"], prior=p["issues"]
            )
            if (
                trial["status"] == "supported"
                and not trial["issues"]
                and trial["coverage"]["top"]["area_ratio"] >= 0.95
            ):
                kind = "tatami"
                p = trial
                choice.update(
                    strategy=kind,
                    reason="Open column declined. Validated complete source fill trial.",
                )
        if (
            c.optimized
            and c.strategy == "auto"
            and not overrides
            and not c.compensation_mm
            and c.underlays == ["NONE"]
            and c.tatami_angle == 0
            and exact_source
            and not choice["tip"]
            and r.quality_assessment.classification != "potential_compression_artifact"
            and (
                p["status"] == "unsupported"
                and kind in ("satin", "unsupported")
                or (
                    kind == "tatami"
                    and p["status"] == "review"
                    and {issue["message"] for issue in p["issues"]}
                    == {"unfillable short intervals retained"}
                )
            )
        ):
            from stitchai_engine.layered import Settings as LayerSettings

            p, study = full_fill(
                g, p, LayerSettings(**p["profile"]), shapes[:i] + shapes[i + 1 :], plan
            )
            choice["complete_fill"] = study
            if study["chosen"] is not None:
                kind = "tatami"
                choice.update(
                    strategy=kind,
                    reason="Validated complete area fill at %d degrees after %s declined."
                    % (study["chosen"], study["strategy"]),
                )
        cov = p.get("coverage", {}).get("top") or {}
        choice["coverage"] = cov.get(
            "area_ratio", cov.get("geometric_area_coverage_ratio")
        )
        choice["residual"] = cov.get(
            "uncovered_area_mm2", cov.get("uncovered_polygon_area_mm2")
        )
        if choice["partition"]:
            choice["partition"]["production_strategy"] = kind
            choice["partition"]["path_split"] = (
                len(p["layers"][-1]["paths"]) > len(p["original_paths"])
                if p["layers"]
                else False
            )
        choice.update(status=p["status"], issues=p["issues"])
        plans.append(p)
        limit(
            sum(
                len(path["commands"])
                for q in plans
                for layer in q["layers"]
                for path in layer["paths"]
            )
            <= s.stitches
        )
    c = base
    tick("sequencing", canonical(plans))
    doc = make_document(
        "logo",
        plans,
        settings=dict(
            optimized=c.optimized,
            max_commands=s.events,
            routed=True,
            search="contour-3",
            hidden=any("NONE" not in q.underlays for q in settings),
        ),
        threads=colors,
        artwork=dict(reference="source", sha256=digest(data)),
    )
    if (
        c.optimized
        and not overrides
        and c.strategy == "auto"
        and len(plans) == 1
        and doc["status"] == "supported"
        and plans[0]["strategy"] == "tatami"
        and c.tatami_angle == 0
        and not c.compensation_mm
        and c.underlays == ["NONE"]
        and len(doc["commands"]) <= 3000
    ):
        from stitchai_engine.row_planning import alternative

        doc, trial = alternative(
            doc,
            shapes[0],
            Profile(width=c.hoop_width, height=c.hoop_height, records=s.records),
        )
        choices[0]["row_trial"] = trial
        if (
            export
            and exact_source
            and trial.get("after", trial["before"])[0]
            and not cuts(doc)
            and trial.get("before", [0])[0]
        ):
            from stitchai_engine.row_planning import recover_grid_sequence

            doc, choices[0]["guarded_grid"] = recover_grid_sequence(
                doc,
                shapes[0],
                Profile(width=c.hoop_width, height=c.hoop_height, records=s.records),
                s.stitches,
            )
        plans = doc["plans"]
        cov = plans[0]["coverage"]["top"]
        choices[0].update(
            coverage=cov["area_ratio"], residual=cov["uncovered_area_mm2"]
        )
    if (
        c.optimized
        and not overrides
        and c.strategy == "auto"
        and len(plans) == 1
        and not c.compensation_mm
        and c.underlays == ["NONE"]
        and choices[0]["partition"]
        and not choices[0]["tip"]
        and (
            doc["status"] == "unsupported"
            or (doc["status"] == "supported" and cuts(doc))
        )
        and v.regions[0].quality_assessment.classification
        != "potential_compression_artifact"
    ):
        old = plans[0]
        from stitchai_engine.layered import Settings as LayerSettings

        trial = plan(
            shapes[0],
            "mixed",
            cfg=LayerSettings(**old["profile"]),
            region=old["region"],
            color=old["color"],
            underlays=["NONE"],
            neighbors=[],
            satin=SatinStitchConfig(
                maximum_satin_width_mm=c.satin_max_mm,
                same_rail_spacing_mm=c.satin_spacing,
                alternating_progression_mm=c.satin_spacing / 2,
                max_stitches=s.stitches,
            ),
        )
        evidence = choices[0]["mixed_trial"] = dict(
            status=trial["status"], issues=trial["issues"], selected=False
        )
        if trial["status"] == "supported" and not trial["issues"]:
            alt = make_document(
                "logo",
                [trial],
                settings=doc["settings"],
                threads=colors,
                artwork=doc["artwork"],
            )
            cov = trial["coverage"]["top"]
            evidence.update(coverage=cov, cuts=len(cuts(alt)), sequence=alt["status"])
            if alt["status"] == "supported" and (
                doc["status"] == "unsupported" or len(cuts(alt)) < len(cuts(doc))
            ):
                doc = alt
                plans = [trial]
                evidence["selected"] = True
                choices[0].update(
                    strategy="mixed",
                    reason="Exact slab ownership",
                    status="supported",
                    issues=[],
                    coverage=cov["area_ratio"],
                    residual=cov["uncovered_area_mm2"],
                )
                choices[0]["partition"]["production_strategy"] = "mixed"
    if (
        c.optimized
        and not overrides
        and c.strategy == "auto"
        and doc["status"] == "supported"
        and cuts(doc)
        and not c.compensation_mm
        and c.underlays == ["NONE"]
        and len(doc["commands"]) <= 3000
        and c.tatami_angle == 0
        and len(plans) <= 8
    ):
        from stitchai_engine.row_planning import retry_route

        doc, trial = retry_route(
            doc,
            shapes,
            Profile(width=c.hoop_width, height=c.hoop_height, records=s.records),
            s.stitches,
        )
        plans = doc["plans"]
        choices[0]["route_trial"] = trial
        if trial["chosen"]:
            for item, selected in zip(choices, plans, strict=True):
                cov = selected["coverage"]["top"]
                item.update(
                    strategy=selected["strategy"],
                    coverage=cov["area_ratio"],
                    residual=cov["uncovered_area_mm2"],
                )
                if trial.get("refit"):
                    item["reason"] = (
                        "Replanned all regions with independently validated grid-aware fill. Cuts retained."
                    )
                    if item["partition"]:
                        item["partition"]["production_strategy"] = selected["strategy"]
    if (
        len(plans) == 1
        and not overrides
        and c.strategy == "auto"
        and c.optimized
        and not c.compensation_mm
        and c.underlays == ["NONE"]
        and c.tatami_angle == 0
        and len(doc["commands"]) <= 3000
        and v.regions[0].quality_assessment.classification
        != "potential_compression_artifact"
    ):
        item = choices[0]
        facts = item["features"]
        widths = facts["width_min_median_max_mm"]
        fallback = (
            doc["status"] == "unsupported"
            and item["strategy"] == "unsupported"
            and not item["tip"]
            and facts["area_mm2"] >= 25
            and facts["components"] <= 12
            and widths
            and widths[1] >= 1
            and facts["vertices"] <= 512
        )
        if fallback or (
            doc["status"] == "supported"
            and cuts(doc)
            and plans[0]["strategy"] == "tatami"
        ):
            from stitchai_engine.row_planning import replan_fill

            study = item["fill_search"] = dict(
                attempts=[], chosen=None, original_issues=item["issues"]
            )
            doc = replan_fill(
                doc,
                shapes[0],
                Profile(width=c.hoop_width, height=c.hoop_height, records=s.records),
                study,
                fallback=bool(fallback),
            )
            if study["chosen"]:
                plans = doc["plans"]
                cov = plans[0]["coverage"]["top"]
                item.update(
                    status="supported",
                    strategy="tatami",
                    issues=[],
                    coverage=cov["area_ratio"],
                    residual=cov["uncovered_area_mm2"],
                    reason="Validated alternate fill on every source component",
                )
                if item["partition"]:
                    item["partition"]["production_strategy"] = "tatami"
                    item["partition"]["path_split"] = len(
                        plans[0]["layers"][-1]["paths"]
                    ) > len(plans[0]["original_paths"])
    if (
        recovery
        and export
        and exact_source
        and c.optimized
        and c.strategy == "auto"
        and not overrides
        and c.underlays == ["NONE"]
        and not c.compensation_mm
        and c.tatami_angle == 0
        and all(
            r.quality_assessment.classification != "potential_compression_artifact"
            for r in v.regions
        )
    ):
        from stitchai_engine.object_planner import recover

        doc = recover(
            doc,
            shapes,
            choices,
            Profile(width=c.hoop_width, height=c.hoop_height, records=s.records),
            s.stitches,
            SatinStitchConfig(
                maximum_satin_width_mm=c.satin_max_mm,
                same_rail_spacing_mm=c.satin_spacing,
                alternating_progression_mm=c.satin_spacing / 2,
                max_stitches=s.stitches,
            ),
        )
        plans = doc["plans"]
    # Local opt-in recovery only. Preserve explicit settings and historical
    # exact-pigment paths. Every proposed layer still goes through native replay.
    if (
        recovery
        and s.compact_regions
        and base.strategy == "auto"
        and base.optimized
        and not overrides
        and not base.compensation_mm
        and base.underlays == ["NONE"]
        and not base.tatami_angle
        and not base.merge_delta
        and len(shapes) <= 16
        and not exact_source
        and len(shapes) > 1
        and pre.image.width * pre.image.height <= 262144
        and sum(pre.image.getchannel("A").histogram()[1:255]) >= 16
        and all(
            r.quality_assessment.classification != "potential_compression_artifact"
            for r in v.regions
        )
    ):
        from stitchai_engine.adaptive_fill import recover as adaptive_recover

        doc = adaptive_recover(doc, shapes, choices, s.stitches)
        plans = doc["plans"]
    if transform.get("pigment", {}).get("ambiguous"):
        # Persist uncertainty in the native document as well as the API result.
        from stitchai_engine.object_planner import build

        for p, item in zip(plans, choices, strict=True):
            if p["status"] == "supported":
                p["status"] = "review"
                p["issues"].append(
                    dict(
                        code="pigment",
                        message="Review uncertain edge colors against the approved source.",
                    )
                )
                item.update(status="review", issues=p["issues"])
        doc = build(doc, plans)
    if "pigment" in transform:
        for g, item in zip(shapes, choices, strict=True):
            x, y, xmax, ymax = g.bounds
            diameter = math.hypot(xmax - x, ymax - y)
            if 0 < diameter < 0.5:
                bound = math.ceil(base.width_mm * 5 / diameter) / 10
                item["size_advice"] = (
                    f"A 0.5 mm stitch cannot fit. Overall width must be at least {bound} mm "
                    "by the bounding diagonal alone. Recheck the hoop and all paths, or request an approved revision."
                )
                item["reason"] = item["size_advice"]
    tick("validating_geometry", canonical(doc["commands"]))
    native = canonical(doc)
    limit(len(native) <= s.artifact_bytes)
    verify(parse(native))
    quality = doc["status"].upper()
    if quality not in ("SUPPORTED", "UNSUPPORTED", "REVIEW"):
        quality = "INVALID"
    if quality != "INVALID" and (
        any(q["status"] != "supported" for q in plans)
        or doc["excluded"]
        or not doc["commands"]
    ):
        quality = (
            "UNSUPPORTED"
            if any(q["status"] == "unsupported" for q in plans)
            else "REVIEW"
        )
    tick("saving_native", canonical(doc["validation"]))
    files["design.stai"] = native
    tick("validating_export", native)
    status, reason = "NOT_REQUESTED", None
    if export:
        status, reason = (
            machine(doc, c, s, files, planned=True)
            if quality == "SUPPORTED"
            else ("REJECTED", "EXPORT_NOT_ELIGIBLE")
        )
    test = None
    if export and quality == "SUPPORTED":
        test = controller_test(doc, c, s, files, status)
    files["export_validation.json"] = canonical(
        dict(status=status.lower(), reason=reason)
    )
    tick("rendering", files.get("design.dst", files["export_validation.json"]))
    limit(len(native) <= s.temp_bytes)
    scene = load_scene(stai=native, limit=s.events)
    import json

    steps = json.loads(files.get("quantization.json", b"[]"))
    if steps:
        previous = [0.0, 0.0]
        for event, step in zip(scene["events"], steps, strict=True):
            point = [n / 10 for n in step["position_units"]]
            if event["op"] == "STITCH":
                event["quantized"] = [previous, point]
                event["invalid"] = False
                event["error"] = step["error_mm"]
            previous = point
    scene["export_status"] = status.lower()
    if reason:
        scene["warnings"].append(reason)
    scene["engine_version"] = ENGINE
    files["simulation_scene.json"] = canonical(scene)
    limit(len(files["simulation_scene.json"]) <= s.artifact_bytes)
    files["simulator.html"] = page(files["simulation_scene.json"])
    for name, kind, fabric in [
        ("technical", "technical", c.fabric),
        ("realistic", "realistic", c.fabric),
        ("transparent", "realistic", "transparent"),
    ]:
        files[name + ".png"] = png(render(scene, kind, size=c.size, fabric=fabric))
    files["technical.svg"] = render(scene, "technical", size=c.size, svg=True)
    tick("publishing", files["simulation_scene.json"])

    grid = (
        "Constrained search"
        if any(x.get("planner") for x in steps)
        else ("Nearest rounding" if steps else "No validated grid")
    )
    files["machine_profile.json"] = canonical(
        capability(Profile(width=c.hoop_width, height=c.hoop_height, records=s.records))
    )
    report = dict(
        diagnostics=dict(
            preprocessing=transform["method"],
            grid=grid,
            adjustments=sum(bool(x.get("adjusted")) for x in steps),
            profile="generic-dst-1",
            algorithm="ink-2 / " + doc["settings"]["search"] + " / grid-rows",
            trims=cuts(doc),
            palette=colors,
        ),
        engine=ENGINE,
        source=digest(data),
        config_hash=digest(canonical(c.model_dump())),
        quality=quality,
        machine=status,
        physical="UNVERIFIED",
        reason=reason,
        regions=choices,
        stitches=scene["stats"]["penetrations"],
        warnings=[asdict(w) for w in (*seg.warnings, *v.warnings)]
        + doc["reasons"]
        + scene["warnings"],
        stage_ms=times,
        stage_hashes=marks,
        stage_inputs=dict(zip(times, [digest(data), *marks.values()])),
        limits={
            key: getattr(s, key)
            for key in (
                "vertices",
                "edges",
                "stitches",
                "events",
                "records",
                "regions",
                "max_pixels",
                "preview",
                "artifact_bytes",
                "temp_bytes",
            )
        },
    )
    if test:
        report["controller"] = test
    files["configuration.json"] = canonical(c.model_dump())
    files["validation.json"] = canonical(report)
    files["artifact_manifest.json"] = canonical(
        {k: dict(size=len(b), sha256=digest(b)) for k, b in files.items()}
    )
    limit(
        sum(map(len, files.values())) <= s.temp_bytes
        and max(map(len, files.values())) <= s.artifact_bytes
    )
    return report, files
