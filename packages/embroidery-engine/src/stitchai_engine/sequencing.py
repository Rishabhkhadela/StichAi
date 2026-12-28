"""Machine-independent global planning in absolute millimeters."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from shapely.errors import ShapelyError
from shapely.geometry import LineString, Polygon, shape
from shapely.ops import nearest_points
from shapely.ops import unary_union

from .recent import Recent


class PlanError(ValueError):
    """Invalid input or an unsatisfiable hard constraint."""


@dataclass(frozen=True)
class SequencingConfig:
    optimized: bool = True
    hidden: bool = False
    routed: bool = False
    direct: bool = False
    reinforce: bool = False
    stop: bool = False
    trim_before: tuple = ()
    include_review: bool = False
    partial: bool = False
    trim_policy: str = "conservative"
    threshold: float = 8.0
    travel_weight: float = 1.0
    trim_weight: float = 4.0
    color_weight: float = 30.0
    stitched_weight: float = 1.0
    reinforcement_weight: float = 1.0
    max_paths: int = 2000
    max_commands: int = 200000
    max_edges: int = 100000
    candidates: int = 24
    search: str = "bounded"

    def __post_init__(self):
        if not all(isinstance(k, str) for k in self.trim_before):
            raise PlanError("invalid explicit trim path")
        if self.search not in (
            "greedy",
            "bounded",
            "orientation-1",
            "contour-2",
            "contour-3",
            "contour-4",
            "contour-5",
            "contour-6",
            "contour-7",
        ):
            raise PlanError("unknown optimizer")
        if self.trim_policy not in ("conservative", "distance", "explicit-only"):
            raise PlanError("unknown trim policy")
        values = (
            self.threshold,
            self.travel_weight,
            self.trim_weight,
            self.color_weight,
            self.stitched_weight,
            self.reinforcement_weight,
        )
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise PlanError("invalid cost or threshold")
        if min(self.max_paths, self.max_commands, self.max_edges, self.candidates) < 1:
            raise PlanError("invalid resource limit")


@dataclass
class Node:
    id: str
    region: str
    color: str
    layer: int
    role: str
    strategy: str
    points: tuple
    reversible: bool
    guard: object
    future: object
    minimum: float
    maximum: float
    rotatable: bool = False
    travel_guard: object = None
    density_limit: int = 16
    holes: object = None
    visibility: dict | None = None


class _TravelGuard:
    """Where a node may move, without the regions that lie over or under its own one.

    Most nodes never ask. So the neighbors are cut out at the first question, in the
    order in which they were found.
    """

    def __get__(self, node, owner=None):
        if node is None:
            return None
        area, own, near = node._travel
        if near:
            for other in near:
                if own.intersection(other).area > 1e-8:
                    area = area.difference(other)
            node._travel = area, own, None
        return area

    def __set__(self, node, area):
        node._travel = area, None, None


Node.travel_guard = _TravelGuard()


def point(raw):
    xy = raw["x_mm"], raw["y_mm"]
    if not all(math.isfinite(v) for v in xy):
        raise PlanError("nonfinite position")
    return xy


def legal(node, a, b):
    length = math.dist(a, b)
    return (
        length > 1e-9
        and node.minimum - 1e-8 <= length <= node.maximum + 1e-8
        and node.guard.covers(LineString((a, b)))
    )


_ALLOWED = Recent(4000)


def _allowed(area):
    """An area with the tolerance of a rounding step around it.

    One job reads its plans several times. The key is the geometry itself, so a changed
    plan never meets the limit of another one.
    """
    return _ALLOWED.get(area.wkb, lambda: area.buffer(1e-8))


def read_inputs(plans, cfg, constraints):
    nodes, edges, excluded, reviews, geoms = {}, set(), [], [], {}
    by_region = defaultdict(list)
    seen = set()

    def connect(left, right):
        for a in left:
            for b in right:
                edges.add((a, b))
                if len(edges) > cfg.max_edges:
                    raise PlanError("dependency limit")

    allowed = {"paths", "regions", "region_order", "groups", "color_order"}
    if not isinstance(constraints, dict) or set(constraints) - allowed:
        raise PlanError("unknown ordering constraints")
    # A plan without layers is only listed. It adds no path.
    if sum(bool(p.get("layers", True)) for p in plans) > cfg.max_paths:
        raise PlanError("region limit")
    total = 0
    for plan in plans:
        region, color, status = plan["region"], plan["color"], plan["status"]
        if not region or not color or region in seen:
            raise PlanError("invalid or duplicate region")
        seen.add(region)
        if status not in ("supported", "review", "unsupported"):
            raise PlanError("unknown source status")
        layers = plan["layers"]
        if status == "unsupported" or (status == "review" and not cfg.include_review):
            excluded.append(
                dict(
                    region=region,
                    reason=status,
                    issues=plan.get("issues", []),
                    paths=[p["path_id"] for l in layers for p in l["paths"]],
                )
            )
            continue
        if status == "review" or plan.get("issues"):
            reviews.append(region)
        if [l["role"] for l in layers] != ["UNDERLAY"] * (len(layers) - 1) + [
            "TOP_STITCH"
        ]:
            raise PlanError("invalid layer roles")
        original = shape(plan["original"])
        # Without compensation both are one shape. It cannot fill its own holes, has
        # the same topology and nothing beyond the bound.
        same = plan["original"] == plan["compensated"]
        comp = original if same else shape(plan["compensated"])
        if any(
            g.geom_type not in ("Polygon", "MultiPolygon")
            or not g.is_valid
            or g.is_empty
            for g in (original, comp)
        ):
            raise PlanError("invalid region geometry")
        polygons = (
            original.geoms if original.geom_type == "MultiPolygon" else [original]
        )
        holes = unary_union([Polygon(h) for p in polygons for h in p.interiors])
        if not same and comp.intersection(holes).area > 1e-8:
            raise PlanError("protected hole filled")
        geoms[region] = comp
        profile = plan["profile"]
        low, high = profile["minimum"], profile["maximum"]
        if not 0 < low <= high < math.inf:
            raise PlanError("invalid movement limits")
        settings = [profile[k] for k in ("max_compensation", "left", "right")]
        if not all(math.isfinite(x) and x >= 0 for x in settings):
            raise PlanError("invalid compensation limits")
        bound = min(settings[0], max(settings[1:])) + 1e-8

        def topology(g):
            return sorted(len(poly.interiors) for poly in getattr(g, "geoms", [g]))

        if not same and topology(comp) != topology(original):
            raise PlanError("changed component or hole topology")
        residual = (
            Polygon() if same else comp.difference(original.buffer(bound, quad_segs=64))
        )
        for patch in getattr(residual, "geoms", [residual]):
            if patch.is_empty:
                continue
            anchor = nearest_points(original, patch.representative_point())[0].coords[0]
            if any(math.dist(anchor, p) > bound for p in patch.exterior.coords):
                raise PlanError("compensation bound")
        footprint = shape(plan["footprint"]) if plan.get("footprint") else Polygon()
        previous = []
        for i, layer in enumerate(layers):
            allowed_types = (
                ("running", "tatami", "satin", "mixed")
                if layer["role"] == "TOP_STITCH"
                else ("center_walk", "edge_walk", "zigzag", "tatami")
            )
            if layer["strategy"].lower() not in allowed_types:
                raise PlanError("unknown layer strategy")
            if layer["order"] != i or not layer["paths"]:
                raise PlanError("empty or unordered layer")
            # The usual layer may use its whole region. Its limit is the region then.
            guard = comp
            if layer["permitted_geometry"] != plan["compensated"]:
                guard = shape(layer["permitted_geometry"]).intersection(comp)
            guard = _allowed(guard)
            if cfg.search in (
                "contour-2",
                "contour-3",
                "contour-4",
                "contour-5",
                "contour-6",
                "contour-7",
            ):
                from shapely import prepare

                prepare(guard)
            current = []
            cells = {}
            if (
                layer["strategy"].lower() == "mixed"
                and "partition_axis" in plan["coverage"]["top"]
            ):
                from .branches import validate_cells

                cells = validate_cells(
                    original, plan["coverage"]["top"], layer["paths"]
                )
            visibility = {}
            for p in layer["paths"]:
                key = p["path_id"]
                if key in nodes or not key:
                    raise PlanError("duplicate or empty path ID")
                if (region, color) != (p["source_region_id"], p["color_id"]):
                    raise PlanError("path provenance")
                total += len(p["needle_positions"])
                if len(nodes) >= cfg.max_paths or total > cfg.max_commands:
                    raise PlanError("input complexity limit")
                pts = tuple(map(point, p["needle_positions"]))
                strategy = layer["strategy"].lower()
                if strategy == "mixed":
                    strategy = p["stitch_type"]
                    if strategy not in ("satin", "tatami") or cfg.search not in (
                        "contour-2",
                        "contour-3",
                        "contour-4",
                        "contour-5",
                        "contour-6",
                        "contour-7",
                    ):
                        raise PlanError("invalid mixed path")
                    owners = [
                        o
                        for o in plan["coverage"]["top"]["ownership"]
                        if key in o["paths"]
                    ]
                    from shapely.geometry import box

                    if (
                        len(owners) != 1
                        or owners[0]["parent"] != region
                        or owners[0]["color"] != color
                        or owners[0]["strategy"] != strategy
                        or (cells and not cells[key].covers(LineString(pts)))
                        or not box(*owners[0]["bounds"])
                        .buffer(1e-8)
                        .covers(LineString(pts))
                    ):
                        raise PlanError("mixed path outside owned cell")
                reverse = (
                    layer["role"] == "TOP_STITCH"
                    and strategy in ("running", "tatami")
                    and not p["closed"]
                    and not p.get("locked", False)
                )
                n = Node(
                    key,
                    region,
                    color,
                    i,
                    layer["role"],
                    strategy,
                    pts,
                    reverse,
                    guard,
                    footprint,
                    low,
                    high,
                )
                n.holes = holes
                n.visibility = visibility
                n.travel_guard = guard
                if layer["strategy"].lower() == "mixed" and cfg.search in (
                    "contour-3",
                    "contour-4",
                    "contour-5",
                    "contour-6",
                    "contour-7",
                ):
                    if cells:
                        n.guard = cells[key].intersection(comp)
                    else:
                        n.guard = guard.intersection(
                            box(*owners[0]["bounds"]).buffer(1e-8)
                        )
                n.density_limit = profile.get("density_limit", 16)
                n.rotatable = (
                    strategy == "running"
                    and n.role == "TOP_STITCH"
                    and p["closed"]
                    and pts
                    and pts[0] == pts[-1]
                    and not p.get("locked", False)
                )
                if len(pts) < 2 or len(p["commands"]) != len(pts) - 1:
                    raise PlanError("path command count")
                # A line is covered iff every constituent segment is covered.
                # Keep per-movement checks for length and command provenance.
                if not n.guard.covers(LineString(pts)):
                    raise PlanError("invalid source movement")
                for a, b, c in zip(pts, pts[1:], p["commands"]):
                    if (
                        not (
                            1e-9 < math.dist(a, b)
                            and low - 1e-8 <= math.dist(a, b) <= high + 1e-8
                        )
                        or point(c["point"]) != b
                        or c["command_type"] != "STITCH"
                        or (c["source_region_id"], c["color_id"]) != (region, color)
                    ):
                        raise PlanError("invalid source movement")
                nodes[key] = n
                current.append(key)
            connect(previous, current)
            by_region[region].extend(current)
            previous = current
    if set(cfg.trim_before) - nodes.keys():
        raise PlanError("unknown explicit trim path")
    for a, b in constraints.get("paths", []):
        if a not in nodes or b not in nodes:
            raise PlanError("missing dependency node")
        connect([a], [b])
    region_edges = [tuple(pair) for pair in constraints.get("regions", [])]
    order = constraints.get("region_order", [])
    region_edges.extend(zip(order, order[1:]))
    for a, b in region_edges:
        if a not in by_region or b not in by_region:
            raise PlanError("missing region dependency")
        connect(by_region[a], by_region[b])
    colors = constraints.get("color_order", [])
    place = {region: i for i, region in enumerate(order)}
    for a, b in zip(colors, colors[1:]):
        left = [k for k, n in nodes.items() if n.color == a]
        right = [k for k, n in nodes.items() if n.color == b]
        if not left or not right:
            raise PlanError("missing color")
        if len(edges) + len(left) * len(right) > cfg.max_edges:
            # Many objects make too many pairs. The unbroken region order above
            # already demands the same, when every region of `a` comes before `b`.
            before = [place.get(nodes[k].region, math.inf) for k in left]
            after = [place.get(nodes[k].region, -math.inf) for k in right]
            if max(before) < min(after):
                continue
        connect(left, right)
    grouped = set()
    for group in constraints.get("groups", []):
        members = set(group)
        if (
            not members
            or len(members) != len(group)
            or members - grouped != members
            or members - set(nodes)
        ):
            raise PlanError("invalid locked group")
        grouped.update(members)
        for a, b in list(edges):
            if a not in members and b in members:
                connect([a], group[:1])
            if a in members and b not in members:
                connect(group[-1:], [b])
        for a, b in zip(group, group[1:]):
            connect([a], [b])
    from shapely import STRtree

    keys = list(geoms)
    index = STRtree(list(geoms.values())) if len(keys) > 96 else None
    comparisons = 0
    following = defaultdict(set)
    for a, b in region_edges:
        following[a].add(b)
    reachable = {}

    def ordered(a, b):
        """Whether a declared order already decides which of two regions comes first."""
        if a in place and b in place:
            # Each region of the unbroken order follows the one before it.
            return a != b
        for start, goal in ((a, b), (b, a)):
            if start not in reachable:
                pending, visited = list(following[start]), set()
                while pending:
                    nxt = pending.pop()
                    if nxt not in visited:
                        visited.add(nxt)
                        pending.extend(following[nxt] - visited)
                reachable[start] = visited
            if goal in reachable[start]:
                return True
        return False

    near = defaultdict(list)
    for i, (a, g) in enumerate(geoms.items()):
        others = (
            keys[i + 1 :]
            if index is None
            else [keys[j] for j in sorted(index.query(g)) if j > i]
        )
        comparisons += len(others)
        if comparisons > cfg.max_edges:
            raise PlanError("region comparison limit")
        for b in others:
            near[a].append(geoms[b])
            near[b].append(g)
            if ordered(a, b):
                continue
            if g.intersection(geoms[b]).area > 1e-8:
                reviews.append(f"unresolved overlap {a}/{b}")
    for region, g in geoms.items():
        for k in by_region[region] if near[region] else ():
            nodes[k]._travel = nodes[k].travel_guard, g, near[region]
    return nodes, edges, excluded, reviews


def transition(prev, n, a, b, cfg, *, scoring=False):
    distance = math.dist(a, b)
    change = prev is not None and prev.color != n.color
    local = prev is not None and prev.region == n.region and not change
    # Only reuse symmetric line containment for this very same layer guard.
    # Never bypass hole-crossing diagnostics during emission or stream replay.
    shared = (
        local
        and distance
        and prev.travel_guard is n.travel_guard
        and n.visibility is not None
    )
    key = (a, b) if shared and a < b else (b, a)
    cached = n.visibility.get(key) if shared else None
    need_line = (
        not scoring
        or ((cfg.direct or cfg.hidden) and local)
        or (local and cached is None)
    )
    segment = LineString((a, b)) if need_line and distance else None
    inside = local and (
        not distance
        or (
            cached
            if cached is not None
            else (
                prev.travel_guard.covers(segment)
                and (
                    prev.travel_guard is n.travel_guard
                    or n.travel_guard.covers(segment)
                )
            )
        )
    )
    if shared and cached is None and len(n.visibility) < 8192:
        n.visibility[key] = inside
    kind = "jump" if distance else "stationary"
    if (
        (cfg.direct or (cfg.hidden and n.role == "UNDERLAY"))
        and inside
        and distance
        and prev.layer == n.layer
        and legal(n, a, b)
    ):
        if cfg.hidden and n.role == "UNDERLAY" and n.future.covers(segment):
            kind = "hidden"
        elif cfg.direct:
            kind = "connector"
    exposed = bool(prev and distance and not inside)
    if n.id in cfg.trim_before:
        kind = "jump" if distance else "stationary"
    trim = bool(
        prev
        and (
            n.id in cfg.trim_before
            or change
            or (
                kind == "jump"
                and (
                    (cfg.trim_policy != "explicit-only" and distance > cfg.threshold)
                    or (cfg.trim_policy == "conservative" and exposed)
                )
            )
        )
    )
    return dict(
        kind=kind,
        distance=distance,
        trim=trim,
        color_change=change,
        potential_exposure=exposed,
        crosses_protected_hole=bool(
            not scoring
            and segment
            and (segment.crosses(n.holes) or (prev and segment.crosses(prev.holes)))
        ),
        changes_region=bool(prev and prev.region != n.region),
    )


def oriented(node, orientation):
    if isinstance(orientation, str):
        i = int(orientation.split(":")[1])
        if not node.rotatable or not 0 < i < len(node.points) - 1:
            raise PlanError("illegal closed path entry")
        return node.points[i:-1] + node.points[: i + 1]
    return node.points[::-1] if orientation else node.points


def rank_entries(choices, prev, nodes, pos, cfg):
    """Exact branch and bound using the same stable tie break as exhaustive scoring."""
    if len(choices) == 1:
        return choices[0][:5]
    best = None
    for floor, index, i, key, rev, entry in sorted(choices):
        if best and (floor, index, i) >= best[:3]:
            break
        t = transition(prev, nodes[key], pos, entry, cfg, scoring=True)
        weight = (
            cfg.stitched_weight
            if t["kind"] in ("hidden", "connector")
            else cfg.travel_weight
        )
        cost = (
            t["distance"] * weight
            + t["trim"] * cfg.trim_weight
            + t["color_change"] * cfg.color_weight
        )
        candidate = (cost, index, i, key, rev)
        if not best or candidate < best:
            best = candidate
    return best


def route(nodes, edges, cfg, optimize, groups):
    from heapq import heappush, heappop

    successors = defaultdict(list)
    counts = Counter(b for a, b in edges)
    for a, b in sorted(edges):
        successors[a].append(b)
    rank = {key: i for i, key in enumerate(nodes)}
    ready = []
    for key in nodes:
        if not counts[key]:
            heappush(ready, (rank[key], key))
    result = []
    prev = None
    pos = (0.0, 0.0)
    forced = {a: b for group in groups for a, b in zip(group, group[1:])}
    while ready:
        if prev and prev.id in forced:
            from heapq import heapify

            key = forced[prev.id]
            item = (rank[key], key)
            if item not in ready:
                raise PlanError("impossible locked group")
            ready.remove(item)
            heapify(ready)
            candidates = [item]
        else:
            candidates = [
                heappop(ready)
                for _ in range(min(len(ready), cfg.candidates if optimize else 1))
            ]
        choices = []
        for index, key in candidates:
            n = nodes[key]
            orientations = [False]
            if optimize and n.reversible:
                orientations.append(True)
            if optimize and n.rotatable:
                orientations.extend(
                    f"entry:{i}"
                    for i in range(1, min(cfg.candidates, len(n.points) - 1))
                )
            for orientation_index, rev in enumerate(orientations):
                entry = (
                    n.points[int(rev[6:])]
                    if isinstance(rev, str)
                    else n.points[-1 if rev else 0]
                )
                # Nonnegative costs. Even an ideal connector cannot beat this.
                change = prev is not None and prev.color != n.color
                distance = math.dist(pos, entry)
                forced_trim = prev is not None and (change or n.id in cfg.trim_before)
                floor = (
                    distance * min(cfg.travel_weight, cfg.stitched_weight)
                    + forced_trim * cfg.trim_weight
                    + change * cfg.color_weight
                )
                choices.append((floor, index, orientation_index, key, rev, entry))
        _, _, _, key, rev = rank_entries(choices, prev, nodes, pos, cfg)
        for item in candidates:
            if item[1] != key:
                heappush(ready, item)
        result.append((key, rev))
        prev = nodes[key]
        pos = (
            prev.points[int(rev[6:])]
            if isinstance(rev, str)
            else prev.points[0 if rev else -1]
        )
        for b in successors[key]:
            counts[b] -= 1
            if not counts[b]:
                heappush(ready, (rank[b], b))
    if len(result) != len(nodes):
        raise PlanError("dependency-cycle")
    return result


def hidden_bend(previous, node, a, b):
    """One intermediate puncture. Eligibility is checked per leg, then replayed."""
    if (
        not previous
        or previous.region != node.region
        or previous.layer != node.layer
        or previous.color != node.color
        or previous.role != "UNDERLAY"
        or node.role != "UNDERLAY"
    ):
        return None
    d = math.dist(a, b)
    if not d or d > 2 * node.maximum:
        return None
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    for offset in (0, 0.5, -0.5, 1, -1, 2, -2, 3, -3):
        mid = ((a[0] + b[0]) / 2 - uy * offset, (a[1] + b[1]) / 2 + ux * offset)
        if all(
            legal(node, x, y)
            and previous.travel_guard.covers(line)
            and node.travel_guard.covers(line)
            and node.future.covers(line)
            and (
                node.holes.is_empty or not line.relate_pattern(node.holes, "T********")
            )
            for x, y in [(a, mid), (mid, b)]
            for line in [LineString((x, y))]
        ):
            return mid
    return None


def emit(nodes, order, cfg):
    stream, decisions, warnings = [], [], []
    prev = None
    pos = (0.0, 0.0)

    def add(op, n, tag, xy=None):
        if len(stream) >= cfg.max_commands:
            raise PlanError("command limit")
        stream.append(
            dict(
                id=len(stream),
                op=op,
                tag=tag,
                point=xy,
                path=n.id,
                region=n.region,
                color=n.color,
                layer=n.layer,
            )
        )

    cell = lambda p: (math.floor(p[0] / 0.5), math.floor(p[1] / 0.5))
    density = Counter(cell(p) for k, r in order for p in oriented(nodes[k], r)[1:])

    def tie(n, pts, tag):
        if not cfg.reinforce:
            return
        # Follow an existing validated segment out and back to the anchor.
        a, b = pts[:2]
        d = math.dist(a, b)
        step = max(n.minimum, min(1.0, d))
        q = tuple(x + (y - x) * step / d for x, y in zip(a, b))
        extra = Counter(map(cell, (q, a)))
        if legal(n, a, q) and all(
            density[k] + v <= n.density_limit for k, v in extra.items()
        ):
            density.update(extra)
            add("STITCH", n, tag, q)
            add("STITCH", n, tag, a)
        else:
            warnings.append(f"{tag} unavailable for {n.id}")

    for key, rev in order:
        n = nodes[key]
        pts = oriented(n, rev)
        t = transition(prev, n, pos, pts[0], cfg)
        bend = None
        if (
            cfg.hidden
            and cfg.routed
            and t["trim"]
            and t["kind"] == "jump"
            and n.id not in cfg.trim_before
            and len(stream) + 2 <= cfg.max_commands
        ):
            candidate = hidden_bend(prev, n, pos, pts[0])
            if candidate:
                hits = Counter(map(cell, (candidate, pts[0])))
                if all(density[k] + v <= n.density_limit for k, v in hits.items()):
                    bend = candidate
                    density[cell(bend)] += 1
                    t.update(
                        kind="hidden",
                        trim=False,
                        via=bend,
                        potential_exposure=False,
                        distance=math.dist(pos, bend) + math.dist(bend, pts[0]),
                    )
        if t["kind"] in ("hidden", "connector"):
            if density[cell(pts[0])] + 1 > n.density_limit:
                t.update(
                    kind="jump",
                    trim=(
                        cfg.trim_policy != "explicit-only"
                        and t["distance"] > cfg.threshold
                    ),
                    reason="added penetration limit",
                )
            else:
                density[cell(pts[0])] += 1
        decisions.append(dict(path=key, reversed=rev, **t))
        if t["trim"]:
            tie(prev, old_pts[::-1], "tie_off")
            add("TRIM", prev, "transition")
        if t["color_change"]:
            add("COLOR_CHANGE", n, "transition")
        if t["distance"]:
            if bend:
                add("STITCH", n, "hidden", bend)
            stitched = t["kind"] in ("hidden", "connector")
            add("STITCH" if stitched else "JUMP", n, t["kind"], pts[0])
        if prev is None or t["trim"]:
            tie(n, pts, "tie_in")
        for p in pts[1:]:
            add("STITCH", n, "original", p)
        prev, pos, old_pts = n, pts[-1], pts
    if prev:
        tie(prev, old_pts[::-1], "tie_off")
        if cfg.stop:
            add("STOP", prev, "requested")
        add("END", prev, "terminal")
    return stream, decisions, warnings


def optimize_entries(nodes, order, cfg):
    """Viterbi over allowed endpoint directions. Keep order, dependencies and cuts."""
    states = [(0.0, (), None, (0.0, 0.0))]
    for key, prior in order:
        n = nodes[key]
        frontier = []
        for rev in [False, True] if n.reversible else [prior]:
            pts = oriented(n, rev)

            def score(state):
                old, _, prev, end = state
                t = transition(prev, n, end, pts[0], cfg, scoring=True)
                return (
                    old
                    + t["distance"]
                    * (
                        cfg.travel_weight
                        if t["kind"] in ("jump", "stationary")
                        else cfg.stitched_weight
                    )
                    + (
                        1000000
                        if cfg.search
                        in (
                            "contour-2",
                            "contour-3",
                            "contour-4",
                            "contour-5",
                            "contour-6",
                            "contour-7",
                        )
                        else cfg.trim_weight
                    )
                    * t["trim"]
                    + cfg.color_weight * t["color_change"]
                )

            # Preserve first-wins ties and reuse the exact scored state.
            weight, _, best = min((score(st), i, st) for i, st in enumerate(states))
            frontier.append((weight, best[1] + ((key, rev),), n, pts[-1]))
        states = frontier
    return list(min(states, key=lambda item: item[0])[1])


def around_counter(nodes):
    """Walk bottom rows, one side, top rows and return on the other side."""
    from itertools import groupby

    if len({n.region for n in nodes.values()}) != 1 or not all(
        n.reversible
        and n.strategy == "tatami"
        and abs(n.points[0][1] - n.points[-1][1]) < 1e-8
        for n in nodes.values()
    ):
        return
    key = lambda n: round(n.points[0][1], 7)
    rows = [
        sorted(group, key=lambda n: min(n.points[0][0], n.points[-1][0]))
        for _, group in groupby(sorted(nodes.values(), key=key), key)
    ]
    split = [i for i, r in enumerate(rows) if len(r) == 2]
    if (
        not split
        or split != list(range(min(split), max(split) + 1))
        or any(len(r) > 2 for r in rows)
    ):
        return
    for side in [0, 1]:
        path = (
            [r[0] for r in rows[: min(split)]]
            + [rows[i][side] for i in split]
            + [r[0] for r in rows[max(split) + 1 :]]
            + [rows[i][1 - side] for i in reversed(split)]
        )
        yield [(n.id, False) for n in path]


def contour_orders(nodes):
    """Trace opposing banks from the lowest split. Never omit a span."""
    if len({n.region for n in nodes.values()}) != 1 or not all(
        n.reversible
        and n.strategy == "tatami"
        and abs(n.points[0][1] - n.points[-1][1]) < 1e-8
        for n in nodes.values()
    ):
        return
    rows = defaultdict(list)
    for n in nodes.values():
        rows[round(n.points[0][1], 7)].append(n)
    rows = [
        sorted(rows[y], key=lambda n: min(n.points[0][0], n.points[-1][0]))
        for y in sorted(rows)
    ]
    if max(map(len, rows)) < 2:
        return
    # A tour may enter at either bank and finish at a cap. Dropping the
    # closing edge of an open tour can remove a real cut without adding travel.
    splits = [i for i, row in enumerate(rows) if len(row) > 1]
    if max(map(len, rows)) == 2 and splits == list(range(splits[0], splits[-1] + 1)):
        a, b = splits[0], splits[-1] + 1
        low = [r[0] for r in rows[:a]]
        high = [r[0] for r in rows[b:]]
        left = [r[0] for r in rows[a:b]]
        right = [r[1] for r in rows[a:b]]
        for pieces in [(low, left, high, right[::-1]), (low, right, high, left[::-1])]:
            for j in (1, 2, 3):
                yield [(n.id, False) for part in pieces[j:] + pieces[:j] for n in part]
        return
    for direction in (rows, rows[::-1]):
        for side in (0, -1):
            outward = [r[side] for r in direction]
            back = [n for row in direction[::-1] for n in row if n is not row[side]]
            yield [(n.id, False) for n in outward + back]


def sequence(plans, cfg=SequencingConfig(), constraints=None):
    from .sequencing_validation import replay

    try:
        nodes, edges, excluded, reviews = read_inputs(plans, cfg, constraints or {})
        if not nodes or (excluded and not cfg.partial):
            return dict(
                status=(
                    "unsupported"
                    if any(e["reason"] == "unsupported" for e in excluded)
                    else "review"
                ),
                excluded=excluded,
                commands=[],
                errors=["ineligible input"],
            )
        groups = (constraints or {}).get("groups", [])

        # Local only. No geometry, settings, thread or dependency changes can
        # occur inside a search. Each distinct order receives independent replay.
        evaluated = {}

        def evaluate(order):
            signature = tuple(order)
            if signature in evaluated:
                return evaluated[signature]
            stream, decisions, warnings = emit(nodes, order, cfg)
            report = replay(nodes, edges, stream, order, cfg, groups)
            result = dict(
                order=order,
                commands=stream,
                decisions=decisions,
                validation=report,
                warnings=warnings,
            )

            if len(evaluated) < 12 and len(stream) <= 4000:
                evaluated[signature] = result
            return result

        variants = [evaluate(route(nodes, edges, cfg, False, groups))]
        if cfg.optimized:
            try:
                order = route(nodes, edges, cfg, True, groups)
                variants.append(evaluate(order))
                # A bounded adjacent-swap pass on small jobs uses the actual replay objective.
                if (
                    cfg.search
                    in (
                        "bounded",
                        "orientation-1",
                        "contour-2",
                        "contour-3",
                        "contour-4",
                        "contour-5",
                        "contour-6",
                        "contour-7",
                    )
                    and len(order) <= 8
                    and len(variants[-1]["commands"]) <= 1000
                    and not groups
                ):
                    for i in range(len(order) - 1):
                        if (order[i][0], order[i + 1][0]) in edges:
                            continue
                        trial = order[:]
                        trial[i : i + 2] = reversed(trial[i : i + 2])
                        candidate = evaluate(trial)
                        if (
                            not candidate["validation"]["errors"]
                            and candidate["validation"]["objective"]
                            < variants[-1]["validation"]["objective"]
                        ):
                            variants[-1] = candidate
                            order = trial
                if (
                    cfg.search
                    in (
                        "orientation-1",
                        "contour-2",
                        "contour-3",
                        "contour-4",
                        "contour-6",
                        "contour-7",
                    )
                    and 1
                    < len(nodes)
                    <= (
                        180
                        if cfg.search
                        in (
                            "contour-2",
                            "contour-3",
                            "contour-4",
                            "contour-5",
                            "contour-6",
                            "contour-7",
                        )
                        else 128
                    )
                    and len(variants[0]["commands"]) <= 4000
                    and not groups
                ):
                    trials = [variants[0]["order"], order]
                    if not edges:
                        trials.extend(around_counter(nodes))
                        if cfg.search in (
                            "contour-2",
                            "contour-3",
                            "contour-4",
                            "contour-5",
                            "contour-6",
                            "contour-7",
                        ):
                            trials.extend(contour_orders(nodes))
                    tried = set()
                    for trial in trials:
                        if cfg.search in (
                            "contour-2",
                            "contour-3",
                            "contour-4",
                            "contour-5",
                            "contour-6",
                            "contour-7",
                        ):
                            if tuple(trial) in tried:
                                continue
                            tried.add(tuple(trial))
                            if any(
                                not v["warnings"]
                                and not v["validation"]["errors"]
                                and not any(c["op"] == "TRIM" for c in v["commands"])
                                for v in variants
                            ):
                                break
                        candidate = evaluate(optimize_entries(nodes, trial, cfg))
                        if (
                            not candidate["validation"]["errors"]
                            and not candidate["warnings"]
                        ):
                            variants.append(candidate)
            except PlanError as exc:
                if str(exc) != "command limit":
                    raise
        baseline = variants[0]
        valid = [v for v in variants if not v["validation"]["errors"]]
        if not valid or baseline not in valid:
            raise PlanError("baseline replay: " + str(baseline["validation"]["errors"]))
        if (
            cfg.search
            in (
                "contour-2",
                "contour-3",
                "contour-4",
                "contour-5",
                "contour-6",
                "contour-7",
            )
            and cfg.optimized
        ):
            clean = [v for v in valid if not v["warnings"]]
            if (
                cfg.search
                in ("contour-3", "contour-4", "contour-5", "contour-6", "contour-7")
                and clean
                and min(v["validation"]["command_counts"]["TRIM"] for v in clean)
            ):
                from .bridges import bridge_order

                if (
                    cfg.search in ("contour-4", "contour-5", "contour-6", "contour-7")
                    and not edges
                    and not groups
                    and len(baseline["commands"])
                    <= (5500 if cfg.search == "contour-7" else 3000)
                ):
                    from .chain_search import alternatives, regional_orders

                    search = (
                        regional_orders
                        if cfg.search in ("contour-6", "contour-7")
                        else alternatives
                    )

                    def proposals():
                        yield from search(nodes, clean, cfg)
                        if cfg.search == "contour-7":
                            from .chain_search import short_transfers

                            best = min(
                                clean,
                                key=lambda v: (
                                    v["validation"]["command_counts"]["TRIM"],
                                    v["validation"]["objective"],
                                ),
                            )
                            yield from short_transfers(nodes, [best], cfg)

                    for trial in proposals():
                        if any(v["order"] == trial for v in clean):
                            continue
                        try:
                            candidate = evaluate(trial)
                        except PlanError as exc:
                            if str(exc) == "command limit":
                                continue
                            raise
                        if (
                            not candidate["validation"]["errors"]
                            and not candidate["warnings"]
                        ):
                            clean.append(candidate)
                seen = set()
                for v in sorted(
                    clean,
                    key=lambda v: (
                        v["validation"]["command_counts"]["TRIM"],
                        v["validation"]["objective"],
                    ),
                ):
                    signature = tuple(v["order"])
                    if signature in seen:
                        continue
                    if len(seen) >= 4:
                        break
                    seen.add(signature)
                    stream = bridge_order(nodes, v["commands"], cfg)
                    if not stream:
                        continue
                    report = replay(nodes, edges, stream, v["order"], cfg, groups)
                    if report["errors"]:
                        continue
                    via = defaultdict(list)
                    for c in stream:
                        if c["tag"] == "connector":
                            via[c["path"]].append(c["point"])
                    decisions = []
                    terminal = (0.0, 0.0)
                    for d in v["decisions"]:
                        points = via[d["path"]]
                        if points:
                            d = dict(
                                d,
                                kind="connector",
                                trim=False,
                                potential_exposure=False,
                                crosses_protected_hole=False,
                                via=points[:-1],
                                distance=LineString([terminal, *points]).length,
                            )
                        decisions.append(d)
                        terminal = oriented(nodes[d["path"]], d["reversed"])[-1]
                    clean.append(
                        dict(v, commands=stream, decisions=decisions, validation=report)
                    )
                    if not report["command_counts"]["TRIM"]:
                        break
            best = min(
                clean or valid,
                key=lambda v: (
                    sum(c["op"] == "TRIM" for c in v["commands"]),
                    v["validation"]["objective"],
                ),
            )
        else:
            best = min(valid, key=lambda v: v["validation"]["objective"])
        return dict(
            status="review" if excluded or reviews or best["warnings"] else "supported",
            region_count=len(plans),
            included_regions=sorted({n.region for n in nodes.values()}),
            source_coverage={p["region"]: p.get("coverage") for p in plans},
            source_issues={p["region"]: p.get("issues", []) for p in plans},
            initial_thread=nodes[best["order"][0][0]].color,
            origin=(0.0, 0.0),
            excluded=excluded,
            reviews=reviews,
            edges=sorted(edges),
            baseline=baseline,
            **best,
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        AttributeError,
        ShapelyError,
    ) as exc:
        return dict(status="invalid", errors=[str(exc)], commands=[])
