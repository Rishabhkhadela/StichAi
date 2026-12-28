"""One entry point from artwork bytes to an audited native document.

Studio, the command line and the benchmarks all call `convert`, so they share the same
gates. A result is ready only when every object is sewn or deliberately left out, and
an independent comparison with the source pixels agrees.
"""

import gc
from contextlib import contextmanager
from dataclasses import dataclass, field

from .fabric import prepare
from .interpret import InterpretConfig, interpret
from .linework import _inscribed, visible
from .object_digitizer import digitize, hold_for_review, plan_object
from .object_graph import GraphError, ObjectGraph, apply_edits
from .source_audit import audit

# Shares of drawn or sewn area. They match about one pixel along every edge of the
# coarsest accepted picture, and reject a lost object or a merged color.
MISSING = 0.02
EXTRA = 0.02
WRONG_COLOR = 0.02
THREAD_COLOR = 15.0
# Longer side of the largest sewing field in `design_modes.FIELDS`, in millimeters.
LARGEST_FIELD = 410.0


@dataclass
class Conversion:
    graph: ObjectGraph
    document: dict
    audit: dict
    travel: dict | None
    quality: str
    reasons: list = field(default_factory=list)


def differences(result):
    """Plain sentences for every failed comparison with the picture.

    Where the cloth allows a second comparison, both must agree. If only the one with
    the fixed limit fails, then a person decides whether pale parts are artwork and
    specks are cloth. Without that answer the design stays on hold.
    """
    found, second = _failed(result), result.get("semantic")
    if second is None:
        return found
    real = _failed(second)
    if real:
        return real + [text for text in found if text not in real]
    return [] if second["confirmed"] or not found else found


def undecided(result):
    """Whether the answer of a person would settle the comparison."""
    second = result.get("semantic")
    return bool(
        second and not second["confirmed"] and _failed(result) and not _failed(second)
    )


def _failed(result):
    out = []
    if result["missing_share"] > MISSING:
        out.append(f"{result['missing_share']:.1%} of the drawn area has no thread")
    if result["lost_marks"]:
        x, y = result["lost_marks"][0]["at_mm"]
        out.append(
            f"{len(result['lost_marks'])} separate marks were not recognized, "
            f"the largest near {x:g}, {y:g} mm"
        )
    if result["extra_share"] > EXTRA:
        out.append(f"{result['extra_share']:.1%} of the thread lies on bare ground")
    for name, seen in result["threads"].items():
        if seen["error"] > THREAD_COLOR:
            out.append(
                f"thread {name} does not match its color in the picture, "
                f"rgb {seen['source_rgb']}"
            )
    if (result["wrong_color_share"] or 0) > WRONG_COLOR:
        out.append(
            f"{result['wrong_color_share']:.1%} of the drawn area has another color"
        )
    return out


def decisions(graph, result=None):
    """Open questions for the user, with the edit that answers each one."""
    out = []
    if result and undecided(result):
        second = result["semantic"]
        parts = []
        if second["faint_mm2"] >= 1:
            parts.append(
                f"{second['faint_mm2']:.0f} mm² hardly differ from the cloth and are"
                " sewn as pale artwork."
            )
        if second["texture_mm2"] >= 1:
            parts.append(
                f"{second['texture_mm2']:.0f} mm² of small specks look like the weave"
                " of the cloth and are not sewn."
            )
        out.append(
            dict(
                question=" ".join(parts) or "Pale parts were read as artwork.",
                advice="Compare them with the picture. Confirm this reading, or decide"
                " each place on its own.",
                objects=second["faint_objects"] or [o.id for o in graph.active][:1],
                edit=dict(op="confirm_ground"),
            )
        )
    marks = [o for o in graph.active if o.kind == "mark"]
    if marks:
        need = max(o.minimum_design_width_mm or 0 for o in marks)
        pixel = graph.metrics.get("mm_per_source_pixel", 0)
        specks = sum(_inscribed(visible(o)) < pixel for o in marks)
        advice = (
            f"All of them fit from a design width of {need:g} mm."
            if need <= LARGEST_FIELD
            else "No listed machine has a field large enough for all of them."
        )
        if specks:
            advice += (
                f" {specks} of them are narrower than one picture pixel, so their "
                "shape stays unclear at any size."
            )
        out.append(
            dict(
                question=f"{len(marks)} small marks cannot be sewn at this size.",
                advice=advice,
                objects=[o.id for o in marks],
                edit=dict(op="accept_omissions"),
            )
        )
    inferred = [
        r for r in graph.relations if r.kind == "above" and r.evidence == "inferred"
    ]
    if inferred:
        out.append(
            dict(
                question=f"The order of {len(inferred)} overlaps is a guess.",
                advice="Check the front colors, then confirm or swap them.",
                objects=sorted({k for r in inferred for k in (r.a, r.b)}),
                edit=dict(op="confirm_order"),
            )
        )
    for o in graph.active:
        if o.review == "needs_confirmation" and o.kind != "mark":
            out.append(
                dict(
                    question=f"{o.label}: {'; '.join(o.reasons) or 'please check'}.",
                    advice="Confirm it, or leave it out.",
                    objects=[o.id],
                    edit=dict(op="confirm", object=o.id),
                )
            )
    return out


def replay(graph, revisions):
    """Apply saved revisions. Each one names the exact graph it was made for."""
    for item in revisions:
        if not isinstance(item, dict) or set(item) != {"parent_sha256", "edits"}:
            raise GraphError("invalid saved revision")
        if item["parent_sha256"] != graph.sha256:
            raise GraphError("the saved edit belongs to another interpretation")
        graph = revise(graph, item["edits"])
    return graph


def revise(graph, edits):
    """Fabric preparation widens every object, so it is always a revision of its own."""
    if any(isinstance(e, dict) and e.get("op") == "fabric" for e in edits):
        if len(edits) != 1 or set(edits[0]) != {"op", "name"}:
            raise GraphError("fabric preparation must be the only edit")
        return prepare(graph, edits[0]["name"])
    return apply_edits(graph, edits)


def convert(
    raw,
    cfg=None,
    *,
    name="Artwork",
    revisions=(),
    progress=lambda *_: None,
    first=None,
    shelf=None,
):
    """Interpret, edit, digitize and audit. Deterministic for equal input.

    `first` receives the first plan of every object, see `digitize`. `shelf` keeps the
    reading of the picture for later versions, see `readings`. The result is the same.
    """
    with _rare_collection():
        return _convert(raw, cfg, name, revisions, progress, first, shelf)


@contextmanager
def _rare_collection():
    """Python looks for unused rings of objects less often during a conversion.

    A large design holds millions of small objects that all stay in use. Searching them
    again and again took a twelfth of the time and freed next to nothing.
    """
    before = gc.get_threshold()
    gc.set_threshold(200_000, 50, 100)
    try:
        yield
    finally:
        gc.set_threshold(*before)


def read(raw, cfg, name, shelf=None, progress=lambda *_: None):
    """(graph before any edit, first plans), from the shelf if it is there."""
    cfg = cfg or InterpretConfig()
    kept = shelf.load(raw, cfg, name) if shelf else None
    if kept:
        return kept
    plans = {}
    graph = interpret(raw, cfg, name=name, plans=plans)
    if shelf:
        # `digitize` makes the plans that are missing here. Made now, they are kept.
        for o in graph.active:
            if plans.get(o.id, (None,))[0] != o:
                progress("sewing " + o.id)
                plans[o.id] = o, plan_object(o)
        shelf.save(raw, cfg, name, graph, plans)
    return graph, plans


def _convert(raw, cfg, name, revisions, progress, first, shelf):
    progress("reading artwork")
    graph, plans = read(raw, cfg, name, shelf, progress)
    graph = replay(graph, revisions)
    document, travel = digitize(graph, progress=progress, known=plans, first=first)
    progress("comparing with source")
    result = audit(raw, graph, document)
    reasons = differences(result)
    if not document["commands"]:
        return Conversion(graph, document, result, travel, "UNSUPPORTED", reasons)
    if reasons and document["status"] == "supported":
        document = hold_for_review(document, "source_difference", "; ".join(reasons))
    reasons += [d["question"] for d in decisions(graph, result)]
    held = {}
    for p in document["plans"]:
        if p["status"] == "supported" or p["object"]["kind"] == "mark":
            continue
        for issue in p["issues"]:
            if issue["code"] != "source_difference":
                held.setdefault(issue["message"], []).append(p["object"]["id"])
    reasons += [f"{', '.join(ids[:4])}: {text}" for text, ids in held.items()]
    quality = "SUPPORTED" if document["status"] == "supported" else "REVIEW"
    if document["excluded"] and quality == "SUPPORTED":
        quality = "REVIEW"
    return Conversion(graph, document, result, travel, quality, reasons)
