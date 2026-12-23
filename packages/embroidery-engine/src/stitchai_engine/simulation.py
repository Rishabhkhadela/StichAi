"""Chronological simulation events in absolute design millimeters."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import math
from shapely.geometry import LineString, shape, mapping
from .dst_reader import decode
from .machine_export import compile_export, Profile, grid
from .stai import verify, read_json, canonical, parse
from .sequencing import read_inputs, SequencingConfig

LIMIT = 200000


def build(name, kind, commands, threads, limit=LIMIT):
    if not 1 <= limit <= LIMIT:
        raise ValueError("command limit outside supported range")
    events = []
    blocks = []
    pos = (0.0, 0.0)
    attached = False
    clock = 0.0
    counts = Counter()
    lengths = Counter()
    xmin = ymin = xmax = ymax = 0.0
    for i, c in enumerate(commands):
        if i >= limit:
            raise ValueError("simulation command limit")
        op = c["op"]
        if op not in ("STITCH", "JUMP", "TRIM", "STOP", "COLOR_CHANGE", "END"):
            raise ValueError("unknown command")
        p = c["point"]
        if (op in ("STITCH", "JUMP")) != (p is not None):
            raise ValueError("movement semantics")
        end = tuple(p) if p is not None else pos
        if len(end) != 2 or not all(math.isfinite(v) for v in end):
            raise ValueError("invalid destination")
        if not blocks or op == "COLOR_CHANGE":
            blocks.append(
                dict(
                    start=i,
                    color=c["color"],
                    rgb=threads.get(c["color"]),
                    stitches=0,
                    jumps=0,
                    stitched_mm=0.0,
                    regions=[],
                )
            )
        length = math.dist(pos, end)
        lengths[op] += length
        counts[op] += 1
        block = blocks[-1]
        block["end"] = i
        block["jumps"] += op == "JUMP"
        if c.get("region") and c["region"] not in block["regions"]:
            block["regions"].append(c["region"])
        if op == "STITCH":
            block["stitched_mm"] += length
            attached = True
            blocks[-1]["stitches"] += 1
        elif op in ("TRIM", "COLOR_CHANGE"):
            attached = False
        duration = {
            "STITCH": 0.1,
            "JUMP": length / 50,
            "TRIM": 0.4,
            "COLOR_CHANGE": 2.0,
            "STOP": 1.0,
            "END": 0.0,
        }[op]
        clock += duration
        events.append(
            dict(
                **c,
                start=pos,
                end=end,
                index=i,
                block=len(blocks) - 1,
                length=length,
                attached=attached,
                time=clock,
            )
        )
        xmin = min(xmin, end[0])
        ymin = min(ymin, end[1])
        xmax = max(xmax, end[0])
        ymax = max(ymax, end[1])
        pos = end
    return dict(
        version=1,
        name=name,
        kind=kind,
        events=events,
        blocks=blocks,
        bounds=[xmin, ymin, xmax, ymax],
        stats=dict(
            counts=dict(counts), lengths_mm=dict(lengths), estimated_seconds=clock
        ),
        regions=[],
        warnings=[],
        source_status="unknown",
        export_status="unknown",
        hoop=None,
    )


def native_commands(doc):
    lookup = {
        p["path_id"]: (l["role"], l["strategy"])
        for g in doc["plans"]
        for l in g["layers"]
        for p in l["paths"]
    }
    for c in doc["commands"]:
        role, strategy = lookup[c["path"]]
        yield {**c, "role": role, "strategy": strategy}


def load_scene(
    *, stai=None, dst=None, chart=None, manifest=None, validation=None, limit=LIMIT
):
    if not stai and not dst:
        raise ValueError("input required")
    if not 1 <= limit <= LIMIT:
        raise ValueError("simulation command limit")
    doc = None
    if isinstance(stai, dict):
        # Already parsed. Its content is still verified like that of a file.
        doc = verify(stai)
    elif stai:
        doc = verify(parse(stai) if isinstance(stai, bytes) else read_json(stai))
    threads = dict(doc["threads"]) if doc else {}
    profile = None
    if manifest:
        m = read_json(manifest)
        if doc and m["id"] != doc["sha256"]:
            raise ValueError("manifest document mismatch")
        profile = Profile(**m["profile"])
    if dst:
        with Path(dst).open("rb") as f:
            data = f.read(513 + limit * 3)
        result = decode(data, limit)
        if manifest and sha256(data).hexdigest() != m["files"]["design.dst"]["sha256"]:
            raise ValueError("manifest binary mismatch")
        companion = {}
        if doc:
            from .grid_planning import compile_planned

            compiler = (
                compile_planned
                if doc["engine_version"]
                in (
                    "0.5.0",
                    "0.6.0",
                    "0.7.0",
                    "0.8.0",
                    "0.9.0",
                    "0.10.0",
                    "0.11.0",
                    "0.12.0",
                )
                else compile_export
            )
            encoded, _, steps, expected_chart, _ = compiler(doc, profile or Profile())
            if encoded != data:
                raise ValueError("DST companion mismatch")
            for source, step in zip(native_commands(doc), steps):
                for j in range(
                    step["first_record"], step["first_record"] + step["record_count"]
                ):
                    companion[j] = source
        chart_data = read_json(chart) if chart else None
        if chart_data is not None:
            if doc and canonical(chart_data) != canonical(expected_chart):
                raise ValueError("thread chart mismatch")
            if len(chart_data) != int(result["header"]["CO"]) + 1:
                raise ValueError("thread block count mismatch")
            for j, b in enumerate(chart_data):
                rgb = b["rgb"]
                if b["index"] != j or (
                    rgb is not None
                    and (
                        len(rgb) != 3
                        or any(type(c) != int or not 0 <= c <= 255 for c in rgb)
                    )
                ):
                    raise ValueError("invalid thread chart")
                threads[b["thread"]] = rgb
        commands = []
        block = 0
        for i, ((op, _, _), (x, y)) in enumerate(
            zip(result["rows"], result["points"][1:])
        ):
            block += op == "COLOR_CHANGE"
            src = companion.get(i, {})
            color = (
                chart_data[block]["thread"]
                if chart_data
                else src.get("color", f"block-{block + 1}")
            )
            commands.append(
                dict(
                    op=op,
                    point=[x / 10, y / 10] if op in ("STITCH", "JUMP") else None,
                    color=color,
                    region=src.get("region"),
                    path=src.get("path"),
                    layer=src.get("layer"),
                    role=src.get("role"),
                    strategy=src.get("strategy"),
                    tag=src.get("tag"),
                    source_index=src.get("id"),
                    original=src.get("point") if op == "STITCH" else None,
                )
            )
        scene = build(result["header"]["LA"], "decoded DST", commands, threads, limit)
        if not doc:
            scene["warnings"].append(
                "Source geometry, layers and logical trims unavailable."
            )
        if doc:
            scene["export_status"] = "matched binary"
    else:
        scene = build(doc["name"], "native STAI", native_commands(doc), threads, limit)
    if doc:
        scene.update(
            name=doc["name"], source_status=doc["status"], document_hash=doc["sha256"]
        )
        scene["regions"] = [
            {
                k: g.get(k)
                for k in (
                    "region",
                    "color",
                    "original",
                    "compensated",
                    "coverage",
                    "footprint",
                )
            }
            for g in doc["plans"]
        ]
        scene["warnings"].extend(map(str, doc["reasons"]))
        if not dst:
            try:
                nodes, *_ = read_inputs(
                    doc["plans"],
                    SequencingConfig(**doc["settings"]),
                    doc["constraints"],
                )
            except ValueError:
                nodes = {}
            for e in scene["events"]:
                if e["op"] == "STITCH":
                    a, b = [
                        tuple(grid(v) / 10 for v in p) for p in (e["start"], e["end"])
                    ]
                    e["quantized"] = [a, b]
                    e["error"] = math.dist(b, e["end"])
                    n = nodes[e["path"]]
                    line = LineString([a, b])
                    e["invalid"] = (
                        a == b
                        or not n.guard.covers(line)
                        or not n.minimum - 1e-8 <= line.length <= n.maximum + 1e-8
                    )
        else:
            scene["native_segments"] = {
                str(e["id"]): [e["start"], e["end"]]
                for e in build(
                    doc["name"], "native", native_commands(doc), threads, LIMIT
                )["events"]
                if e["op"] == "STITCH"
            }
            for e in scene["events"]:
                if e["original"]:
                    e["error"] = math.dist(e["original"], e["end"])
    if doc:
        for r in scene["regions"]:
            if r["original"] and r["footprint"]:
                residual = shape(r["original"]).difference(shape(r["footprint"]))
                r["uncovered"] = mapping(residual) if not residual.is_empty else None
        scene["quality"] = {
            k: doc["validation"].get(k)
            for k in (
                "original_density",
                "combined_density",
                "exposed_spans",
                "endpoint_cell_peaks",
            )
        }
    if (
        stai
        and not isinstance(stai, (bytes, dict))
        and not validation
        and Path(stai).name == "design.stai"
    ):
        candidate = Path(stai).with_name("export_validation.json")
        if candidate.is_file():
            validation = candidate
    if validation:
        report = read_json(validation)
        scene["reported_export_status"] = report["status"]
        if report["status"] == "rejected":
            scene["export_status"] = "rejected"
            scene["warnings"].append(report.get("reason", "Export rejected"))
    if profile:
        w, h = profile.width / 2 - profile.margin, profile.height / 2 - profile.margin
        scene["hoop"] = [
            -w - profile.origin_x,
            -h - profile.origin_y,
            w - profile.origin_x,
            h - profile.origin_y,
        ]
    events = scene["events"]
    stitches = [e for e in events if e["op"] == "STITCH"]
    counts = scene["stats"]["counts"]
    scene["stats"].update(
        command_count=len(events),
        thread_blocks=len(scene["blocks"]),
        penetrations=len(stitches),
        decoded_stitch_records=len(stitches) if dst else None,
        logical_trims=(
            doc["validation"].get("command_counts", {}).get("TRIM") if doc else None
        ),
        original_stitch_movements=(
            doc["validation"].get("original_movements") if doc else None
        ),
        underlay=sum(e.get("role") == "UNDERLAY" for e in stitches) if doc else None,
        top=sum(e.get("role") == "TOP_STITCH" for e in stitches) if doc else None,
        hidden=sum(e.get("tag") == "hidden" for e in stitches) if doc else None,
        reinforcement=(
            sum(e.get("tag") in ("tie_in", "tie_off") for e in stitches)
            if doc
            else None
        ),
        travel_dimensions_mm=[
            scene["bounds"][2] - scene["bounds"][0],
            scene["bounds"][3] - scene["bounds"][1],
        ],
    )
    # Keep a bounded representative in each 0.05 mm bucket, matching Phase 7's
    # lower-bound convention for near duplicates. Jumps contribute no landings.
    micro = {}
    exact = set()
    for e in stitches:
        p = tuple(e["end"])
        ix, iy = (math.floor(v / 0.05) for v in p)
        e["duplicate"] = p in exact
        e["near_duplicate"] = any(
            0 < math.dist(p, micro[k]) <= 0.05
            for k in ((ix + i, iy + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
            if k in micro
        )
        micro.setdefault((ix, iy), p)
        exact.add(p)
    scene["stats"]["exact_repeats"] = sum(e["duplicate"] for e in stitches)
    scene["stats"]["near_duplicate_lower_bound"] = sum(
        e["near_duplicate"] for e in stitches
    )
    return scene


def playback(scene, count):
    if type(count) != int or not 0 <= count <= len(scene["events"]):
        raise ValueError("timeline index out of range")
    return scene["events"][:count]


def retime(scene, spm=600, jump_speed=50, trim=0.4, color_change=2, stop=1):
    """Illustrative playback time in seconds, at fixed user-selected rates."""
    if (
        not all(math.isfinite(v) for v in (spm, jump_speed, trim, color_change, stop))
        or min(spm, jump_speed) <= 0
        or min(trim, color_change, stop) < 0
    ):
        raise ValueError("invalid playback timing")
    clock = 0.0
    for e in scene["events"]:
        clock += {
            "STITCH": 60 / spm,
            "JUMP": e["length"] / jump_speed,
            "TRIM": trim,
            "COLOR_CHANGE": color_change,
            "STOP": stop,
            "END": 0,
        }[e["op"]]
        e["time"] = clock
    scene["stats"]["estimated_seconds"] = clock
    scene["timing"] = dict(
        spm=spm,
        jump_mm_s=jump_speed,
        trim_s=trim,
        color_change_s=color_change,
        stop_s=stop,
    )
