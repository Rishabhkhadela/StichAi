"""Pure engine integration. Only the caller publishes results."""

import csv
import math
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image
from shapely.geometry import MultiPolygon, Polygon
from stitchai_engine.image import load_image
from stitchai_engine.layered import plan, profile
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.models import PreprocessConfig
from stitchai_engine.satin_cli import _raster_skeleton, _source_region
from stitchai_engine.satin_generation import generate_satin_for_region
from stitchai_engine.satin_models import SatinStitchConfig
from stitchai_engine.segmentation import (
    SegmentationComplexityError,
    SegmentationConfig,
    segment_image,
)
from stitchai_engine.simulation import load_scene
from stitchai_engine.simulation_cli import viewer
from stitchai_engine.simulation_render import render
from stitchai_engine.stai import canonical, make_document, parse, verify
from stitchai_engine.stitch_generation import StitchComplexityError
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


def machine(doc, c, s, files):
    try:
        data, decoded, steps, chart, stats = compile_export(
            doc, Profile(width=c.hoop_width, height=c.hoop_height, records=s.records)
        )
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


def process(data, c, s, stage=lambda *args: None, *, export=True):
    limit(c.size <= s.preview)
    try:
        return _process(data, c, s, stage, export)
    except (
        SegmentationComplexityError,
        VectorizationComplexityError,
        StitchComplexityError,
    ) as exc:
        raise Problem("RESOURCE_LIMIT_EXCEEDED", 413) from exc


def _process(data, c, s, stage, export):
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
    tick("segmenting", files["normalized.png"])
    seg = segment_image(
        pre,
        SegmentationConfig(
            max_colors=c.max_colors,
            color_merge_delta_e=c.merge_delta,
            max_regions=s.regions,
            max_pixels=s.max_pixels,
        ),
    )
    if not seg.supported or seg.excluded_mask.any() or not seg.color_masks:
        raise Problem("UNSUPPORTED_GEOMETRY")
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
            max_regions=s.regions,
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
    choices = []
    for r in v.regions:
        parts = [
            Polygon(p.exterior_mm, p.interior_rings_mm) for p in r.geometry.components
        ]
        g = parts[0] if len(parts) == 1 else MultiPolygon(parts)
        limit(g.bounds[3] - g.bounds[1] <= 500)
        shapes.append(g)
        kind, why = choose(g, c)
        choices.append(dict(region=r.source_region_id, strategy=kind, reason=why))
    tick("generating_stitches_underlay_compensation", canonical(choices))
    plans = []
    for i, (r, g, choice) in enumerate(zip(v.regions, shapes, choices)):
        satin = None
        kind = choice["strategy"]
        if kind == "satin":
            graph, widths, _ = _raster_skeleton(
                _source_region(seg, r.source_region_id), v.coordinate_transform
            )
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
        p = plan(
            g,
            kind,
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
            neighbors=shapes[:i] + shapes[i + 1 :],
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
    tick("sequencing", canonical(plans))
    doc = make_document(
        "logo",
        plans,
        settings=dict(optimized=c.optimized, max_commands=s.events),
        threads=colors,
        artwork=dict(reference="source", sha256=digest(data)),
    )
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
            machine(doc, c, s, files)
            if quality == "SUPPORTED"
            else ("REJECTED", "EXPORT_NOT_ELIGIBLE")
        )
    files["export_validation.json"] = canonical(
        dict(status=status.lower(), reason=reason)
    )
    tick("rendering", files.get("design.dst", files["export_validation.json"]))
    with TemporaryDirectory() as tmp:
        limit(len(native) <= s.temp_bytes)
        path = Path(tmp) / "design.stai"
        path.write_bytes(native)
        scene = load_scene(stai=path, limit=s.events)
    scene["export_status"] = status.lower()
    if reason:
        scene["warnings"].append(reason)
    scene["engine_version"] = ENGINE
    files["simulation_scene.json"] = canonical(scene)
    limit(len(files["simulation_scene.json"]) <= s.artifact_bytes)
    files["simulator.html"] = viewer(scene).encode()
    for name, kind, fabric in [
        ("technical", "technical", c.fabric),
        ("realistic", "realistic", c.fabric),
        ("transparent", "realistic", "transparent"),
    ]:
        files[name + ".png"] = png(render(scene, kind, size=c.size, fabric=fabric))
    files["technical.svg"] = render(scene, "technical", size=c.size, svg=True)
    tick("publishing", files["simulation_scene.json"])
    report = dict(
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
