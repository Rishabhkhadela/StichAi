"""Object interpretation behind the same report, files and gates as the region path."""

import gc
import json
import math
import pickle
from dataclasses import replace
from time import perf_counter

from PIL import Image, ImageDraw
from shapely.geometry import shape
from stitchai_engine import (
    design_modes,
    machine_visits,
    mark_meaning,
    perceptual,
    size_limits,
    source_direction,
)
from stitchai_engine.controller import CARRY, PROFILES, WARNING
from stitchai_engine.decomposition import cuts
from stitchai_engine.grid_planning import capability
from stitchai_engine.interpret import InterpretConfig
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_conversion import convert, decisions
from stitchai_engine.object_digitizer import reachable
from stitchai_engine.object_graph import GraphError
from stitchai_engine.simulation import load_scene
from stitchai_engine.simulation_cli import page
from stitchai_engine.simulation_render import render
from stitchai_engine.source_audit import scene as source_scene
from stitchai_engine.stai import canonical, parse, stored, verify

from .config import ENGINE, Problem

RANK = {"INVALID": 0, "UNSUPPORTED": 1, "REVIEW": 2, "SUPPORTED": 3}
# These region-path refusals say nothing about whether the artwork can be sewn.
RECOVERABLE = {"RESOURCE_LIMIT_EXCEEDED", "UNSUPPORTED_GEOMETRY", "INVALID_GEOMETRY"}


def _picture(graph, size):
    """Interpreted colors on the source canvas. Left-out areas stay clear."""
    im = Image.new("RGBA", size)
    pen = ImageDraw.Draw(im)
    mm = graph.metrics["mm_per_source_pixel"]
    cx, cy = graph.metrics["center_source_px"]

    def px(p):
        return cx + p[0] / mm, cy - p[1] / mm

    byid = {o.id: o for o in graph.objects}
    for key in graph.order():
        o = byid[key]
        if o.review == "excluded":
            continue
        rgb = (*graph.colors[o.color], 255)
        if o.polygon is None:
            for s in o.strokes:
                w = max(1, round(max(s.widths) / mm))
                pen.line([px(p) for p in s.points], fill=rgb, width=w)
            continue
        g = o.polygon
        outer = [px(p) for p in g.exterior.coords]
        # Only the part of the picture that this object touches.
        x0 = max(0, math.floor(min(p[0] for p in outer)) - 1)
        y0 = max(0, math.floor(min(p[1] for p in outer)) - 1)
        x1 = min(size[0], math.ceil(max(p[0] for p in outer)) + 2)
        y1 = min(size[1], math.ceil(max(p[1] for p in outer)) + 2)
        if x1 <= x0 or y1 <= y0:
            continue
        layer = Image.new("L", (x1 - x0, y1 - y0))
        brush = ImageDraw.Draw(layer)
        brush.polygon([(x - x0, y - y0) for x, y in outer], fill=255)
        for ring in g.interiors:
            hole = [px(p) for p in ring.coords]
            brush.polygon([(x - x0, y - y0) for x, y in hole], fill=0)
        im.paste(rgb, (x0, y0, x1, y1), layer)
    return im


def _rows(result):
    """One review row per object. Omitted marks and frames are listed too."""
    plans = {p["object"]["id"]: p for p in result.document["plans"]}
    rows = []
    for o in result.graph.objects:
        p = plans.get(o.id)
        sewn = p["object"] if p else {}
        ratio = p["coverage"].get("top", {}).get("area_ratio") if p else None
        technique = sewn.get("technique", "none")
        holes = len(o.polygon.interiors) if o.polygon is not None else 0
        text = f"{o.label}. {o.intent.reason}".strip().rstrip(".") + "."
        if o.minimum_design_width_mm:
            text += f" Full detail needs a width of {o.minimum_design_width_mm:g} mm."
        rows.append(
            dict(
                region=p["region"] if p else "region-" + o.id,
                object=o.id,
                kind=o.kind,
                label=o.label,
                strategy="left out"
                if o.review == "excluded"
                else technique.replace("_", " "),
                reason=text,
                status="excluded" if o.review == "excluded" else p["status"],
                issues=p["issues"] if p else [],
                features=dict(holes=holes, branches=0),
                partition=None,
                coverage=ratio,
                residual=None
                if ratio is None
                else round((1 - ratio) * shape(p["original"]).area, 4),
                technique=o.intent.technique,
                alternatives=list(o.intent.alternatives),
                angle_deg=o.intent.angle_deg,
                review=o.review,
                evidence=o.evidence.basis,
                minimum_design_width_mm=o.minimum_design_width_mm,
                attempts=sewn.get("attempts", []),
            )
        )
    return rows


FIELD_OF = dict(brother="Brother PR1050X", melco="Melco SUMMIT")
# Profiles for which a sewing order with more thread stops can be searched.
MORE_VISITS = ("brother-pr1050x-j5", "brother-pr1050x-j8")


def compatibility(graph, doc, status, reason):
    """What each machine profile can do with this version. Digital facts only."""
    fits = {
        f["machine"]: f for f in design_modes.fitting(graph.width_mm, graph.height_mm)
    }
    rows = [
        dict(
            profile="generic-dst-1",
            level="strict",
            status=status,
            reason=reason,
            note="Digital checks only. No machine has confirmed this profile yet.",
        )
    ]
    for key, (count, settings) in PROFILES.items():
        field = fits[FIELD_OF[key.split("-")[0]]]
        problem, more = None, False
        if doc["status"] != "supported" or doc["excluded"]:
            problem = "The design is not complete."
        elif not field["fits"]:
            problem = "The design is larger than the sewing field."
        elif far := machine_visits.long_moves(doc, key):
            more = key in MORE_VISITS
            problem = (
                f"{len(far)} {'movement is' if len(far) == 1 else 'movements are'} "
                f"longer than {CARRY[key]:.1f} mm, which a jump count of {count} can "
                "carry behind a cut."
                + (" More stops of the same thread may solve it." if more else "")
            )
        elif doc["constraints"].get("color_order") and not reachable(
            graph.active, CARRY[key]
        ):
            problem = (
                f"Two parts of one thread lie more than {CARRY[key]:.0f} mm apart. "
                f"A jump count of {count} can't carry that move in any sewing order."
            )
        rows.append(
            dict(
                profile=key,
                level="experimental",
                status="NOT_POSSIBLE" if problem else "TEST_ONLY",
                reason=problem,
                more_visits=more,
                machine=field["machine"],
                field_mm=field["field_mm"],
                turned_90_degrees=field["turned_90_degrees"],
                jumps_for_a_cut=count,
                settings=settings,
                note=WARNING,
            )
        )
    return rows


def process_objects(data, c, s, stage, export, *, why="chosen by user", shelf=None):
    from .pipeline import controller_test, digest, limit, machine, png, validate

    files, times, marks = {}, {}, {}
    start, prev = perf_counter(), None

    def tick(name, sample=b""):
        nonlocal prev, start
        if prev:
            times[prev] = round((perf_counter() - start) * 1000, 3)
            marks[prev] = digest(sample)
        stage(name)
        start, prev = perf_counter(), name

    tick("validating_source")
    pre = validate(data, s)
    files["normalized.png"] = files["processed.png"] = png(pre.image)
    tick("interpreting_artwork", data)
    count = 0

    def progress(message):
        # Every step can be cancelled. The job log keeps only the broad stages.
        nonlocal count
        count += 1
        if message == "comparing with source":
            tick("comparing_with_source")
        elif message.startswith("sewing") and prev != "sewing_objects":
            tick("sewing_objects")
        elif count % 12 == 0:
            stage(prev)

    cfg = InterpretConfig(
        width_mm=c.width_mm,
        panel=getattr(c, "artwork", None),
        crop=getattr(c, "crop", None),
        exclude=tuple(getattr(c, "exclude", ()) or ()),
        ground=getattr(c, "cloth_rgb", None),
        around=getattr(c, "surroundings_rgb", None),
        areas=tuple(a.model_dump() for a in getattr(c, "areas", ()) or ()),
        shades=getattr(c, "shades", "few"),
    )
    wanted = getattr(c, "visits", None)
    first = {} if wanted else None
    try:
        result = convert(
            data,
            cfg,
            name="logo",
            revisions=getattr(c, "object_revisions", ()),
            progress=progress,
            first=first,
            shelf=shelf,
        )
    except GraphError as error:
        raise Problem("STALE_REGION_SELECTION") from error
    except ValueError as error:
        text = str(error)
        if "separate artworks" in text or "artwork panel" in text:
            raise Problem("CHOOSE_ONE_ARTWORK") from error
        if "no area near the color" in text:
            raise Problem("CLOTH_COLOR_NOT_FOUND") from error
        if any(k in text for k in ("budget", "limit", "more than", "too many")):
            raise Problem("RESOURCE_LIMIT_EXCEEDED", 413) from error
        raise Problem("UNSUPPORTED_GEOMETRY") from error
    if wanted:
        # Needed again at the end. Packed, the plans take a small part of the memory.
        first = pickle.dumps(first, pickle.HIGHEST_PROTOCOL)
    graph, doc = result.graph, result.document
    limit(len(doc["commands"]) <= s.events)
    tick("validating_geometry", canonical(doc["commands"]))
    try:
        native = stored(doc)
    except ValueError as error:
        raise Problem("RESOURCE_LIMIT_EXCEEDED", 413) from error
    limit(len(native) <= s.artifact_bytes)
    # What is published is read back, checked and used from here on. Two copies of a
    # large design would need more memory than a worker has, so the first one goes.
    doc = result = replace(result, document=None)
    doc = verify(parse(native))
    # The thread chart writes a color as it did before, in round brackets.
    doc["threads"] = {k: v and tuple(v) for k, v in doc["threads"].items()}
    result = replace(result, document=doc)
    files["design.stai"] = native
    files["object_graph.json"] = canonical(graph.to_dict())
    files["source_audit.json"] = canonical(result.audit)
    tick("checking_details", files["source_audit.json"])
    seen = source_scene(data, graph, doc)
    limits = size_limits.analyse(data, graph, doc, result.audit, seen=seen)
    rows = mark_meaning.classify(None, graph, doc, seen, dots=True)
    offered = design_modes.proposals(graph, limits, seen, doc, rows)
    review = design_modes.review(
        graph,
        doc,
        result.audit,
        limits,
        offered,
        seen=seen,
        hoop=(c.hoop_width, c.hoop_height),
        rows=rows,
    )
    # Written below. The place in the list of files stays the same.
    files["review.json"] = b""
    files["look.png"] = png(perceptual.drawn(seen, graph))
    look = review["look"]
    look = dict(
        version=look["version"],
        doubtful=look["doubtful"],
        likeness=look.get("likeness"),
        major=sorted({f["kind"] for f in look["findings"] if f["major"]}),
    )
    rows = None
    ways = source_direction.look(doc, seen)
    direction = source_direction.compare(doc, seen, ways)
    files["direction.png"] = png(source_direction.picture(ways))
    del seen, ways
    looked = None
    if wanted:
        # This plans the whole design a second time. The picture steps above need a lot
        # of memory of their own, so the two never come together.
        first = pickle.loads(first)
        more = machine_visits.offer(
            graph, doc, profiles=(wanted,), first=first, progress=progress
        )
        looked = dict(profile=wanted, found=more is not None)
        review["proposals"] += [more] if more else []
        first = None
        gc.collect()
    files["review.json"] = canonical(dict(review, visits=looked))
    review = None
    files["segmented.png"] = png(_picture(graph, pre.image.size))
    tick("validating_export", native)
    status, reason = "NOT_REQUESTED", None
    if export:
        status, reason = (
            machine(doc, c, s, files, planned=True)
            if result.quality == "SUPPORTED"
            else ("REJECTED", "EXPORT_NOT_ELIGIBLE")
        )
    test = None
    if export and result.quality == "SUPPORTED":
        test = controller_test(doc, c, s, files, status)
    files["export_validation.json"] = canonical(
        dict(status=status.lower(), reason=reason)
    )
    tick("rendering", files["export_validation.json"])
    scene = load_scene(stai=doc, limit=s.events)
    steps = json.loads(files.get("quantization.json", b"[]"))
    previous = [0.0, 0.0]
    for event, step in zip(scene["events"], steps, strict=True) if steps else ():
        point = [n / 10 for n in step["position_units"]]
        if event["op"] == "STITCH":
            event.update(
                quantized=[previous, point], invalid=False, error=step["error_mm"]
            )
        previous = point
    scene["export_status"] = status.lower()
    if reason:
        scene["warnings"].append(reason)
    scene["engine_version"] = ENGINE
    files["simulation_scene.json"] = canonical(scene)
    limit(len(files["simulation_scene.json"]) <= s.artifact_bytes)
    files["simulator.html"] = page(files["simulation_scene.json"])
    for name, kind, fabric in (
        ("technical", "technical", c.fabric),
        ("realistic", "realistic", c.fabric),
        ("transparent", "realistic", "transparent"),
    ):
        files[name + ".png"] = png(render(scene, kind, size=c.size, fabric=fabric))
    files["technical.svg"] = render(scene, "technical", size=c.size, svg=True)
    tick("publishing", files["simulation_scene.json"])
    profile = Profile(width=c.hoop_width, height=c.hoop_height, records=s.records)
    files["machine_profile.json"] = canonical(capability(profile))
    colors = {f"color-{k}": v for k, v in graph.colors.items()}
    report = dict(
        diagnostics=dict(
            preprocessing="Object interpretation: " + graph.metrics["color_reading"],
            grid="Planned on the 0.1 mm grid",
            adjustments=sum(bool(x.get("adjusted")) for x in steps),
            profile="generic-dst-1",
            algorithm="objects-1 / " + doc["settings"]["search"],
            trims=cuts(doc),
            palette=colors,
        ),
        interpretation=dict(
            used="objects",
            why=why,
            revision=graph.revision,
            graph_sha256=graph.sha256,
            size_mm=[round(graph.width_mm, 2), round(graph.height_mm, 2)],
            decisions=decisions(graph, result.audit),
            look=look,
            direction={k: v for k, v in direction.items() if k != "objects"}
            | dict(offers=source_direction.turns(direction, graph)),
            audit={k: v for k, v in result.audit.items() if not isinstance(v, list)},
            moves=result.travel,
            details={
                k: v for k, v in limits.items() if k not in ("features", "limits")
            },
        ),
        engine=ENGINE,
        source=digest(data),
        config_hash=digest(canonical(c.model_dump())),
        quality=result.quality,
        machine=status,
        physical="UNVERIFIED",
        reason=reason,
        regions=_rows(result),
        stitches=scene["stats"]["penetrations"],
        warnings=[*graph.notes, *result.reasons, *doc["reasons"], *scene["warnings"]],
        stage_ms=times,
        stage_hashes=marks,
        stage_inputs=dict(zip(times, [digest(data), *marks.values()])),
        limits={k: getattr(s, k) for k in ("stitches", "events", "records")},
    )
    report["machines"] = compatibility(graph, doc, status, reason)
    if shelf:
        # Whether the picture was read again. The stitches are the same either way.
        report["diagnostics"]["reading"] = shelf.report["result"]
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


def process_auto(regions, data, c, s, stage, export, *, shelf=None):
    """Keep every result the region path already completes. Try objects otherwise."""
    problem = first = None
    try:
        first = regions()
        if first[0]["quality"] == "SUPPORTED":
            return first
        why = "the region path left this artwork in " + first[0]["quality"].lower()
    except Problem as error:
        if error.code not in RECOVERABLE:
            raise
        problem, why = error, "the region path refused this artwork: " + error.code
    try:
        second = process_objects(data, c, s, stage, export, why=why, shelf=shelf)
    except Problem:
        if first is None:
            raise problem from None
        return first
    if first is None or RANK[second[0]["quality"]] > RANK[first[0]["quality"]]:
        return second
    return first
