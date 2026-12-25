"""Export a complete native document through a bounded generic DST profile."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP
import csv
import hashlib
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from shapely.geometry import LineString
from .dst import encode
from .dst_reader import decode
from .sequencing import SequencingConfig, read_inputs
from .stai import canonical, stored, verify


class GeometryError(ValueError):
    def __init__(self, message, line):
        super().__init__(message)
        self.points = list(line.coords)


@dataclass(frozen=True)
class Profile:
    width: float = 100
    height: float = 100
    margin: float = 0
    origin_x: float = 0
    origin_y: float = 0
    minimum: float = 0.1
    maximum: float = 12.1
    jump_limit: int = 121
    records: int = 200000
    trim: str = "reject"
    tolerance: float = 0.070711

    def __post_init__(self):
        if not all(
            math.isfinite(v)
            for v in (
                self.width,
                self.height,
                self.margin,
                self.origin_x,
                self.origin_y,
                self.minimum,
                self.maximum,
                self.tolerance,
            )
        ):
            raise ValueError("nonfinite profile")
        if not (
            0 <= 2 * self.margin < min(self.width, self.height)
            and 0 < self.minimum <= self.maximum
            and 1 <= self.jump_limit <= 121
            and 0 < self.records <= 200000
            and self.tolerance >= 0
            and self.trim in ("reject", "three-jump", "diagnostic-omit")
        ):
            raise ValueError("invalid profile")


def grid(v):
    return int((Decimal(str(v)) * 10).to_integral_value(rounding=ROUND_HALF_UP))


def split(dx, dy, limit):
    count = (max(abs(dx), abs(dy)) + limit - 1) // limit
    last = (0, 0)
    for i in range(1, count + 1):
        current = tuple((v * i) // count for v in (dx, dy))
        yield current[0] - last[0], current[1] - last[1]
        last = current


def normalize(doc, cfg, *, positions=None):
    if doc["status"] != "supported" or doc["excluded"]:
        raise ValueError("ineligible source: " + doc["status"])
    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    rows = []
    steps = []
    blocks = []
    errors = []
    markers = []
    bounds = [(0, 0)]
    x = y = 0
    previous = None
    source_position = (0, 0)

    def hoop(a, b):
        if (
            abs(a + cfg.origin_x) > cfg.width / 2 - cfg.margin + 1e-9
            or abs(b + cfg.origin_y) > cfg.height / 2 - cfg.margin + 1e-9
        ):
            raise ValueError("usable hoop exceeded")

    def append(op, dx, dy):
        nonlocal x, y
        if len(rows) >= cfg.records:
            raise ValueError("record limit")
        x += dx
        y += dy
        hoop(x / 10, y / 10)
        rows.append((op, dx, dy))

    hoop(0, 0)
    for c in doc["commands"]:
        n = nodes[c["path"]]
        op = c["op"]
        start = len(rows)
        if not blocks or op == "COLOR_CHANGE":
            rgb = doc["threads"][c["color"]]
            blocks.append(
                dict(
                    index=len(blocks),
                    thread=c["color"],
                    rgb=rgb,
                    hex=None if rgb is None else "#%02x%02x%02x" % tuple(rgb),
                    regions=[],
                    stitches=0,
                    position_units=(x, y),
                )
            )
        if n.region not in blocks[-1]["regions"]:
            blocks[-1]["regions"].append(n.region)
        if op in ("STITCH", "JUMP"):
            p = c["point"]
            hoop(*p)
            if (
                op == "STITCH"
                and not cfg.minimum - 1e-8
                <= math.dist(source_position, p)
                <= cfg.maximum + 1e-8
            ):
                raise ValueError("source stitch exceeds profile length limits")
            source_position = p
            bounds.append(p)
            ordinary = tuple(map(grid, p))
            a, b = ordinary if positions is None else positions[c["id"]]
            if type(a) is not int or type(b) is not int:
                raise ValueError("integer grid coordinates required")
            dx, dy = a - x, b - y
            err = math.dist(p, (a / 10, b / 10))
            errors.append(err)
            if err > cfg.tolerance + 1e-12:
                raise ValueError("quantization tolerance exceeded")
            if dx == dy == 0:
                raise ValueError("quantized zero-length movement")
            if op == "STITCH":
                line = LineString([(x / 10, y / 10), (a / 10, b / 10)])
                if (
                    not max(n.minimum, cfg.minimum) - 1e-8
                    <= line.length
                    <= min(n.maximum, cfg.maximum) + 1e-8
                ):
                    raise GeometryError("quantized stitch length", line)
                if max(abs(dx), abs(dy)) > 121:
                    raise ValueError("oversized STITCH requires added penetrations")
                if not n.guard.covers(line) or (
                    not n.holes.is_empty and line.relate_pattern(n.holes, "T********")
                ):
                    raise GeometryError(
                        "quantized stitch outside authorized geometry or inside hole",
                        line,
                    )
                if c["tag"] in ("connector", "hidden") and (
                    previous is None
                    or not previous.travel_guard.covers(line)
                    or not n.travel_guard.covers(line)
                ):
                    raise ValueError("quantized connector containment")
                if c["tag"] == "hidden" and not n.future.covers(line):
                    raise ValueError("quantized hidden travel exposed")
                append(op, dx, dy)
                blocks[-1]["stitches"] += 1
                if c["tag"] == "original":
                    previous = n
            else:
                for mx, my in split(dx, dy, cfg.jump_limit):
                    append(op, mx, my)
        elif op == "TRIM":
            if cfg.trim != "three-jump":
                raise ValueError("logical trim incompatible with ordinary export")
            for mx, my in ((2, -2), (-4, 4), (2, -2)):
                if max(abs(mx), abs(my)) > cfg.jump_limit:
                    raise ValueError("trim convention exceeds jump limit")
                append("JUMP", mx, my)
            markers.append(start)
        elif op in ("COLOR_CHANGE", "END"):
            append(op, 0, 0)
        else:
            raise ValueError("unsupported DST command: " + op)
        steps.append(
            dict(
                command=c["id"],
                **(
                    dict(
                        planner="grid-2"
                        if doc["engine_version"]
                        in ("0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0")
                        else "grid-1",
                        source_mm=c["point"],
                        rounded_units=ordinary,
                        adjusted=(a, b) != ordinary,
                    )
                    if positions is not None and op in ("STITCH", "JUMP")
                    else {}
                ),
                first_record=start,
                record_count=len(rows) - start,
                position_units=(x, y),
                error_mm=errors[-1] if c["point"] else None,
            )
        )
    return rows, steps, blocks, errors, markers, bounds


def compile_export(doc, cfg, *, positions=None):
    verify(doc)
    rows, steps, chart, errors, trims, original = normalize(
        doc, cfg, positions=positions
    )
    data = encode(doc["name"], rows)
    decoded = decode(data, cfg.records)
    if decoded["rows"] != rows:
        raise ValueError("binary round-trip mismatch")
    nodes, *_ = read_inputs(
        doc["plans"], SequencingConfig(**doc["settings"]), doc["constraints"]
    )
    if doc["engine_version"] in ("0.8.0", "0.9.0", "0.10.0", "0.11.0", "0.12.0"):
        from .grid_planning import audit_decoded

        audit_decoded(doc, cfg, nodes, decoded, steps)
    density = Counter()
    landings = Counter()
    for c, step in zip(doc["commands"], steps):
        if c["op"] == "STITCH":
            i = step["first_record"]
            a, b = [(x / 10, y / 10) for x, y in decoded["points"][i : i + 2]]
            node = nodes[c["path"]]
            geom = LineString((a, b))
            if (
                not node.guard.covers(geom)
                or (
                    not node.holes.is_empty
                    and geom.relate_pattern(node.holes, "T********")
                )
                or not node.minimum - 1e-8 <= geom.length <= node.maximum + 1e-8
            ):
                raise ValueError("decoded source geometry mismatch")
            landings[b] += 1
            density[(math.floor(b[0] / 0.5), math.floor(b[1] / 0.5))] += 1
    for step in steps:
        if (
            decoded["points"][step["first_record"] + step["record_count"]]
            != step["position_units"]
        ):
            raise ValueError("decoded endpoint mismatch")

    def size(points, scale):
        xs, ys = zip(*points)
        return [(max(xs) - min(xs)) * scale, (max(ys) - min(ys)) * scale]

    stats = dict(
        records=len(rows),
        source_commands=len(steps),
        size_bytes=len(data),
        header_bytes=512,
        original_dimensions_mm=size(original, 1),
        decoded_dimensions_mm=size(decoded["points"], 0.1),
        counts=dict(Counter(r[0] for r in rows)),
        trim_record_starts=trims,
        max_error_mm=max(errors, default=0),
        mean_error_mm=sum(errors) / max(1, len(errors)),
        rms_error_mm=math.sqrt(sum(e * e for e in errors) / max(1, len(errors))),
        endpoint_error_mm=errors[-1] if errors else 0,
        added_penetrations=0,
        decoded_stitch_mm=sum(
            math.hypot(x, y) / 10 for op, x, y in rows if op == "STITCH"
        ),
        decoded_jump_mm=sum(math.hypot(x, y) / 10 for op, x, y in rows if op == "JUMP"),
    )
    quantized_positions = [
        tuple(v / 10 for v in step["position_units"]) for step in steps
    ]
    qdim = size([(0, 0), *quantized_positions], 1)
    stats.update(
        quantized_dimensions_mm=qdim,
        extent_difference_mm=[
            a - b for a, b in zip(qdim, stats["original_dimensions_mm"])
        ],
        quantized_stitch_mm=stats["decoded_stitch_mm"],
        zero_length_stitches=0,
        logical_trims=len(trims),
        unsupported_commands=0,
        peak_landings_per_half_mm_cell=max(density.values(), default=0),
        repeated_landings=sum(v - 1 for v in landings.values()),
        split_jump_extra_records=sum(
            s["record_count"] - 1
            for c, s in zip(doc["commands"], steps)
            if c["op"] == "JUMP"
        ),
        original_stitch_mm=doc["validation"]["original_length_mm"],
    )
    return data, decoded, steps, chart, stats


@contextmanager
def output_directory(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    lock = path / ".stitchai-export.lock"
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError("output directory already in use") from exc
    try:
        yield path
    finally:
        lock.rmdir()


def export(doc, out, cfg=Profile(), validate_only=False):
    with output_directory(out) as destination:
        return write_export(doc, destination, cfg, validate_only)


def write_export(doc, out, cfg, validate_only):
    from .export_views import render

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "export_validation.json"
    if (out / "design.dst").exists() and not marker.exists():
        raise ValueError("destination contains an unrelated DST")
    # Publish the validated binary last. Remove the old binary before processing.
    (out / "design.dst").unlink(missing_ok=True)
    if marker.exists():
        from .stai import read_json

        for name in read_json(marker).get("files", []):
            if name in GENERATED:
                (out / name).unlink(missing_ok=True)
    try:
        with TemporaryDirectory(dir=out) as tmp:
            stage = Path(tmp)
            from .grid_planning import compile_planned

            compiler = (
                compile_planned
                if isinstance(doc, dict)
                and doc.get("engine_version")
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
            data, decoded, steps, chart, stats = compiler(doc, cfg)
            positions = {
                q["command"]: q["position_units"] for q in steps if q.get("planner")
            } or None
            artifacts = {
                "design.stai": doc,
                "source_command_stream.json": doc["commands"],
                "quantized_command_stream.json": steps,
                "normalized_dst_commands.json": normalize(
                    doc, cfg, positions=positions
                )[0],
                "decoded_dst_commands.json": decoded,
                "dst_header.json": decoded["header"],
                "thread_chart.json": chart,
                "export_statistics.json": stats,
                "quantization_statistics.json": {
                    k: v for k, v in stats.items() if "error" in k
                },
                "roundtrip_validation.json": {
                    "passed": True,
                    "compared_records": len(decoded["rows"]),
                },
            }
            for name, value in artifacts.items():
                write = stored if name == "design.stai" else canonical
                (stage / name).write_bytes(write(value))
            with (stage / "thread_chart.csv").open(
                "w", newline="", encoding="utf8"
            ) as f:
                writer = csv.DictWriter(f, fieldnames=list(chart[0]))
                writer.writeheader()
                writer.writerows(chart)
            (stage / "dst_hex_dump.txt").write_text(data[:1024].hex(" "))
            render(stage, doc, decoded, steps, cfg)
            if not validate_only:
                (stage / "design.dst").write_bytes(data)
            hashes = {
                f.name: dict(
                    bytes=f.stat().st_size,
                    sha256=hashlib.sha256(f.read_bytes()).hexdigest(),
                )
                for f in stage.iterdir()
            }
            (stage / "export_manifest.json").write_bytes(
                canonical(
                    dict(
                        design=doc["name"],
                        id=doc["sha256"],
                        schema=doc["version"],
                        engine=doc["engine_version"],
                        profile=asdict(cfg),
                        profile_version="generic-dst-v1",
                        physical_status="unverified",
                        files=hashes,
                        statistics=stats,
                    )
                )
            )
            filenames = [p.name for p in stage.iterdir()]
            report = dict(
                status="validated" if validate_only else "exported",
                files=sorted(filenames),
                physical_status="unverified",
            )
            for name in filenames:
                if name != "design.dst":
                    (stage / name).replace(out / name)
            marker.write_bytes(canonical(report))
            if not validate_only:
                (stage / "design.dst").replace(out / "design.dst")
            return report
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        files = []
        if isinstance(exc, GeometryError):
            (x, y), (X, Y) = exc.points
            left, top = min(x, X) - 1, -max(y, Y) - 1
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left} {top} {abs(x - X) + 2} {abs(y - Y) + 2}">'
                f'<title>Rejected quantized movement, coordinates in mm</title><path d="M{x} {-y}L{X} {-Y}" stroke="red" stroke-width=".06"/></svg>'
            )
            (out / "invalid_movements.svg").write_text(svg)
            files.append("invalid_movements.svg")
        try:
            verify(doc)
            (out / "design.stai").write_bytes(stored(doc))
            files.append("design.stai")
            if cfg.trim == "diagnostic-omit":
                diagnostics = [c for c in doc["commands"] if c["op"] != "TRIM"]
                (out / "diagnostic_commands.json").write_bytes(
                    canonical(
                        {
                            "faithful": False,
                            "commands": diagnostics,
                            "omitted_trim_count": len(doc["commands"])
                            - len(diagnostics),
                        }
                    )
                )
                files.append("diagnostic_commands.json")
        except (ValueError, TypeError, KeyError, OverflowError):
            pass
        report = dict(status="rejected", reason=str(exc), files=files)
        marker.write_bytes(canonical(report))
        return report


GENERATED = set(
    (
        "invalid_movements.svg diagnostic_commands.json design.stai design.dst source_command_stream.json quantized_command_stream.json normalized_dst_commands.json "
        "decoded_dst_commands.json dst_header.json dst_hex_dump.txt thread_chart.json thread_chart.csv export_manifest.json "
        "export_statistics.json roundtrip_validation.json quantization_statistics.json original_geometry.svg original_stitches.svg "
        "quantized_stitches.svg decoded_stitches.svg quantization_overlay.svg quantization_overlay.png quantization_error_heatmap.png "
        "decoded_stitches.png decoded_jump_paths.svg color_blocks.svg hoop_boundary.svg"
    ).split()
)
