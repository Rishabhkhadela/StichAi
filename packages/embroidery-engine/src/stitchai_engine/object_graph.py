"""Typed, versioned and editable description of what a design contains.

The graph sits between artwork and stitches. It records what was seen, what was only
inferred, how objects depend on each other, and which technique is proposed. It never
stores stitches. A native STAI document can always be rebuilt from it.
"""

import hashlib
import json
import math
import re
from dataclasses import dataclass, field, fields, is_dataclass, replace

import numpy as np
from shapely import affinity, intersects
from shapely.geometry import LineString, Polygon, mapping, shape

from . import curved_fill, disputed, hand_edits, linework

FORMAT = "STAI-OBJECTS"
VERSION = "1.0.0"
KINDS = (
    "line_drawing",
    "column",
    "fill",
    "ring",
    "rosette",
    "lattice",
    "frame",
    "mark",
)
TECHNIQUES = (
    "double_running",
    "running",
    "bean",
    "satin",
    "radial_satin",
    "directional_fill",
    "none",
)
RELATIONS = ("above", "adjacent", "inside")
EVIDENCE = ("visible", "inferred", "user")
REVIEW = ("automatic", "needs_confirmation", "confirmed", "excluded")
# A dotted ground alone has thousands of marks that are listed and not sewn. How many
# objects may be sewn is a smaller limit of its own, `InterpretConfig.max_objects`.
MAX_OBJECTS = 5000
# Changes that one revision may hold.
MOST_EDITS = 500
IDENT = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")


class GraphError(ValueError):
    pass


def _number(v, low=-math.inf, high=math.inf):
    if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
        raise GraphError("invalid number in object graph")
    return float(v)


def _text(v, limit=400):
    if not isinstance(v, str) or len(v) > limit:
        raise GraphError("invalid text in object graph")
    return v


def _exact(cls, raw):
    if not isinstance(raw, dict) or set(raw) != {f.name for f in fields(cls)}:
        raise GraphError(f"invalid {cls.__name__} fields")
    return raw


@dataclass(frozen=True)
class Stroke:
    """Centerline with drawn widths, in millimeters."""

    a: int
    b: int
    points: tuple[tuple[float, float], ...]
    widths: tuple[float, ...]

    def __post_init__(self):
        if type(self.a) is not int or type(self.b) is not int:
            raise GraphError("stroke nodes must be integers")
        if len(self.points) < 2 or len(self.points) != len(self.widths):
            raise GraphError("stroke needs matching points and widths")
        for p in self.points:
            if len(p) != 2:
                raise GraphError("stroke point must be two numbers")
            _number(p[0], -1e4, 1e4), _number(p[1], -1e4, 1e4)
        for w in self.widths:
            _number(w, 0, 1e3)


@dataclass(frozen=True)
class Evidence:
    """What supports this object. Inferred area is never counted as visible."""

    visible_area_mm2: float
    inferred_area_mm2: float = 0.0
    contrast: float = 1.0
    basis: str = ""

    def __post_init__(self):
        _number(self.visible_area_mm2, 0)
        _number(self.inferred_area_mm2, 0)
        _number(self.contrast, 0, 1)
        _text(self.basis)


@dataclass(frozen=True)
class Intent:
    """Proposed technique. Alternatives stay available to the user."""

    technique: str
    angle_deg: float | None = None
    spacing_mm: float = 0.4
    foundation: bool = False
    spread_mm: float = 0.0
    alternatives: tuple[str, ...] = ()
    reason: str = ""
    # Sew the run below the edge closer to it. A small shape then misses less thread
    # there. The files of older designs do not have this field, and it is left out.
    close_edge: bool = False
    # Points of a line that the rows of a fill follow. Empty means straight rows. It is
    # left out of the files in the same way.
    guide: tuple[tuple[float, float], ...] = ()

    def __post_init__(self):
        if self.technique not in TECHNIQUES or set(self.alternatives) - set(TECHNIQUES):
            raise GraphError("unknown technique")
        if type(self.close_edge) is not bool:
            raise GraphError("close_edge must be true or false")
        if self.guide:
            if self.technique != "directional_fill":
                raise GraphError("only a fill can follow a line")
            try:
                curved_fill.Guide(self.guide)
            except ValueError as error:
                raise GraphError(str(error)) from error
        if self.angle_deg is not None:
            _number(self.angle_deg, -360, 360)
        _number(self.spacing_mm, 0.3, 0.8)
        _number(self.spread_mm, 0, 0.2)
        if type(self.foundation) is not bool:
            raise GraphError("foundation must be true or false")
        _text(self.reason)


@dataclass(frozen=True)
class EmbroideryObject:
    id: str
    label: str
    kind: str
    color: str
    geometry: dict | None
    strokes: tuple[Stroke, ...]
    evidence: Evidence
    intent: Intent
    parent: str | None = None
    review: str = "automatic"
    reasons: tuple[str, ...] = ()
    minimum_design_width_mm: float | None = None

    def __post_init__(self):
        if not isinstance(self.id, str) or not IDENT.fullmatch(self.id):
            raise GraphError("invalid object id")
        if not isinstance(self.color, str) or not IDENT.fullmatch(self.color):
            raise GraphError("invalid color id")
        _text(self.label, 80)
        if self.kind not in KINDS or self.review not in REVIEW:
            raise GraphError("unknown object kind or review state")
        for r in self.reasons:
            _text(r)
        if self.geometry is None and not self.strokes:
            raise GraphError("object needs geometry or strokes")
        if self.geometry is not None:
            g = shape(self.geometry)
            if g.geom_type != "Polygon" or g.is_empty or not g.is_valid:
                raise GraphError("object geometry must be one valid polygon")
            # An object never changes, so its shape is built once.
            object.__setattr__(self, "_polygon", g)
        if self.minimum_design_width_mm is not None:
            _number(self.minimum_design_width_mm, 0)

    @property
    def polygon(self):
        return None if self.geometry is None else self._polygon


@dataclass(frozen=True)
class Relation:
    """`a` relates to `b`. `above` means a is sewn after b and may cover it."""

    kind: str
    a: str
    b: str
    evidence: str = "visible"
    note: str = ""

    def __post_init__(self):
        if self.kind not in RELATIONS or self.evidence not in EVIDENCE:
            raise GraphError("unknown relation")
        if self.a == self.b:
            raise GraphError("an object cannot relate to itself")
        _text(self.note)


def _fields(value):
    """The fields of one record, without those that older files do not have."""
    if not is_dataclass(value):
        raise TypeError(f"{type(value).__name__} cannot be written")
    found = {f.name: getattr(value, f.name) for f in fields(value)}
    if isinstance(value, Intent):
        for name in ("close_edge", "guide"):
            if not found[name]:
                del found[name]
    return found


def _sorted(value):
    # Names become text before they are sorted, as they are in a file.
    plain = json.loads(json.dumps(value, default=_fields, allow_nan=False))
    return json.dumps(plain, sort_keys=True, separators=(",", ":"))


def _written(record):
    """Sorted text of an object or a relation. Neither of them ever changes."""
    text = record.__dict__.get("_text")
    if text is None:
        text = _sorted(record)
        object.__setattr__(record, "_text", text)
    return text


@dataclass(frozen=True)
class ObjectGraph:
    name: str
    width_mm: float
    height_mm: float
    source: dict
    colors: dict
    objects: tuple[EmbroideryObject, ...]
    relations: tuple[Relation, ...] = ()
    notes: tuple[str, ...] = ()
    metrics: dict = field(default_factory=dict)
    revision: int = 1
    parent_sha256: str | None = None
    edits: tuple[dict, ...] = ()

    def __post_init__(self):
        _text(self.name, 200)
        _number(self.width_mm, 0.1, 2000), _number(self.height_mm, 0.1, 2000)
        if not 0 < len(self.objects) <= MAX_OBJECTS:
            raise GraphError("object count outside limits")
        ids = [o.id for o in self.objects]
        if len(set(ids)) != len(ids):
            raise GraphError("duplicate object id")
        for rgb in self.colors.values():
            if len(rgb) != 3 or any(
                type(v) is not int or not 0 <= v <= 255 for v in rgb
            ):
                raise GraphError("invalid thread color")
        known = set(ids)
        for o in self.objects:
            if o.color not in self.colors:
                raise GraphError("object uses an unknown color")
            if o.parent is not None and (o.parent not in known or o.parent == o.id):
                raise GraphError("unknown parent object")
        for r in self.relations:
            if r.a not in known or r.b not in known:
                raise GraphError("relation refers to an unknown object")
        if type(self.revision) is not int or self.revision < 1:
            raise GraphError("invalid revision")
        if (self.revision == 1) != (self.parent_sha256 is None):
            raise GraphError("revision history is incomplete")
        self.order()

    # --- lookup and ordering -------------------------------------------------

    def get(self, key):
        for o in self.objects:
            if o.id == key:
                return o
        raise GraphError(f"unknown object {key}")

    @property
    def active(self):
        return tuple(o for o in self.objects if o.review != "excluded")

    def pending(self):
        """Everything a person still has to decide."""
        out = [
            dict(object=o.id, reasons=list(o.reasons))
            for o in self.active
            if o.review == "needs_confirmation"
        ]
        alive = {o.id for o in self.active}
        out += [
            dict(relation=[r.kind, r.a, r.b], reasons=[r.note])
            for r in self.relations
            if r.evidence == "inferred" and {r.a, r.b} <= alive
        ]
        return out

    def order(self):
        """Bottom-to-top object order. A cycle is an error, never broken silently."""
        below = {o.id: set() for o in self.objects}
        for r in self.relations:
            if r.kind == "above":
                below[r.a].add(r.b)
        rank = {o.id: i for i, o in enumerate(self.objects)}
        out, left = [], dict(below)
        while left:
            ready = sorted((k for k, v in left.items() if not v), key=rank.get)
            if not ready:
                raise GraphError(
                    "contradictory layer order: " + ", ".join(sorted(left))
                )
            out.extend(ready)
            for k in ready:
                del left[k]
            for v in left.values():
                v.difference_update(ready)
        return out

    def depths(self):
        level = {}
        above = {}
        for r in self.relations:
            if r.kind == "above":
                above.setdefault(r.a, []).append(r.b)
        for k in self.order():
            level[k] = 1 + max((level[b] for b in above.get(k, ())), default=-1)
        return level

    # --- serialization -------------------------------------------------------

    def to_dict(self):
        body = json.loads(json.dumps(self, default=_fields, allow_nan=False))
        return dict(format=FORMAT, version=VERSION, **body)

    @property
    def sha256(self):
        """Hash of `to_dict` in sorted form. Every object is written only once."""
        parts = dict(format=_sorted(FORMAT), version=_sorted(VERSION))
        for name, value in _fields(self).items():
            if name in ("objects", "relations"):
                parts[name] = "[" + ",".join(map(_written, value)) + "]"
            else:
                parts[name] = _sorted(value)
        found = hashlib.sha256()
        for at, name in enumerate(sorted(parts)):
            found.update(f'{"," if at else "{"}"{name}":{parts[name]}'.encode())
        found.update(b"}")
        return found.hexdigest()

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict) or raw.get("format") != FORMAT:
            raise GraphError("not an object graph")
        if raw.get("version") != VERSION:
            raise GraphError("unsupported object graph version")
        body = _exact(
            cls, {k: v for k, v in raw.items() if k not in ("format", "version")}
        )
        try:
            objects = []
            for o in body["objects"]:
                o = dict(_exact(EmbroideryObject, o))
                o["strokes"] = tuple(
                    Stroke(
                        s["a"],
                        s["b"],
                        tuple(tuple(p) for p in s["points"]),
                        tuple(s["widths"]),
                    )
                    for s in (_exact(Stroke, s) for s in o["strokes"])
                )
                o["evidence"] = Evidence(**_exact(Evidence, o["evidence"]))
                intent = o["intent"]
                if isinstance(intent, dict):
                    # Fields that older files do not have.
                    intent = {"close_edge": False, "guide": ()} | intent
                intent = dict(_exact(Intent, intent))
                intent["alternatives"] = tuple(intent["alternatives"])
                intent["guide"] = tuple(tuple(p) for p in intent["guide"])
                o["intent"] = Intent(**intent)
                o["reasons"] = tuple(o["reasons"])
                objects.append(EmbroideryObject(**o))
            return cls(
                **dict(
                    body,
                    objects=tuple(objects),
                    relations=tuple(
                        Relation(**_exact(Relation, r)) for r in body["relations"]
                    ),
                    notes=tuple(body["notes"]),
                    edits=tuple(body["edits"]),
                )
            )
        except (TypeError, KeyError, AttributeError) as error:
            raise GraphError("malformed object graph") from error


# --- user edits ---------------------------------------------------------------


def apply_edits(graph, edits, *, trial=False):
    """Return a new revision. The input graph and its history stay untouched.

    A trial only shows whether the edits fit. It has no place in the history, so the
    slow hash of the graph before it is left out.
    """
    if not isinstance(edits, (list, tuple)) or not 0 < len(edits) <= MOST_EDITS:
        raise GraphError(f"one to {MOST_EDITS} edits required")
    objects = {o.id: o for o in graph.objects}
    relations = list(graph.relations)
    colors = {k: list(v) for k, v in graph.colors.items()}
    metrics = graph.metrics
    room = graph.width_mm, graph.height_mm

    def need(edit, *keys):
        if set(edit) != {"op", *keys}:
            raise GraphError(f"edit {edit.get('op')} needs exactly {', '.join(keys)}")

    def target(edit):
        if edit["object"] not in objects:
            raise GraphError(f"unknown object {edit['object']}")
        return objects[edit["object"]]

    for edit in edits:
        if not isinstance(edit, dict) or not isinstance(edit.get("op"), str):
            raise GraphError("invalid edit")
        op = edit["op"]
        if op == "confirm":
            need(edit, "object")
            o = target(edit)
            objects[o.id] = replace(o, review="confirmed")
        elif op == "exclude":
            need(edit, "object")
            o = target(edit)
            objects[o.id] = replace(o, review="excluded")
        elif op == "include":
            need(edit, "object")
            o = target(edit)
            if o.intent.technique == "none":
                raise GraphError("choose a technique before including this object")
            objects[o.id] = replace(o, review="confirmed")
        elif op == "set_technique":
            need(edit, "object", "technique")
            o = target(edit)
            if edit["technique"] not in (o.intent.technique, *o.intent.alternatives):
                raise GraphError("technique is not available for this object")
            others = {o.intent.technique, *o.intent.alternatives} - {edit["technique"]}
            objects[o.id] = replace(
                o,
                intent=replace(
                    o.intent,
                    technique=edit["technique"],
                    alternatives=tuple(sorted(others - {"none"})),
                    reason="chosen by user",
                    guide=(),
                ),
            )
        elif op == "set_angle":
            need(edit, "object", "angle_deg")
            o = target(edit)
            objects[o.id] = replace(
                o,
                intent=replace(
                    o.intent, angle_deg=_number(edit["angle_deg"], -360, 360)
                ),
            )
        elif op == "set_guide":
            # The rows of a fill follow this line. An empty one gives straight rows.
            need(edit, "object", "points")
            o = target(edit)
            if not isinstance(edit["points"], (list, tuple)):
                raise GraphError("a guide is a list of points")
            try:
                points = tuple((float(x), float(y)) for x, y in edit["points"])
            except (TypeError, ValueError) as error:
                raise GraphError("a guide point is two numbers") from error
            objects[o.id] = replace(o, intent=replace(o.intent, guide=points))
        elif op == "set_spacing":
            # Distance between rows or satin stitches. The same range as the planner.
            need(edit, "object", "spacing_mm")
            o = target(edit)
            objects[o.id] = replace(
                o,
                intent=replace(
                    o.intent, spacing_mm=_number(edit["spacing_mm"], 0.3, 0.8)
                ),
            )
        elif op == "set_color":
            need(edit, "object", "color")
            o = target(edit)
            if edit["color"] not in colors:
                raise GraphError("unknown color")
            objects[o.id] = replace(o, color=edit["color"])
        elif op == "set_thread":
            need(edit, "color", "rgb")
            if edit["color"] not in colors:
                raise GraphError("unknown color")
            colors[edit["color"]] = list(edit["rgb"])
        elif op == "separate_thread":
            # Objects of one thread that show another color get a thread of their own.
            need(edit, "color", "objects", "rgb", "kept_rgb")
            old = edit["color"]
            if old not in colors:
                raise GraphError("unknown color")
            mine = {k for k, o in objects.items() if o.color == old}
            chosen = edit["objects"]
            if not chosen or set(chosen) - mine or not mine - set(chosen):
                raise GraphError("a new thread needs some objects of this one, not all")
            new = next(
                name for n in range(2, 100) if (name := f"{old}-tone-{n}") not in colors
            )
            colors[new], colors[old] = list(edit["rgb"]), list(edit["kept_rgb"])
            for k in chosen:
                objects[k] = replace(objects[k], color=new)
            order = list(metrics.get("color_order") or ())
            if old in order:
                # It is sewn next to the thread that it was a part of.
                order.insert(order.index(old) + 1, new)
                metrics = dict(metrics, color_order=order)
        elif op == "split_thread":
            # The same spool in a block of its own. No color and no object changes.
            # `order` is the whole thread order with the new visit in it.
            need(edit, "color", "objects", "order")
            old = edit["color"]
            if old not in colors:
                raise GraphError("unknown color")
            mine = {k for k, o in objects.items() if o.color == old}
            chosen = edit["objects"]
            if not chosen or set(chosen) - mine or not mine - set(chosen):
                raise GraphError("a visit needs some objects of this thread, not all")
            stem = re.sub(r"-visit-\d+$", "", old)
            new = next(
                name
                for n in range(2, 100)
                if (name := f"{stem}-visit-{n}") not in colors
            )
            colors[new] = list(colors[old])
            for k in chosen:
                objects[k] = replace(objects[k], color=new)
            metrics = dict(metrics, **_fixed(edit["order"], colors, objects))
        elif op == "keep_order":
            # The threads stay in this order, for example as they sit on the needles.
            need(edit, "order")
            metrics = dict(metrics, **_fixed(edit["order"], colors, objects))
        elif op == "hide_ways":
            # Sew below later thread instead of cutting, where nothing of it shows.
            need(edit)
            metrics = dict(metrics, hidden_ways=True)
        elif op == "set_above":
            need(edit, "a", "b")
            for k in (edit["a"], edit["b"]):
                if k not in objects:
                    raise GraphError(f"unknown object {k}")
            pair = {edit["a"], edit["b"]}
            relations = [
                r for r in relations if r.kind != "above" or {r.a, r.b} != pair
            ]
            relations.append(Relation("above", edit["a"], edit["b"], "user"))
        elif op == "grow_mark":
            # The user accepts a mark that is visibly larger than in the artwork.
            need(edit, "object")
            o = target(edit)
            if o.kind != "mark":
                raise GraphError("only a mark below stitch size can grow")
            objects[o.id], over = _grown(o, objects.values())
            relations += [r for r in over if _new(r, relations)]
        elif op == "add_dot":
            # A small spot of the artwork that the reading missed, drawn by a person.
            need(edit, "outline", "color")
            if edit["color"] not in colors:
                raise GraphError("unknown color")
            n = 1 + sum(k.startswith("added-") for k in objects)
            o = _added(f"added-{n:03d}", edit["color"], _drawn(edit["outline"]))
            relations += _over(o, o.strokes[0].points, objects.values())
            objects[o.id] = o
        elif op == "add_line":
            # A piece of a line that the reading missed, for example over dark ground.
            need(edit, "points", "width_mm", "color")
            if edit["color"] not in colors:
                raise GraphError("unknown color")
            n = 1 + sum(k.startswith("added-") for k in objects)
            o = _line(f"added-{n:03d}", edit["color"], edit["points"], edit["width_mm"])
            relations += _over(o, o.strokes[0].points, objects.values())
            objects[o.id] = o
        elif op == "add_thread":
            # A spool of its own for a color that the reading lost.
            need(edit, "color", "rgb")
            new = edit["color"]
            if new in colors or not isinstance(new, str) or not IDENT.fullmatch(new):
                raise GraphError("this thread name is taken or not usable")
            colors[new] = list(edit["rgb"])
            if metrics.get("color_order"):
                # It is sewn last, on top of everything.
                order = [*metrics["color_order"], new]
                metrics = dict(metrics, color_order=order)
        elif op == "extend_line":
            need(edit, "object", "points")
            o, path = hand_edits.extended(target(edit), edit["points"], room)
            relations += _above_new(o, path, objects, relations)
            objects[o.id] = o
        elif op == "join_lines":
            # Two lines of one thread become one, or two ends of the same line meet.
            need(edit, "object", "other", "points")
            other = target(dict(object=edit["other"]))
            o, path = hand_edits.joined(target(edit), other, edit["points"], room)
            if other.id != o.id:
                del objects[other.id]
                relations = _renamed(relations, other.id, o.id)
                for k, v in objects.items():
                    if v.parent == other.id:
                        objects[k] = replace(v, parent=None if k == o.id else o.id)
                if o.parent == other.id:
                    o = replace(o, parent=None)
            relations += _above_new(o, path, objects, relations)
            objects[o.id] = o
        elif op == "set_outline":
            need(edit, "object", "outline", "holes")
            shape_ = hand_edits.outline(
                edit["outline"], "an outline", room, edit["holes"]
            )
            objects[edit["object"]] = hand_edits.reshaped(target(edit), shape_)
        elif op == "protect_opening":
            # Cloth that has to stay visible. Everything sewn over it is cut back.
            need(edit, "outline")
            hole = hand_edits.outline(edit["outline"], "an opening", room)
            changed, parts = hand_edits.opened(objects.values(), hole)
            for k, v in changed.items():
                objects[k] = v or replace(objects[k], review="excluded")
            for new, old in parts.items():
                relations += [
                    replace(
                        r, a=new if r.a == old else r.a, b=new if r.b == old else r.b
                    )
                    for r in relations
                    if old in (r.a, r.b)
                ]
            metrics = dict(
                metrics,
                protected=[*metrics.get("protected", ()), polygon_record(hole)],
            )
        elif op == "add_area":
            # A patch of color that the reading missed.
            need(edit, "outline", "color")
            if edit["color"] not in colors:
                raise GraphError("unknown color")
            n = 1 + sum(k.startswith("added-") for k in objects)
            patch = hand_edits.outline(edit["outline"], "an area", room)
            key = f"added-{n:03d}"
            o = hand_edits.shaped(
                key, edit["color"], patch, "added area", "added by the user"
            )
            relations += [
                Relation("above", key, v.id, "user", "added area on top")
                for v in objects.values()
                if v.kind != "mark"
                and v.review != "excluded"
                and (under := linework.visible(v)) is not None
                and under.intersects(patch)
            ]
            objects[key] = o
        elif op == "widen_opening":
            # The user accepts that an opening is larger than in the artwork.
            need(edit, "object", "outline")
            o = target(edit)
            objects[o.id] = _opened(o, edit["outline"])
        elif op == "accept_omissions":
            # Marks too small to sew stay listed. Leaving them out is a user decision.
            need(edit)
            marks = [
                o
                for o in objects.values()
                if o.kind == "mark" and o.review != "excluded"
            ]
            if not marks:
                raise GraphError("no unsewable marks are waiting for a decision")
            for o in marks:
                objects[o.id] = replace(o, review="excluded")
        elif op == "confirm_ground":
            # The user agrees that pale parts are artwork and that specks are cloth.
            # The edit itself is the record. No object changes.
            need(edit)
        elif op == "decide_region":
            # The same decision for one place, or for all the small ones together.
            need(edit, "outline", "decision", "objects")
            if edit["decision"] not in disputed.DECISIONS:
                raise GraphError("a place is artwork or cloth")
            try:
                disputed.outline(edit["outline"])
            except ValueError as error:
                raise GraphError(str(error)) from error
            for k in edit["objects"]:
                if k not in objects:
                    raise GraphError(f"unknown object {k}")
                if edit["decision"] == "cloth":
                    objects[k] = replace(objects[k], review="excluded")
        elif op == "confirm_order":
            need(edit)
            relations = [
                replace(r, evidence="user") if r.evidence == "inferred" else r
                for r in relations
            ]
        else:
            raise GraphError(f"unknown edit {op}")
    return replace(
        graph,
        objects=tuple(objects.values()),
        relations=tuple(relations),
        colors=colors,
        metrics=metrics,
        revision=graph.revision + 1,
        parent_sha256="0" * 64 if trial else graph.sha256,
        edits=(*graph.edits, *(dict(e, revision=graph.revision + 1) for e in edits)),
    )


def _fixed(order, colors, objects):
    """The metrics of a thread order that no search may change."""
    if not isinstance(order, (list, tuple)) or len(set(order)) != len(order):
        raise GraphError("a thread is named twice in the order")
    if not {o.color for o in objects.values()} <= set(order) <= set(colors):
        raise GraphError("the order must name every thread once")
    return dict(color_order=list(order), keep_order=True)


LARGEST_OPENING = 12.0


def _new(relation, relations):
    pair = {relation.a, relation.b}
    return not any(r.kind == "above" and {r.a, r.b} == pair for r in relations)


def _above_new(o, path, objects, relations):
    """A drawn piece lies on top of the areas it meets, unless the order is known."""
    if len(path) < 2:
        return []
    others = [v for v in objects.values() if v.kind != "line_drawing"]
    return [
        replace(r, note="drawn piece on top")
        for r in _over(o, path, others)
        if _new(r, relations)
    ]


def _renamed(relations, old, new):
    """The relations after two objects became one."""
    out = {}
    for r in relations:
        a, b = (new if k == old else k for k in (r.a, r.b))
        if a != b:
            out.setdefault((r.kind, a, b), replace(r, a=a, b=b))
    return list(out.values())


def _grown(o, others):
    """A mark as the smallest line that can be sewn, on top of what it touches."""
    shape = linework.visible(o)
    scale = linework.mark_scale(shape)
    larger = affinity.scale(shape, scale, scale, origin="centroid")
    found = linework.holds_a_stitch(larger)
    if not found:
        raise GraphError("this mark cannot hold a stitch")
    points, widths = found
    done = replace(
        o,
        kind="line_drawing",
        label="enlarged small mark",
        geometry=None,
        strokes=(Stroke(0, 1, points, widths),),
        intent=Intent(
            "double_running",
            spread_mm=round(max(0.0, min(0.2, (widths[0] - 0.4) / 2)), 3),
            alternatives=("bean",),
            reason=f"enlarged {scale:.2f} times so that it holds one stitch",
        ),
        review="confirmed",
        reasons=(f"enlarged {scale:.2f} times by the user",),
        minimum_design_width_mm=None,
    )
    return done, _over(o, points, others)


def _over(o, points, others):
    """The mark lies on top of every area that its line meets."""
    # The kind comes first. A drawing has far more marks than areas.
    under = [
        v
        for v in others
        if v.kind != "mark"
        and v.review != "excluded"
        and v.id != o.id
        and v.polygon is not None
    ]
    # One call for all of them. A design asks this for thousands of marks.
    met = intersects(np.array([v.polygon for v in under], object), LineString(points))
    return [
        Relation("above", o.id, v.id, "user", "small mark on top")
        for v, hit in zip(under, met.tolist())
        if hit
    ]


# Largest dot in mm² that can be added by hand. Larger parts belong into the reading.
LARGEST_DOT = 6.0


def _added(key, color, shape):
    """A dot as one short satin bar, or as one stitched line where it is too small."""
    if not shape.area <= LARGEST_DOT:
        raise GraphError(f"a dot covers at most {LARGEST_DOT:g} mm²")
    p, q, long, short = linework.bar(shape)
    width = min(short, 1.15 * linework._inscribed(shape))
    o = EmbroideryObject(
        key,
        "added dot",
        "column",
        color,
        polygon_record(shape),
        (Stroke(0, 1, *linework.short_line(p, q, 0.2 * min(long, 1.5), short)),),
        Evidence(round(shape.area, 4), basis="drawn by a person"),
        Intent("satin", alternatives=("directional_fill",), reason="short satin bar"),
        review="confirmed",
        reasons=("added by the user",),
    )
    if width >= 0.7 and long >= 1.0:
        return o
    return replace(
        _grown(replace(o, kind="mark", strokes=()), ())[0], label="added dot"
    )


def _line(key, color, points, width):
    """A drawn line as one stitched line there and back."""
    if (
        not isinstance(points, (list, tuple))
        or not 2 <= len(points) <= 200
        or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in points)
    ):
        raise GraphError("a line needs 2 to 200 points")
    points = tuple(
        (_number(x, -2000, 2000), _number(y, -2000, 2000)) for x, y in points
    )
    width = _number(width, 0.3, 1.2)
    long = LineString(points).length
    if not long >= 1.0:
        raise GraphError("a line is at least 1 mm long")
    return EmbroideryObject(
        key,
        "added line",
        "line_drawing",
        color,
        None,
        (Stroke(0, 1, points, (width,) * len(points)),),
        Evidence(round(long * width, 4), basis="drawn by a person"),
        Intent(
            "double_running",
            spread_mm=round(max(0.0, min(0.2, (width - 0.4) / 2)), 3),
            alternatives=("bean", "running"),
            reason="a thin line sewn there and back",
        ),
        review="confirmed",
        reasons=("added by the user",),
    )


def _drawn(outline):
    """A checked closed outline in millimeters."""
    if (
        not isinstance(outline, (list, tuple))
        or not 3 <= len(outline) <= 400
        or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in outline)
    ):
        raise GraphError("a closed outline is needed")
    shape = Polygon(
        [(_number(x, -2000, 2000), _number(y, -2000, 2000)) for x, y in outline]
    )
    if not shape.is_valid or not shape.area > 0:
        raise GraphError("this outline is not usable")
    return shape


def _opened(o, outline):
    """Cut a larger opening into one filled object."""
    if o.polygon is None:
        raise GraphError("only a filled object can have a larger opening")
    if (
        not isinstance(outline, (list, tuple))
        or not 3 <= len(outline) <= 400
        or any(not isinstance(p, (list, tuple)) or len(p) != 2 for p in outline)
    ):
        raise GraphError("an opening needs a closed outline")
    hole = Polygon(
        [(_number(x, -2000, 2000), _number(y, -2000, 2000)) for x, y in outline]
    )
    if not hole.is_valid or not 0 < hole.area <= LARGEST_OPENING:
        raise GraphError("the outline of the opening is not usable")
    left = o.polygon.difference(hole)
    parts = [g for g in getattr(left, "geoms", [left]) if g.geom_type == "Polygon"]
    if not parts:
        raise GraphError("the opening would remove the complete object")
    main = max(parts, key=lambda g: g.area)
    if main.area < o.polygon.area - hole.area - 0.35:
        raise GraphError("the opening would divide this object")
    return replace(o, geometry=polygon_record(main), review="confirmed")


# Square millimeters. The comparison with the picture calls a mark lost from 0.12 on.
CRUMB = 0.05


def _rounded(polygon, digits):
    """Rounded shape for outlines on which the library's own rounding gives up.

    Rounding each corner alone can let two sides cross by one grid step. Repairing that
    moves the outline by no more than that step. Splinters that come loose are dropped,
    and a real loss of area is refused.
    """
    from shapely import make_valid, set_precision, transform

    step = 10**-digits
    g = make_valid(transform(polygon, lambda p: p.round(digits)))
    parts = [
        v
        for v in getattr(g, "geoms", [g])
        if v.geom_type in ("Polygon", "MultiPolygon")
    ]
    parts = [v for g in parts for v in getattr(g, "geoms", [g])]
    if not parts:
        raise GraphError("polygon collapses at storage precision")
    main = max(parts, key=lambda v: v.area)
    main = set_precision(main, step, mode="pointwise")
    if (
        not main.is_valid
        or abs(main.area - polygon.area) > step * polygon.length + 1e-6
    ):
        raise GraphError("polygon collapses at storage precision")
    return main


def polygon_record(polygon, digits=4):
    """GeoJSON polygon with bounded precision that stays valid."""
    from shapely import GEOSException, set_precision

    try:
        g = set_precision(polygon, 10**-digits)
    except GEOSException:
        g = _rounded(polygon, digits)
    if g.geom_type == "MultiPolygon":
        # A passage thinner than one grid step has closed. A crumb behind it that is
        # smaller than any mark somebody would miss may go. A real part may not.
        main = max(g.geoms, key=lambda v: v.area)
        if g.area - main.area <= CRUMB:
            g = main
    if g.geom_type != "Polygon" or not g.is_valid or g.is_empty:
        raise GraphError("polygon collapses at storage precision")
    return json.loads(json.dumps(mapping(g)))
