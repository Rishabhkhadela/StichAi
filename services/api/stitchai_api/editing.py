"""Rules for changing the objects of a finished version.

A change never touches the version it starts from. It names the exact object graph it
was made for, so it cannot be applied to another reading of the artwork.
"""

import json

from stitchai_engine.design_modes import economized, usable
from stitchai_engine.object_conversion import revise
from stitchai_engine.object_graph import MOST_EDITS, GraphError, ObjectGraph

from .config import Design, Problem

# Settings that decide how the picture is read. Object edits hold for one reading only.
READING = (
    "width_mm",
    "artwork",
    "crop",
    "exclude",
    "cloth_rgb",
    "surroundings_rgb",
    "shades",
)


def open_graph(raw):
    try:
        return ObjectGraph.from_dict(json.loads(raw))
    except (GraphError, ValueError, TypeError, KeyError) as error:
        raise Problem("STALE_REGION_SELECTION", 409) from error


def same_reading(a, b):
    return all(getattr(a, k) == getattr(b, k) for k in READING)


def steps(groups):
    """The groups of edits, none longer than one revision can hold."""
    return [
        g[at : at + MOST_EDITS] for g in groups for at in range(0, len(g), MOST_EDITS)
    ]


def revised(config, graph, groups):
    """Settings of the changed version. Every group of edits is its own revision."""
    revisions = list(config.object_revisions)
    for edits in steps(groups):
        try:
            changed = revise(graph, edits)
        except GraphError as error:
            raise Problem("INVALID_OBJECT_EDIT", detail=str(error)[:300]) from error
        except (TypeError, KeyError, ValueError) as error:
            raise Problem("INVALID_OBJECT_EDIT") from error
        revisions.append(dict(parent_sha256=graph.sha256, edits=edits))
        graph = changed
    if len(revisions) > 200:
        raise Problem("RESOURCE_LIMIT_EXCEEDED", 413)
    return Design(
        **{
            **config.model_dump(),
            "interpretation": "objects",
            "object_revisions": revisions,
            # The search belongs to one version. Its result is a revision like others.
            "visits": None,
        }
    )


def accepted(review, key, places=None):
    """(title, edits) of a published proposal, or of single places of it.

    The edits always come from the published file, never from the browser.
    """
    offered = [*review["proposals"], *review.get("economies", ())]
    found = next((p for p in offered if p["key"] == key), None)
    if found is None:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    if places is None:
        return found["title"], found["edits"]
    details = found["details"]
    if not places or not all(0 <= n < len(details) for n in places):
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    wanted = sorted({k for n in places for k in details[n].get("edits", ())})
    if not wanted:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    title = f"{found['title']}: {len(set(places))} of {len(details)} places"
    return title, [found["edits"][k] for k in wanted]


def optimized(review, graph):
    """Every small change that keeps the size, one revision for each kind.

    Thread merges and left-out details are decisions of their own and never included.
    """
    groups, titles = [], []
    for p in review["proposals"]:
        if p.get("separate"):
            continue
        kept = usable(graph, p)
        if kept["edits"]:
            for edits in steps([kept["edits"]]):
                graph = revise(graph, edits)
            groups.append(kept["edits"])
            titles.append(p["title"])
    if not groups:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    return titles, groups


def production(review, graph):
    """The small changes first, then what saves threads and cuts.

    Returns (titles, groups of edits). Each of them is visible in the artwork.
    """
    try:
        titles, groups = optimized(review, graph)
    except Problem:
        titles, groups = [], []
    for edits in steps(groups):
        graph = revise(graph, edits)
    for p in economized(graph, review.get("economies", ()))[0]:
        groups.append(p["edits"])
        titles.append(p["title"])
    if not groups:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    return titles, groups


def decided(review, answers):
    """(title, edits) of decisions about disputed places, named by their number.

    Outlines and objects come from the published file. A place without an answer stays
    open, so nothing is decided by not looking at it.
    """
    places = {p["id"]: p for p in review.get("places", ())}
    if not answers or not set(answers) <= set(places):
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    edits = [
        dict(
            op="decide_region",
            outline=places[key]["outline"] or [],
            decision=answers[key],
            objects=places[key]["objects"] if answers[key] == "cloth" else [],
        )
        for key in sorted(answers)
    ]
    count = [sum(v == k for v in answers.values()) for k in ("artwork", "cloth")]
    return f"Decided places: {count[0]} artwork, {count[1]} cloth", edits


def searched(config, profile):
    """The same version once more, with a search for an order this machine carries."""
    return Design(
        **{**config.model_dump(), "interpretation": "objects", "visits": profile}
    )


def shaded(config):
    """Settings for reading the artwork again with light and dark shades kept apart."""
    if config.shades == "close":
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    return Design(
        **{
            **config.model_dump(),
            "interpretation": "objects",
            "shades": "close",
            "object_revisions": [],
            "visits": None,
        }
    )


def enlarged(config, review, width=None):
    """Settings for reading the artwork again at a larger size."""
    larger = review.get("larger") or {}
    width = width or larger.get("width_mm")
    if not width or width <= config.width_mm:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    limit = next(
        m.le for m in Design.model_fields["width_mm"].metadata if hasattr(m, "le")
    )
    if width > limit:
        raise Problem("RESOURCE_LIMIT_EXCEEDED")
    return Design(
        **{
            **config.model_dump(),
            "interpretation": "objects",
            "width_mm": width,
            "object_revisions": [],
            "visits": None,
        }
    )
