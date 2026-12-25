"""Rules for changing the objects of a finished version.

A change never touches the version it starts from. It names the exact object graph it
was made for, so it cannot be applied to another reading of the artwork.
"""

import json

from stitchai_engine.design_modes import usable
from stitchai_engine.object_conversion import revise
from stitchai_engine.object_graph import GraphError, ObjectGraph

from .config import Design, Problem

# Settings that decide how the picture is read. Object edits hold for one reading only.
READING = (
    "width_mm",
    "artwork",
    "crop",
    "exclude",
    "cloth_rgb",
    "surroundings_rgb",
)


def open_graph(raw):
    try:
        return ObjectGraph.from_dict(json.loads(raw))
    except (GraphError, ValueError, TypeError, KeyError) as error:
        raise Problem("STALE_REGION_SELECTION", 409) from error


def same_reading(a, b):
    return all(getattr(a, k) == getattr(b, k) for k in READING)


def revised(config, graph, groups):
    """Settings of the changed version. Every group of edits is its own revision."""
    revisions = list(config.object_revisions)
    for edits in groups:
        try:
            changed = revise(graph, edits)
        except (GraphError, TypeError, KeyError, ValueError) as error:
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
        }
    )


def accepted(review, key, places=None):
    """(title, edits) of a published proposal, or of single places of it.

    The edits always come from the published file, never from the browser.
    """
    found = next((p for p in review["proposals"] if p["key"] == key), None)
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
            graph = revise(graph, kept["edits"])
            groups.append(kept["edits"])
            titles.append(p["title"])
    if not groups:
        raise Problem("PROPOSAL_NOT_FOUND", 404)
    return titles, groups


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
        }
    )
