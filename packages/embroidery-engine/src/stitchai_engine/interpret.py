"""Artwork to object graph. Every rule is geometric and is recorded with its reason.

No artwork name, sample hash or fixed palette is used here. Anything this module
cannot decide is marked for confirmation, and nothing visible is dropped in silence.
"""

import hashlib
import io
import math
from dataclasses import asdict, dataclass

import numpy as np
from PIL import Image
from shapely import affinity, contains_xy
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union

from . import imaging, linework, stroke_graph
from .object_graph import (
    EmbroideryObject,
    Evidence,
    Intent,
    ObjectGraph,
    Relation,
    Stroke,
    polygon_record,
)
from .ruling import straighten

UP = 4


@dataclass(frozen=True)
class InterpretConfig:
    width_mm: float = 96.0
    height_mm: float | None = None
    crop: tuple[int, int, int, int] | None = None
    exclude: tuple[tuple[int, int, int, int], ...] = ()
    panel: int | None = None
    max_inks: int = 12
    line_width: float = 1.15
    satin_width: float = 6.6
    satin_floor: float = 0.7
    smallest_area: float = 0.35
    smallest_opening: float = 0.3
    tuck: float = 0.35
    detect_frames: bool = True
    max_objects: int = 600

    def __post_init__(self):
        for k in (
            "width_mm",
            "line_width",
            "satin_width",
            "satin_floor",
            "smallest_area",
            "smallest_opening",
        ):
            v = getattr(self, k)
            if type(v) not in (int, float) or not math.isfinite(v) or v <= 0:
                raise ValueError("invalid " + k)
        if not 2 <= self.width_mm <= 400 or not 0 <= self.tuck <= 1:
            raise ValueError("invalid interpretation size")


class _Frame:
    """Pixel to millimeter mapping. Y points up and the origin is the center."""

    def __init__(self, bounds, width_mm, height_mm=None):
        x0, y0, x1, y1 = bounds
        scale = width_mm / (x1 - x0)
        if height_mm:
            scale = min(scale, height_mm / (y1 - y0))
        self.scale = scale
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2

    def point(self, x, y):
        return (x - self.cx) * self.scale, (self.cy - y) * self.scale

    def shape(self, g):
        s = self.scale
        return affinity.affine_transform(g, [s, 0, 0, -s, -self.cx * s, self.cy * s])


def _open(raw):
    im = Image.open(io.BytesIO(raw))
    if im.width * im.height > 16_000_000:
        raise ValueError("image has too many pixels")
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        base = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(base, rgba)
    return im.convert("RGB")


def _select(im, cfg, notes):
    """Apply the crop, or pick a single artwork card inside a screenshot."""
    if cfg.crop:
        return im.crop(cfg.crop), tuple(cfg.crop)
    panels = imaging.find_panels(im)
    if not panels:
        return im, (0, 0, *im.size)
    if cfg.panel is not None:
        if not 0 <= cfg.panel < len(panels):
            raise ValueError("unknown artwork panel")
        box = panels[cfg.panel].box
    elif len(panels) == 1:
        box = panels[0].box
        notes.append("one artwork card was found and its page background was ignored")
    else:
        raise ValueError(f"{len(panels)} separate artworks found. Choose one of them")
    # Stay clear of the rounded card edge and its shadow.
    inset = 4
    box = (box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset)
    return im.crop(box), box


def _reduce(im, notes, limit=700):
    """Bound work on large inputs. Lines stay several samples wide."""
    if max(im.size) <= limit:
        return im, 1.0
    k = limit / max(im.size)
    notes.append(f"image was reduced to {k:.2f} of its size for tracing")
    size = (round(im.width * k), round(im.height * k))
    return im.resize(size, Image.Resampling.LANCZOS), k


def _halo(mask, others, up):
    """True when a color exists only as a thin seam between two other colors."""
    # Half resolution is enough for a yes or no answer.
    mask, others = mask[::2, ::2], others[::2, ::2]
    core = imaging.opening(mask, 0.8 * up)
    kept = core.sum() / max(1, mask.sum())
    if kept >= 0.35:
        return False
    near = imaging.dilate(others, 1.1 * up)
    return (mask & near).sum() / max(1, mask.sum()) > 0.75


def _masks(field, inks):
    """One mask per thread. Seam colors join the neighbor they blend from."""
    up = np.stack(
        [
            np.clip(
                imaging.resize(imaging.gaussian(field.absorbance[..., k], 0.45), UP),
                0,
                1,
            )
            for k in range(3)
        ],
        axis=-1,
    )
    density = up.max(axis=2)
    peak = imaging.gaussian(imaging.window_max(density, 2 * UP), UP)
    drawn = density > np.maximum(0.16, 0.5 * peak)
    names = list(range(len(inks)))
    while True:
        layers = imaging.ink_layers(up, [inks[i] for i in names], blend=2 * UP)
        # Neighboring samples vote, so thread texture does not split one color.
        layers = np.stack([imaging.gaussian(v, 0.8 * UP) for v in layers])
        owner = np.where(drawn, layers.argmax(axis=0), -1)
        if len(names) < 3:
            break
        seam = None
        for slot in sorted(range(len(names)), key=lambda s: inks[names[s]].share):
            mask = owner == slot
            if not mask.any() or _halo(mask, (owner >= 0) & ~mask, UP):
                seam = slot
                break
        if seam is None:
            break
        names.pop(seam)
    return density, drawn, owner, names


def _flat_masks(flat):
    """One mask per exact color, with subpixel edges from the color coverage."""
    cover = np.stack([imaging.resize(v, UP) for v in flat.coverage])
    drawn = cover[0] < 0.5
    owner = np.where(drawn, cover[1:].argmax(axis=0), -1)
    total = float(flat.coverage[1:].sum())
    inks = tuple(
        imaging.Ink(
            "ink-%02d" % i,
            rgb,
            None,
            round(float(flat.coverage[i + 1].sum()) / total, 6),
        )
        for i, rgb in enumerate(flat.palette[1:])
    )
    return inks, np.clip(1 - cover[0], 0, 1), drawn, owner


def _clean(mask, up, opening_px):
    """Remove pixel crumbs that no thread could show. Real open spaces are kept."""
    mask, filled = imaging.fill_small_holes(mask, max(2, int(opening_px)))
    mask, crumbs = imaging.drop_small(mask, max(2, int(0.8 * up * up)))
    return mask, filled, crumbs


def _polygons(mask, minimum=4.0):
    field = imaging.gaussian(mask.astype(np.float32), 1.6) - 0.5
    out = []
    for g in imaging.field_polygons(field, 0.0, minimum_area=minimum):
        g = g.simplify(0.35)
        if g.is_valid and g.geom_type == "Polygon" and not g.is_empty:
            out.append(g)
        else:
            g = g.buffer(0)
            out += [
                p
                for p in getattr(g, "geoms", [g])
                if p.geom_type == "Polygon" and p.area > minimum
            ]
    return out


def _crop_mask(polygon, shape_, margin=4):
    x0, y0, x1, y1 = polygon.bounds
    x0, y0 = max(0, int(x0) - margin), max(0, int(y0) - margin)
    x1 = min(shape_[1], int(math.ceil(x1)) + margin)
    y1 = min(shape_[0], int(math.ceil(y1)) + margin)
    yy, xx = np.mgrid[y0:y1, x0:x1] + 0.5
    return contains_xy(polygon, xx, yy), x0, y0


def _graph(mask, density, x0, y0, *, smoothing, bridge=0.0):
    h, w = mask.shape
    window = None if density is None else density[y0 : y0 + h, x0 : x0 + w]
    return stroke_graph.build(
        mask,
        density=window,
        smoothing=smoothing,
        minimum_pixels=6,
        bridge=bridge,
        support=0.10,
    )


def _strokes(graph, frame, x0, y0, members=None):
    out = []
    for i in range(len(graph.strokes)) if members is None else members:
        s = graph.strokes[i]
        pts = tuple(
            tuple(round(v, 4) for v in frame.point(x + x0, y + y0)) for x, y in s.points
        )
        out.append(
            Stroke(s.a, s.b, pts, tuple(round(w * frame.scale, 4) for w in s.widths))
        )
    return tuple(out)


def _girth(strokes):
    """Length-weighted width quantiles of a stroke network in millimeters."""
    widths, weight = [], []
    for s in strokes:
        p = np.array(s.points)
        d = np.hypot(*np.diff(p, axis=0).T)
        w = np.array(s.widths)
        widths.append((w[1:] + w[:-1]) / 2)
        weight.append(d)
    w, m = np.concatenate(widths), np.concatenate(weight)
    order = np.argsort(w)
    w, m = w[order], np.cumsum(m[order])
    q = lambda f: float(w[min(len(w) - 1, np.searchsorted(m, f * m[-1]))])
    return dict(p10=q(0.1), p50=q(0.5), p90=q(0.9), p98=q(0.98), length=float(m[-1]))


def _lattice(polygon, scale, density):
    """Regular open grid: many small similar openings to bare cloth at an even pitch."""
    holes = []
    for r in polygon.interiors:
        h = Polygon(r)
        x, y = h.representative_point().coords[0]
        if density[int(y), int(x)] < 0.35:
            holes.append(h)
    small = [h for h in holes if h.area * scale**2 < 9]
    if len(small) < 9:
        return None
    c = np.array([h.centroid.coords[0] for h in small])
    gap = np.hypot(*(c[:, None] - c[None]).transpose(2, 0, 1))
    np.fill_diagonal(gap, np.inf)
    near = np.sort(gap, axis=1)[:, :2].mean(axis=1)
    pitch = float(np.median(near))
    even = float((np.abs(near - pitch) < 0.3 * pitch).mean())
    if even < 0.6 or pitch * scale > 8:
        return None
    side = math.sqrt(float(np.median([h.area for h in small])))
    return dict(pitch=pitch, holes=len(small), regular=even, bar=max(0.5, pitch - side))


def _hoop(parts):
    """Find a round frame, even when a clasp interrupts it. Returns (center, radius)."""
    total = sum(g.area for g in parts)
    best = None
    for g in parts:
        box = g.bounds
        reach = max(box[2] - box[0], box[3] - box[1])
        if g.area > 0.6 * total or g.area > 0.12 * reach**2 or reach < 60:
            continue
        p = np.array(g.exterior.segmentize(4).coords)
        # Algebraic circle fit. The outline holds both rims, so the fit is central.
        m = np.column_stack([p, np.ones(len(p))])
        sol, *_ = np.linalg.lstsq(m, (p**2).sum(axis=1), rcond=None)
        c = sol[:2] / 2
        r = math.sqrt(max(0.0, sol[2] + c @ c))
        if r <= 0:
            continue
        off = np.hypot(*(p - c).T) / r - 1
        turn = np.unique((np.degrees(np.arctan2(*(p - c).T[::-1])) // 5).astype(int))
        if np.abs(off).mean() > 0.05 or len(turn) < 54:
            continue
        held = sum(
            o.area
            for o in parts
            if o is not g
            and math.dist(o.representative_point().coords[0], c) < 0.97 * r
        )
        if held >= 0.8 * (total - g.area) and (best is None or r > best[1]):
            best = (tuple(c), r, g)
    return best


def _hugs(g, center, r):
    """A thin arc that follows the ring closely is its shadow on the cloth."""
    p = np.array(g.exterior.segmentize(4).coords) - center
    d = np.hypot(*p.T)
    if d.min() < 0.78 * r or np.ptp(d) > 0.16 * r:
        return False
    turn = np.unique((np.degrees(np.arctan2(p[:, 1], p[:, 0])) // 3).astype(int))
    return len(turn) >= 4


def _on_rim(g, center, clear):
    """A crumb that lies wholly on the inner edge of the ring is part of its shadow."""
    p = np.array(g.exterior.coords) - center
    return float(np.hypot(*p.T).min()) >= 0.985 * clear


def interpret(raw, cfg=None, *, name="Artwork"):
    """Return an ObjectGraph for image bytes. Deterministic for equal input."""
    cfg = cfg or InterpretConfig()
    notes, metrics = [], {}
    im = _open(raw)
    size = im.size
    im, box = _select(im, cfg, notes)
    im, k = _reduce(im, notes)
    skip = [
        tuple(round(v * k) for v in (x - 0, y - 0, w, h)) for x, y, w, h in cfg.exclude
    ]
    flat = imaging.flat_art(im, exclude=skip, max_colors=cfg.max_inks)
    if flat:
        inks, density, drawn, owner = _flat_masks(flat)
        names = list(range(len(inks)))
        metrics["color_reading"] = "exact flat colors"
        metrics["flat_share"] = flat.flat_share
        if not flat.ground_is_pale:
            notes.append("the background color was read as cloth and is not sewn")
    else:
        field = imaging.ink_field(im, exclude=skip)
        inks = imaging.separate_inks(field, max_inks=cfg.max_inks)
        if not inks:
            raise ValueError("no artwork was found on the background")
        density, drawn, owner, names = _masks(field, inks)
        metrics["color_reading"] = "hue of shaded thread or print"
        notes.append("shades of one hue were read as light on a single thread")
    metrics["threads_found"] = len(inks)
    metrics["threads_kept"] = len(names)
    layers = []
    ys, xs = np.nonzero(drawn)
    rough = cfg.width_mm / max(1, xs.max() - xs.min())
    for slot, i in enumerate(names):
        # An opening below this size closes under 0.4 mm thread in any case.
        mask, filled, crumbs = _clean(
            owner == slot, UP, cfg.smallest_opening / rough**2
        )
        metrics.setdefault("pixel_crumbs", {})[inks[i].name] = dict(
            count=len(crumbs),
            pixels=round(sum(crumbs) / UP**2, 2),
            pinholes_filled=round(filled / UP**2, 2),
        )
        layers.append((inks[i], mask, _polygons(mask)))
    everything = [g for _, _, parts in layers for g in parts]
    if not everything:
        raise ValueError("no artwork was found on the background")
    frames, ids = [], set()
    hoop = _hoop(everything) if cfg.detect_frames else None
    if hoop:
        # The clasp and the shadow outside the ring belong to the hoop as well.
        (cx, cy), r, ring = hoop
        rim = np.hypot(*(np.array(ring.exterior.coords) - (cx, cy)).T)
        # The clear inside of the ring. Its shadow reaches a little further in.
        clear = min(0.955 * r, float(np.quantile(rim[rim > 0.8 * r], 0.1)) - UP)
        disc = Point(cx, cy).buffer(0.955 * r, quad_segs=48)
        frames = [
            g
            for g in everything
            if g is ring
            or g.intersection(disc).area < 0.5 * g.area
            or _hugs(g, (cx, cy), r)
            or _on_rim(g, (cx, cy), clear)
        ]
        ids = {id(g) for g in frames}
        metrics["frame_disc_source_px"] = [
            round(box[0] + cx / (UP * k), 3),
            round(box[1] + cy / (UP * k), 3),
            round(clear / (UP * k), 3),
        ]
        notes.append("an embroidery hoop was found around the design and left out")
    body = [g for g in everything if id(g) not in ids]
    pad = 0.5 * linework.THREAD
    # A stray speck must not decide the size of the design.
    solid = [g for g in body if g.area > 6 * UP**2] or body
    x0, y0, x1, y1 = MultiPolygon(solid).bounds
    frame = _Frame(
        (x0, y0, x1, y1),
        cfg.width_mm - 2 * pad,
        cfg.height_mm and cfg.height_mm - 2 * pad,
    )
    metrics["mm_per_source_pixel"] = frame.scale * UP * k
    if metrics["mm_per_source_pixel"] > 0.3:
        notes.append(
            f"the picture is coarse: one pixel covers {metrics['mm_per_source_pixel']:.2f}"
            " mm. A larger picture would keep finer detail"
        )
    metrics["center_source_px"] = [
        round(box[0] + frame.cx / (UP * k), 6),
        round(box[1] + frame.cy / (UP * k), 6),
    ]
    b = _Builder(cfg, frame, density, layers, ids, metrics, notes)
    b.run()
    objects, relations = b.objects, b.relations
    if not objects:
        raise ValueError("nothing in this artwork is large enough to sew at this size")
    colors = {ink.name: list(ink.rgb) for ink, *_ in layers}
    used = {o.color for o in objects}
    return ObjectGraph(
        name=name,
        width_mm=(x1 - x0) * frame.scale + 2 * pad,
        height_mm=(y1 - y0) * frame.scale + 2 * pad,
        source=dict(
            sha256=hashlib.sha256(raw).hexdigest(),
            size_px=list(size),
            crop_px=list(box),
            exclude_px=[list(v) for v in cfg.exclude],
            settings={
                k: v for k, v in asdict(cfg).items() if k not in ("crop", "exclude")
            },
        ),
        colors={k: v for k, v in colors.items() if k in used},
        objects=tuple(objects),
        relations=tuple(relations),
        notes=tuple(notes),
        metrics=metrics,
    )


class _Builder:
    def __init__(self, cfg, frame, density, layers, framed, metrics, notes):
        self.cfg, self.frame, self.density = cfg, frame, density
        self.layers, self.framed = layers, framed
        self.metrics, self.notes = metrics, notes
        self.objects, self.relations = [], []
        self.tiny = []
        self.count = {}

    def name(self, kind):
        self.count[kind] = self.count.get(kind, 0) + 1
        return f"{kind.replace('_', '-')}-{self.count[kind]:03d}"

    def run(self):
        for ink, mask, parts in self.layers:
            parts = self.drawing(ink, mask, parts)
            for g in sorted(parts, key=lambda g: (-g.area, g.bounds)):
                if len(self.objects) >= self.cfg.max_objects:
                    raise ValueError(f"more than {self.cfg.max_objects} objects")
                if id(g) in self.framed:
                    self.add_frame(ink, g)
                else:
                    self.add(ink, g)
        self.order_colors()
        self.metrics["too_small"] = self.tiny
        if self.tiny:
            self.notes.append(
                f"{len(self.tiny)} marks are smaller than one stitch at this size. "
                "Enlarge the design or accept leaving them out"
            )

    def add_frame(self, ink, g):
        self.objects.append(
            EmbroideryObject(
                self.name("frame"),
                "hoop or outer frame",
                "frame",
                ink.name,
                polygon_record(self.frame.shape(g)),
                (),
                Evidence(
                    g.area * self.frame.scale**2, basis="thin ring around the design"
                ),
                Intent("none", alternatives=("satin", "directional_fill")),
                review="excluded",
                reasons=("looks like the embroidery hoop, not part of the design",),
            )
        )

    def drawing(self, ink, mask, parts):
        """Trace an ink that is all thin lines as one network. Returns the rest.

        Tracing together lets the graph bridge a faint gap between two pieces.
        """
        inside = [g for g in parts if id(g) not in self.framed]
        if not inside:
            return parts
        s = self.frame.scale
        area = sum(g.area for g in inside)
        broad = imaging.opening(mask, 0.62 * self.cfg.line_width / s)
        if broad.sum() > 0.06 * area or len(inside) != len(parts):
            return parts
        graph = stroke_graph.build(
            mask,
            density=self.density,
            smoothing=3.0,
            minimum_pixels=20,
            bridge=4.0 * UP,
            support=0.10,
        )
        strokes = _strokes(graph, self.frame, 0, 0)
        if not strokes:
            return parts
        whole = unary_union([self.frame.shape(g) for g in inside])
        self.metrics.setdefault("line_drawings", {})[ink.name] = dict(
            lines=len(strokes),
            bridged_gaps=len(graph.bridges),
            longest_bridge_mm=round(
                max([b["gap"] for b in graph.bridges], default=0) * s, 3
            ),
            removed_spurs=len(graph.spurs),
            merged_junctions=graph.merged_junctions,
            notes=list(graph.notes),
        )
        self.push_lines(
            ink,
            whole,
            strokes,
            _girth(strokes),
            Evidence(whole.area, basis="visible thin lines"),
            None,
            None,
        )
        return []

    # --- one connected area --------------------------------------------------

    def add(self, ink, g):
        s = self.frame.scale
        if g.area * s * s < self.cfg.smallest_area:
            mark = self.frame.shape(g)
            c = mark.centroid
            need = self.cfg.width_mm * math.sqrt(
                self.cfg.smallest_area / (g.area * s * s)
            )
            self.push_mark(ink, mark, (), g.area * s * s, need)
            self.tiny.append(
                dict(
                    color=ink.name,
                    at_mm=[round(c.x, 2), round(c.y, 2)],
                    area_mm2=round(g.area * s * s, 4),
                    minimum_design_width_mm=round(need, 1),
                )
            )
            return
        grid = _lattice(g, s, self.density)
        if grid:
            self.add_lattice(ink, g, grid)
            return
        self.add_plain(ink, g)

    def trace(self, g, *, line):
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        graph = _graph(
            mask,
            self.density if line else None,
            x0,
            y0,
            smoothing=3.0 if line else 4.0,
        )
        return _strokes(graph, self.frame, x0, y0), graph

    def add_plain(self, ink, g, parent=None, label=None):
        cfg = self.cfg
        poly = self.frame.shape(g)
        strokes, graph = self.trace(g, line=False)
        visible = Evidence(poly.area, basis="visible color area")
        if not strokes:
            # A compact blob thins to a point. Rows or a short bar can still fill it.
            self.push_blob(ink, poly, visible, parent, label)
            return
        girth = _girth(strokes)
        if girth["p90"] <= cfg.line_width:
            fine, _ = self.trace(g, line=True)
            self.push_lines(ink, poly, fine or strokes, girth, visible, parent, label)
            return
        slender = girth["length"] / max(girth["p50"], 1e-6)
        lone_ring = len(poly.interiors) == 1 and all(s.a == s.b for s in strokes)
        full = poly.area / poly.minimum_rotated_rectangle.area
        if girth["p98"] <= cfg.satin_width and (
            slender >= 1.8 or lone_ring or len(strokes) > 1
        ):
            kind = "ring" if lone_ring else "column"
            alternatives = ("directional_fill",)
            self.push(
                ink,
                kind,
                label or ("ring" if lone_ring else "satin shape"),
                poly,
                strokes,
                visible,
                Intent(
                    "satin",
                    alternatives=alternatives,
                    reason=f"width {girth['p10']:.1f} to {girth['p98']:.1f} mm suits satin",
                ),
                parent,
            )
            return
        # Plain blocks fill better in rows. Mixed shapes split into both.
        if girth["p10"] < 0.4 * girth["p98"] and full < 0.55:
            if self.split(ink, g, girth, visible, parent):
                return
        self.push_fill(ink, poly, strokes, visible, parent, label)

    def push_blob(self, ink, poly, evidence, parent, label):
        """A small mark becomes one short satin bar along its longer axis."""
        ring = list(poly.minimum_rotated_rectangle.exterior.coords)
        sides = [
            (ring[0], ring[1], ring[2], ring[3]),
            (ring[1], ring[2], ring[3], ring[0]),
        ]
        a, b, c, d = max(sides, key=lambda s: math.dist(s[0], s[1]))
        long, short = math.dist(a, b), math.dist(b, c)
        if short > self.cfg.satin_width:
            self.push_fill(ink, poly, (), evidence, parent, label)
            return
        p = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2)
        q = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
        inset = min(0.3, 0.2 * long)
        points = tuple(
            tuple(round(u + f * (v - u), 4) for u, v in zip(p, q))
            for f in np.linspace(inset / long, 1 - inset / long, 5).tolist()
        )
        bar = (Stroke(0, 1, points, (round(short, 4),) * 5),)
        if short <= self.cfg.line_width:
            girth = dict(p50=short)
            self.push_lines(
                ink, poly, bar, girth, evidence, parent, label or "small mark"
            )
            return
        self.push(
            ink,
            "column",
            label or "small mark",
            poly,
            bar,
            evidence,
            Intent(
                "satin", alternatives=("directional_fill",), reason="compact small mark"
            ),
            parent,
        )

    def push_fill(self, ink, poly, strokes, evidence, parent, label=None):
        from .direction_fill import FillConfig, best_angle

        angle = best_angle(poly, FillConfig())
        self.push(
            ink,
            "fill",
            label or "filled shape",
            poly,
            strokes,
            evidence,
            Intent(
                "directional_fill",
                angle_deg=round(angle, 2),
                alternatives=("satin",) if strokes else (),
                reason="wider than safe satin",
            ),
            parent,
        )

    def split(self, ink, g, girth, evidence, parent):
        """Separate broad areas from slender arms of the same color."""
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        r = 0.5 * self.cfg.satin_width / self.frame.scale
        wide = imaging.opening(mask, r)
        if not wide.any() or wide.sum() > 0.92 * mask.sum():
            return False
        slim = mask & ~imaging.dilate(wide, 1.5)
        # Crumbs return to the broad part below, so no area is lost here.
        slim, _ = imaging.drop_small(slim, int(6 / self.frame.scale**2))
        if not slim.any():
            return False
        reach = self.cfg.tuck / self.frame.scale
        broad = mask & ~slim
        made = []
        for part in _polygons(broad):
            part = affinity.translate(part, x0, y0)
            if part.area * self.frame.scale**2 < self.cfg.smallest_area:
                continue
            n = len(self.objects)
            self.push_fill(
                ink,
                self.frame.shape(part),
                (),
                Evidence(part.area * self.frame.scale**2, basis="broad part"),
                parent,
            )
            made += self.objects[n:]
        arms = imaging.dilate(slim, reach) & mask
        for part in _polygons(arms):
            part = affinity.translate(part, x0, y0)
            n = len(self.objects)
            self.add_plain(ink, part, parent, "arm")
            self.stack(
                self.objects[n:],
                made,
                "the arm overlaps the broad part of the same color",
            )
        return True

    def add_lattice(self, ink, g, grid):
        """Separate solid borders from an open grid and keep every open cell."""
        s = self.frame.scale
        mask, x0, y0 = _crop_mask(g, self.density.shape)
        # A crossing of two bars is wider than one bar. The border is wider still.
        r = min(0.6 * grid["pitch"], 1.2 * grid["bar"])
        wide = imaging.opening(mask, r)
        thin = mask & ~imaging.dilate(wide, 1.0)
        # Corner crumbs of the opening are not grid bars. They stay with the border.
        thin, _ = imaging.drop_small(thin, 1.2 * grid["bar"] * grid["pitch"])
        solid = mask & ~thin
        solid, _ = imaging.drop_small(solid, int(0.9 * grid["pitch"] ** 2))
        thin = mask & ~solid
        borders = []
        for part in _polygons(solid):
            n = len(self.objects)
            self.add_plain(ink, affinity.translate(part, x0, y0), None, "border")
            borders += self.objects[n:]
        reach = max(self.cfg.tuck, 0.5) / s
        bars = mask & imaging.dilate(thin, reach)
        for part in _polygons(bars):
            part = affinity.translate(part, x0, y0)
            poly = self.frame.shape(part)
            strokes, _ = self.trace(part, line=False)
            if not strokes or poly.area < self.cfg.smallest_area:
                continue
            girth = _girth(strokes)
            n = len(self.objects)
            self.push(
                ink,
                "lattice",
                "open grid",
                poly,
                strokes,
                Evidence(
                    poly.area,
                    basis=f"{grid['holes']} even openings, pitch {grid['pitch'] * s:.1f} mm",
                ),
                Intent(
                    "double_running",
                    spread_mm=round(max(0.0, min(0.2, girth["p50"] / 2 - 0.2)), 3),
                    alternatives=("running", "bean"),
                    reason="open grid follows each visible bar",
                ),
                None,
            )
            self.stack(
                borders, self.objects[n:], "the border covers the ends of the grid"
            )

    def push_lines(self, ink, poly, strokes, girth, evidence, parent, label):
        pixel = self.metrics["mm_per_source_pixel"]
        strokes, ruled = straighten(_reach_ends(strokes, poly), pixel)
        if ruled["applied"]:
            self.metrics.setdefault("ruled", []).append(dict(ruled, color=ink.name))
        groups = _connected(strokes)
        spread = (
            max(0.0, min(0.2, girth["p50"] / 2 - 0.2)) if girth["p50"] > 0.6 else 0.0
        )
        for members in groups:
            chosen = tuple(strokes[i] for i in members)
            length = sum(
                math.fsum(map(math.dist, s.points, s.points[1:])) for s in chosen
            )
            if length < 0.6:
                c = chosen[0].points[0]
                need = self.cfg.width_mm * 0.6 / max(length, 1e-3)
                self.push_mark(ink, None, chosen, sum(map(_ink_area, chosen)), need)
                self.tiny.append(
                    dict(
                        color=ink.name,
                        at_mm=[round(c[0], 2), round(c[1], 2)],
                        length_mm=round(length, 3),
                        minimum_design_width_mm=round(need, 1),
                    )
                )
                continue
            alternatives = ["running", "bean"]
            if girth["p50"] >= self.cfg.satin_floor and len(groups) == 1:
                alternatives.insert(0, "satin")
            self.push(
                ink,
                "line_drawing",
                label or "line drawing",
                poly if len(groups) == 1 and poly.geom_type == "Polygon" else None,
                chosen,
                Evidence(
                    round(sum(_ink_area(s) for s in chosen), 3), basis=evidence.basis
                ),
                Intent(
                    "double_running",
                    spread_mm=round(spread, 3),
                    alternatives=tuple(alternatives),
                    reason=f"line width {girth['p50']:.2f} mm is too fine for a fill",
                ),
                parent,
                need=_line_width_needed(chosen, poly, self.cfg.width_mm),
            )

    def push_mark(self, ink, poly, strokes, area, need):
        """A visible mark below one stitch stays listed until the user decides."""
        self.objects.append(
            EmbroideryObject(
                self.name("mark"),
                "mark below stitch size",
                "mark",
                ink.name,
                None if poly is None else polygon_record(poly),
                tuple(strokes),
                Evidence(round(float(area), 4), basis="visible small mark"),
                Intent("none", reason="shorter than one stitch at this size"),
                review="needs_confirmation",
                reasons=("too small to sew at this size",),
                minimum_design_width_mm=round(float(need), 1),
            )
        )

    def push(
        self, ink, kind, label, poly, strokes, evidence, intent, parent, need=None
    ):
        self.objects.append(
            EmbroideryObject(
                self.name(kind),
                label,
                kind,
                ink.name,
                None if poly is None else polygon_record(poly),
                tuple(strokes),
                evidence,
                intent,
                parent,
                minimum_design_width_mm=need,
            )
        )

    def stack(self, upper, lower, note):
        for a in upper:
            for b in lower:
                if a.polygon is None or b.polygon is None:
                    continue
                if a.polygon.intersects(b.polygon):
                    self.relations.append(
                        Relation("above", a.id, b.id, "visible", note)
                    )

    # --- different colors ----------------------------------------------------

    def order_colors(self):
        """Front and back from continuity: the interrupted color lies behind."""
        from .layer_order import settle

        self.objects, self.relations = settle(
            self.objects, self.relations, self.cfg, self.metrics, self.notes
        )


def _reach_ends(strokes, poly):
    """Extend free line ends to the artwork edge, less half a thread.

    Thinning stops about half a line width before the end of a line.
    """
    degree = {}
    for s in strokes:
        for node in (s.a, s.b):
            degree[node] = degree.get(node, 0) + 1
    out = []
    for s in strokes:
        points, widths = list(s.points), list(s.widths)
        for front in (True, False):
            if degree[s.a if front else s.b] != 1 or len(points) < 2:
                continue
            line = points if front else points[::-1]
            tip = np.array(line[0])
            back = next((q for q in line[1:] if math.dist(q, line[0]) >= 0.6), line[-1])
            v = tip - np.array(back)
            size = float(np.hypot(*v))
            if size < 0.1:
                continue
            wide = widths[0] if front else widths[-1]
            end = tip + v / size * (0.8 * wide + 0.3)
            ray = poly.intersection(LineString((tip, end)))
            room = max(
                (
                    g.length
                    for g in getattr(ray, "geoms", [ray])
                    if g.geom_type == "LineString" and g.distance(Point(tip)) < 1e-6
                ),
                default=0.0,
            )
            room -= 0.5 * linework.THREAD
            if room < 0.05:
                continue
            spot = tuple(round(float(x), 4) for x in tip + v / size * room)
            if front:
                points.insert(0, spot)
                widths.insert(0, wide)
            else:
                points.append(spot)
                widths.append(wide)
        out.append(Stroke(s.a, s.b, tuple(points), tuple(widths)))
    return tuple(out)


def _ink_area(s):
    return math.fsum(
        math.dist(p, q) * (u + v) / 2
        for p, q, u, v in zip(s.points, s.points[1:], s.widths, s.widths[1:])
    )


def _connected(strokes):
    parent = {}

    def find(v):
        while parent.setdefault(v, v) != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    for s in strokes:
        parent[find(s.a)] = find(s.b)
    groups = {}
    for i, s in enumerate(strokes):
        groups.setdefault(find(s.a), []).append(i)
    return sorted(groups.values(), key=lambda g: (-len(g), g))


def _line_width_needed(strokes, poly, width):
    """Design width at which the narrowest quarter of open spaces stays open."""
    holes = [Polygon(r) for p in getattr(poly, "geoms", [poly]) for r in p.interiors]
    details = []
    for h in holes:
        clear = linework._inscribed(h)
        if clear > 0:
            # Thread is 0.4 mm. An opening needs visible cloth beside it.
            drawn = float(np.median([w for s in strokes for w in s.widths]))
            details.append((clear + max(0.0, drawn - linework.THREAD), 0.6))
    return linework.minimum_width(width, details, share=0.95)
