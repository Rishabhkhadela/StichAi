"""Single-owner local creative domain. Only an explicit approval can start a handoff."""

import asyncio
import json
import os
import secrets
import subprocess
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import numpy as np
from fastapi import HTTPException, Request, Response
from PIL import Image, ImageFilter, ImageOps
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool
from stitchai_api.config import Design, Problem
from stitchai_api.pipeline import digest, png, validate
from stitchai_engine.segmentation import (
    SegmentationComplexityError,
    SegmentationConfig,
    segment_image,
)

if __package__:
    from . import notebook_import, preliminary, sketch
else:
    import notebook_import
    import preliminary
    import sketch


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True
    )


class Brief(Input):
    name: str = Field(min_length=1, max_length=78)
    mode: Literal["describe", "reference", "direct"] = "describe"
    description: str = Field("", max_length=2000)
    subject: str = Field("", max_length=150)
    composition: str = Field("", max_length=150)
    symmetry: str = Field("", max_length=100)
    background: str = Field("", max_length=100)
    direction: Literal["embroidery", "artistic"] = "embroidery"
    outline: str = Field("", max_length=150)
    preset: str = "Custom"
    category: str = Field("Custom", min_length=1, max_length=50)
    style: str = Field("", max_length=150)
    colors: str = Field("", max_length=150)
    application: str = Field("", max_length=150)
    width_mm: float | None = Field(None, ge=1, le=300)
    height_mm: float | None = Field(None, ge=1, le=300)
    detail: Literal["Bold", "Balanced", "Fine"] = "Balanced"
    constraints: str = Field("", max_length=500)

    @model_validator(mode="after")
    def valid(self):
        if self.preset not in sketch.PRESETS:
            raise ValueError("Unknown preset")
        if self.mode == "describe" and not self.description:
            raise ValueError("Describe your idea")
        return self


Byte = Annotated[int, Field(ge=0, le=255)]
Coord = Annotated[int, Field(ge=0, le=4095)]


class Change(Input):
    minimum_patch: int = Field(0, ge=0, le=512)
    operation: Literal[
        "rotate",
        "crop",
        "scale",
        "palette",
        "clean",
        "outline",
        "threshold",
        "separate",
    ]
    value: int = Field(0, ge=0, le=100)
    swatches: list[Annotated[list[Byte], Field(min_length=3, max_length=3)]] = Field(
        default_factory=list, max_length=9
    )
    selection: list[Annotated[list[Coord], Field(min_length=2, max_length=2)]] = Field(
        default_factory=list, max_length=96
    )


class Generator(Input):
    executable: str
    model: str = Field(min_length=1, max_length=100)
    revision: str = Field(min_length=1, max_length=100)
    timeout: int = Field(180, ge=1, le=900)


class Prompt(Input):
    negative: str = Field("", max_length=300)
    count: int = Field(1, ge=1, le=4)
    reference: str | None = Field(None, pattern="^[a-f0-9]{32}$")
    strength: float = Field(0.55, ge=0.2, le=0.9)
    consent: bool = False
    prompt: str = Field(min_length=1, max_length=2000)
    seed: int | None = Field(None, ge=0, le=2147483647)


class Decision(Input):
    action: Literal["approve", "reject"]
    hash: str = Field(pattern="^[a-f0-9]{64}$")


def migrate(s):
    for query in [
        "CREATE TABLE IF NOT EXISTS creative_schema(version INTEGER PRIMARY KEY)",
        "CREATE TABLE IF NOT EXISTS briefs(id TEXT PRIMARY KEY, brief TEXT, archived INTEGER, created REAL)",
        "CREATE TABLE IF NOT EXISTS concepts(id TEXT PRIMARY KEY, owner TEXT, parent TEXT, hash TEXT, provenance TEXT, created REAL, art BLOB)",
        "CREATE TABLE IF NOT EXISTS decisions(owner TEXT, concept TEXT, hash TEXT, action TEXT, created REAL, assessment TEXT)",
        """CREATE TRIGGER IF NOT EXISTS request_review AFTER INSERT ON concepts BEGIN
        INSERT INTO decisions VALUES(new.owner,new.id,new.hash,'review',new.created,NULL); END""",
        "CREATE TABLE IF NOT EXISTS generations(id TEXT PRIMARY KEY, owner TEXT, request TEXT, state TEXT, error TEXT, created REAL, concept TEXT)",
        "INSERT OR IGNORE INTO creative_schema VALUES(1)",
    ]:
        s.sql(query)
    s.sql(
        "UPDATE generations SET state='interrupted',error='Studio restarted' WHERE state IN ('queued','running','cancelling')"
    )


def one(s, sql, *params):
    rows = s.sql(sql, params)
    if not rows:
        raise HTTPException(404, "Project or revision unavailable")
    return rows[0]


def project(s, p):
    return json.loads(
        one(s, "SELECT brief FROM briefs WHERE id=? AND archived=0", p)["brief"]
    )


def approved(s, p, c, h):
    project(s, p)
    d = one(s, "SELECT * FROM decisions WHERE owner=? ORDER BY rowid DESC LIMIT 1", p)
    if (c, h, "approve") != (d["concept"], d["hash"], d["action"]):
        raise HTTPException(409, "Approve this exact artwork revision first.")
    return d


def check_source(s, c, h):
    # An embroidery project uses its immutable concept id as the project key.
    rows = s.sql("SELECT owner FROM concepts WHERE id=?", (c,))
    if rows:
        approved(s, rows[0]["owner"], c, h)


def source(s, p, c):
    row = one(s, "SELECT * FROM concepts WHERE owner=? AND id=?", p, c)
    if digest(row["art"]) != row["hash"]:
        raise HTTPException(409, "Artwork integrity failure")
    return row


def inspect(data, limits):
    try:
        return validate(data, limits()).image
    except Problem as e:
        raise HTTPException(422, e.code) from e


def save(s, p, data, metadata, limits, parent=None):
    if len(data) > 10485760:
        raise HTTPException(413)
    inspect(data, limits)
    with s.lock:
        used = one(s, "SELECT COALESCE(sum(length(art)),0) AS bytes FROM concepts")[
            "bytes"
        ]
        if (
            used + len(data) > 512 * 1024**2
            or one(s, "SELECT count(*) AS n FROM concepts WHERE owner=?", p)["n"] >= 128
        ):
            raise HTTPException(
                507,
                "Artwork storage limit reached. Back up this workspace and start a new one.",
            )
        project(s, p)
        c = uuid4().hex
        s.sql(
            "INSERT INTO concepts VALUES(?,?,?,?,?,?,?)",
            (c, p, parent, digest(data), json.dumps(metadata), time.time(), data),
        )
        return {"id": c, "hash": digest(data)}


def assessment(data, b, limits):
    im = inspect(data, limits)
    colors = im.getcolors(256)
    box = im.getbbox() or (0, 0, *im.size)
    w, h = box[2] - box[0], box[3] - box[1]
    width = b["width_mm"] or (b["height_mm"] * w / h if b["height_mm"] else 30)
    height = width * h / w
    notes = []
    if b["height_mm"] and abs(height - b["height_mm"]) > 0.1:
        notes.append("Width takes priority. Height follows the artwork proportions.")
    if max(width, height) > 100:
        notes.append("Outside the default 100 mm hoop. Reduce size before export.")
    if not colors or len(colors) > 9:
        notes.append("Many colors. Inspect merged shapes and counters.")
    result = dict(
        pixels=im.size,
        transparent=im.getextrema()[3][0] < 255,
        colors=len(colors) if colors else ">256",
        width_mm=round(width, 4),
        height_mm=round(height, 4),
        notes=notes,
        regions=None,
        holes=None,
        narrow=None,
    )
    sample = im.copy()
    sample.thumbnail((256, 256))
    pixels = [rgb[:3] for rgb in sample.get_flattened_data() if rgb[3] >= 128]

    palette = Counter(pixels)
    result.update(
        palette=["#%02x%02x%02x" % rgb for rgb, _ in palette.most_common(6)],
        hoop_fit=max(width, height) <= 100,
        scan_pixels=im.size,
    )
    # Measure small adjacent color steps on a bounded thumbnail.

    a = np.asarray(sample, dtype=np.int16)
    pairs = steps = 0
    for axis in (0, 1):
        v = np.moveaxis(a, axis, 0)
        visible = (v[:-1, :, 3] >= 128) & (v[1:, :, 3] >= 128)
        delta = np.abs(np.diff(v[:, :, :3], axis=0)).max(axis=2)
        pairs += int(visible.sum())
        steps += int(((delta > 0) & (delta <= 12) & visible).sum())
    result["gradient_fraction"] = round(steps / max(1, pairs), 4)
    if result["gradient_fraction"] > 0.2:
        notes.append(
            "Many gradual color changes. Try fewer flat colors and clearer boundaries."
        )
    if w / width < 3:
        notes.append("Low resolution for this size. Use a higher-resolution original.")
    if im.width * im.height > 262144:
        notes.append(
            "Reduced detail scan. Check counters and small shapes on the original."
        )
        im.thumbnail((512, 512), Image.Resampling.NEAREST)
        result["scan_pixels"] = im.size
        data = png(im)
        w = max(1, round(w * im.width / result["pixels"][0]))
    try:
        seg = segment_image(
            validate(data, limits()),
            SegmentationConfig(max_colors=8, color_merge_delta_e=0, max_regions=128),
        )
        regions = [r for m in seg.color_masks for r in m.regions]
        result.update(
            regions=len(regions),
            holes=sum(r.hole_count for r in regions),
            narrow=sum(min(r.bbox_xywh[2:]) * width / w < 1 for r in regions),
        )
        spans = [min(r.bbox_xywh[2:]) * width / w for r in regions]
        result["min_component_mm"] = round(min(spans), 3) if spans else None
        result["small_components"] = sum(
            max(r.bbox_xywh[2:]) * width / w < 2 for r in regions
        )
        result["complexity"] = (
            "high"
            if len(regions) > 32 or not seg.supported
            else "moderate"
            if len(regions) > 8
            else "low"
        )
        if result["small_components"]:
            notes.append(
                "Isolated regions below 2 mm may disappear. Increase spacing and enlarge small shapes."
            )
        if result["narrow"]:
            notes.append(
                "Enlarge components under 1 mm or increase the design width within the hoop."
            )
        if len(regions) > 32 or not seg.supported or seg.excluded_mask.any():
            notes.append("Complex detail. Review isolated components.")
        if not regions:
            notes.append("No stitchable foreground detected.")
    except (SegmentationComplexityError, ValueError):
        notes.append("Segmentation limited. Simplify the source or review in Studio.")
    return result


def refine(im, q):
    n = q.value
    if q.operation == "separate":
        try:
            return preliminary.separate(im, q.swatches, q.selection, n, q.minimum_patch)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
    if q.operation in ("threshold", "outline"):
        gray = Image.new("L", im.size, 255)
        gray.paste(im.convert("L"), mask=im.getchannel("A"))
        if q.operation == "outline":
            gray = ImageOps.invert(
                ImageOps.expand(gray, 1, fill=255).filter(ImageFilter.FIND_EDGES)
            ).crop((1, 1, im.width + 1, im.height + 1))
        out = gray.point(lambda x: 255 if x > 255 * n / 100 else 0).convert("RGBA")
        if q.operation == "threshold":
            out.putalpha(im.getchannel("A"))
        return out
    if q.operation == "rotate":
        return im.transpose(Image.Transpose.ROTATE_270)
    if q.operation == "clean":
        white = im.convert("RGB").convert("L").point(lambda x: 0 if x >= 245 else 255)
        im.paste((0, 0, 0, 0), mask=white.point(lambda x: 255 - x))
        return im
    if q.operation == "palette" and 2 <= n <= 16:
        rgb = im.convert("RGB").quantize(n, dither=Image.Dither.NONE).convert("RGBA")
        rgb.putalpha(im.getchannel("A"))
        return rgb
    if q.operation == "scale" and n >= 10:
        return im.resize(tuple(max(1, int(v * n / 100)) for v in im.size))
    if q.operation == "crop" and 1 <= n <= 40:
        x, y = [int(v * n / 100) for v in im.size]
        return im.crop((x, y, im.width - x, im.height - y))
    raise HTTPException(422, "Use 2–16 colors, 10–100% scale or 1–40% edge crop.")


def provider():
    try:
        raw = os.environ.get("STITCHAI_SKETCH_PROVIDER", "")
        if raw and "endpoint" in json.loads(raw):
            return sketch.Endpoint.model_validate_json(raw)
        cfg = Generator.model_validate_json(
            os.environ.get("STITCHAI_SKETCH_PROVIDER", "")
        )
        path = Path(cfg.executable)
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return cfg
    except (ValueError, OSError, TypeError):
        pass
    return None


def generate(s, key, p, cfg, request, limits):
    def state(status, error=None, c=None):
        s.sql(
            "UPDATE generations SET state=?,error=?,concept=? WHERE id=?",
            (status, error, c, key),
        )

    def stopped():
        if s.stop.is_set():
            state("interrupted", "Studio stopped")
        elif (
            one(s, "SELECT state FROM generations WHERE id=?", key)["state"]
            == "cancelling"
        ):
            state("cancelled")
        else:
            return False
        return True

    try:
        with s.lock:
            if stopped():
                return
            state("running")
        with tempfile.TemporaryDirectory(dir=s.root) as temp:
            path = Path(temp)
            (path / "request.json").write_text(json.dumps(request), encoding="utf8")
            target = path / "output.png"
            with subprocess.Popen(
                [cfg.executable, "request.json", "output.png"],
                cwd=temp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env={
                    k: v
                    for k, v in os.environ.items()
                    if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME")
                },
            ) as proc:
                until = time.monotonic() + cfg.timeout
                try:
                    while proc.poll() is None:
                        if stopped():
                            return
                        if time.monotonic() > until:
                            return state(
                                "failed", "Generation timed out. Try a smaller model."
                            )
                        time.sleep(0.1)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            with s.lock:
                if stopped():
                    return
                if (
                    proc.returncode
                    or target.is_symlink()
                    or target.stat().st_size > 10485760
                ):
                    return state(
                        "failed", "Provider failed. Check the model installation."
                    )
                data = target.read_bytes()
                if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                    raise ValueError
                c = save(s, p, data, dict(kind="provider", job=key, **request), limits)
                state("completed", c=c["id"])
    except Exception:
        state(
            "failed",
            "Provider output unavailable or invalid. Import a reference instead.",
        )


def remote_generate(s, key, p, cfg, request, limits, ref):
    deadline = time.monotonic() + cfg.timeout

    def update(state, code=None, concept=None):
        s.sql(
            "UPDATE generations SET state=?,error=?,concept=COALESCE(?,concept) WHERE id=?",
            (state, code, concept, key),
        )

    def checkpoint():
        if s.stop.is_set():
            raise sketch.Failure("interrupted")
        if (
            one(s, "SELECT state FROM generations WHERE id=?", key)["state"]
            == "cancelling"
        ):
            raise sketch.Failure("cancelled")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise sketch.Failure("timeout")
        return min(5, remaining)

    try:
        with s.lock:
            checkpoint()
            update("running")
        for i in range(request["count"]):
            checkpoint()
            seed = (request["seed"] + i) % (2**31)
            data, settings, metrics = sketch.infer(cfg, request, seed, ref, checkpoint)
            if len(data) > 10485760 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise sketch.Failure("invalid_output")
            im = inspect(data, limits)
            meta = {
                **request,
                "kind": "image-to-image" if ref else "text-to-image",
                "job": key,
                "seed": seed,
                "settings": settings,
                "metrics": metrics,
                "pixels": im.size,
                "index": i + 1,
            }
            if len(json.dumps(meta)) > 65536:
                raise sketch.Failure("invalid_output")
            with s.lock:
                checkpoint()
                c = save(s, p, data, meta, limits, request["reference"])
                update(
                    "completed" if i + 1 == request["count"] else "running",
                    concept=c["id"],
                )
    except Exception as e:
        with s.lock:
            code = str(e) if isinstance(e, sketch.Failure) else "invalid_output"
            if isinstance(e, OSError):
                code = "offline"
            if isinstance(e, HTTPException) and e.status_code == 507:
                code = "storage_limit"
            try:
                checkpoint()
            except sketch.Failure as exc:
                code = str(exc)
            update(code if code in ("interrupted", "cancelled") else "failed", code)


def install(app, s, limits, upload):
    api = "/api/creative"
    cfg = provider()

    @app.get(api)
    def dashboard():
        return dict(
            provider=sketch.discover(cfg),
            presets=list(sketch.PRESETS),
            projects=[
                dict(
                    id=r["id"],
                    archived=r["archived"],
                    created=r["created"],
                    details=json.loads(r["brief"]),
                    sketches=r["sketches"],
                    latest=r["latest"],
                    action=r["action"],
                )
                for r in s.sql("""SELECT b.*,
                  (SELECT COUNT(*) FROM concepts WHERE owner=b.id) AS sketches,
                  (SELECT concept FROM decisions WHERE owner=b.id ORDER BY rowid DESC LIMIT 1) AS latest,
                  (SELECT action FROM decisions WHERE owner=b.id ORDER BY rowid DESC LIMIT 1) AS action
                  FROM briefs b ORDER BY b.rowid DESC""")
            ],
        )

    def create(b):
        p = uuid4().hex
        s.sql("INSERT INTO briefs VALUES(?,?,0,?)", (p, json.dumps(b), time.time()))
        return {"id": p}

    @app.post(api)
    def new(b: Brief):
        return create(b.model_dump())

    @app.get(api + "/{p}")
    def gallery(p: str):
        with s.lock:
            return dict(
                brief=project(s, p),
                concepts=s.sql(
                    "SELECT id,parent,hash,provenance,created FROM concepts WHERE owner=? ORDER BY rowid DESC",
                    (p,),
                ),
                decisions=s.sql(
                    "SELECT * FROM decisions WHERE owner=? ORDER BY rowid DESC", (p,)
                ),
                generation=s.sql(
                    "SELECT * FROM generations WHERE owner=? ORDER BY rowid DESC LIMIT 1",
                    (p,),
                ),
            )

    @app.post(api + "/{p}/manage/{action}")
    def manage(
        p: str,
        action: Literal["rename", "duplicate", "archive", "restore"],
        name: str = "",
    ):
        with s.lock:
            if action in ("archive", "restore"):
                one(s, "SELECT id FROM briefs WHERE id=?", p)
                s.sql(
                    "UPDATE briefs SET archived=? WHERE id=?",
                    (int(action == "archive"), p),
                )
            else:
                b = project(s, p)
                if not 1 <= len(name.strip()) <= 78:
                    raise HTTPException(422, "Enter a valid project name.")
                b["name"] = name.strip()
                if action == "duplicate":
                    copy = create(b)
                    for row in s.sql(
                        "SELECT id FROM concepts WHERE owner=? ORDER BY rowid", (p,)
                    ):
                        src = source(s, p, row["id"])
                        save(
                            s,
                            copy["id"],
                            src["art"],
                            dict(kind="copy", original=row["id"]),
                            limits,
                        )
                    return copy
                s.sql("UPDATE briefs SET brief=? WHERE id=?", (json.dumps(b), p))
            return {"id": p}

    @app.post(api + "/{p}/notebook")
    async def notebook(p: str, request: Request):
        if upload.locked():
            raise HTTPException(429)
        async with upload, asyncio.timeout(60):
            buf = bytearray()
            async for part in request.stream():
                if len(buf) + len(part) > notebook_import.LIMIT:
                    raise HTTPException(413, "Result ZIP exceeds 16 MiB.")
                buf.extend(part)
            if digest(buf) == preliminary.ARCHIVE:
                data, meta = preliminary.unpack(bytes(buf))
                item = await run_in_threadpool(save, s, p, data, meta, limits)
                return {"ids": [item["id"]], "sha256": preliminary.ARCHIVE}
            return await run_in_threadpool(
                notebook_import.import_batch, s, p, bytes(buf)
            )

    @app.post(api + "/{p}/art/{c}/restore")
    def restore(p: str, c: str):
        original = source(s, p, c)
        return save(
            s,
            p,
            original["art"],
            dict(kind="Restored copy", original=original["hash"]),
            limits,
            c,
        )

    @app.post(api + "/{p}/art")
    async def art(p: str, request: Request):
        if upload.locked():
            raise HTTPException(429)
        async with upload, asyncio.timeout(30):
            buf = bytearray()
            async for part in request.stream():
                if len(buf) + len(part) > 10485760:
                    raise HTTPException(413)
                buf.extend(part)
            return await run_in_threadpool(
                save, s, p, bytes(buf), dict(kind="import"), limits
            )

    @app.get(api + "/{p}/art/{c}")
    def image(p: str, c: str):
        data = source(s, p, c)["art"]
        return Response(
            data,
            media_type="image/png" if data.startswith(b"\x89PNG") else "image/jpeg",
        )

    @app.get(api + "/{p}/art/{c}/assessment")
    def preview(p: str, c: str):
        return assessment(source(s, p, c)["art"], project(s, p), limits)

    @app.get(api + "/{p}/generation/{key}")
    def job(p: str, key: str):
        project(s, p)
        return one(s, "SELECT * FROM generations WHERE id=? AND owner=?", key, p)

    @app.post(api + "/{p}/art/{c}/revise")
    def revision(p: str, c: str, q: Change):
        original = source(s, p, c)
        data = png(refine(inspect(original["art"], limits), q))
        return save(
            s,
            p,
            data,
            dict(
                kind="edit",
                original=original["hash"],
                **q.model_dump(
                    exclude={"swatches", "selection", "minimum_patch"}
                    if q.operation != "separate"
                    else set()
                ),
            ),
            limits,
            c,
        )

    @app.post(api + "/{p}/art/{c}/decide")
    def decide(p: str, c: str, q: Decision):
        with s.lock:
            b = project(s, p)
            row = source(s, p, c)
            if q.hash != row["hash"]:
                raise HTTPException(409, "Artwork changed")
            report = (
                assessment(row["art"], b, limits) if q.action == "approve" else None
            )
            s.sql(
                "INSERT INTO decisions VALUES(?,?,?,?,?,?)",
                (p, c, q.hash, q.action, time.time(), json.dumps(report)),
            )
            return report

    @app.post(api + "/{p}/art/{c}/digitize")
    def digitize(p: str, c: str):
        with s.lock:
            row = source(s, p, c)
            d = approved(s, p, c, row["hash"])
            width = json.loads(d["assessment"])["width_mm"]
            if not 1 <= width <= 300:
                raise HTTPException(422, "Choose a width between 1 and 300 mm.")
            return s.enqueue(
                project(s, p)["name"],
                row["art"],
                Design(width_mm=width),
                c,
                approved_art=True,
            )

    @app.post(api + "/{p}/generate")
    def start(p: str, q: Prompt):
        if not cfg:
            raise HTTPException(
                503, "No local sketch model configured. Import reference artwork."
            )
        b = project(s, p)
        info = sketch.discover(cfg)
        if q.negative and not info.get("negative"):
            raise HTTPException(
                422, "Negative prompts are unavailable with this model."
            )
        if info["remote"] and not q.consent:
            raise HTTPException(409, "Confirm external processing first.")
        if q.count > info["max_concepts"] or (q.reference and not info["reference"]):
            raise HTTPException(422, "Requested capability unavailable.")
        if info["status"] not in ("ready", "unverified", "busy"):
            raise HTTPException(
                503, "Provider offline or model unavailable. Check settings and retry."
            )
        ref = None
        if q.reference:
            ref = source(s, p, q.reference)["art"]
            image = inspect(ref, limits)
            if image.width * image.height > 8_000_000:
                raise HTTPException(
                    422, "Reduce the reference to 8 megapixels or less."
                )
        with s.lock:
            if s.sql(
                "SELECT id FROM generations WHERE state IN ('queued','running','cancelling')"
            ):
                raise HTTPException(429, "Finish or cancel the active sketch first.")
            if (
                one(s, "SELECT count(*) AS n FROM generations WHERE owner=?", p)["n"]
                >= 256
            ):
                raise HTTPException(
                    507, "Generation history full. Start another project."
                )
            request = dict(
                **q.model_dump(),
                brief=b,
                expanded=sketch.expand(b, q.prompt),
                reference_hash=digest(ref) if ref else None,
                model=cfg.model,
                revision=cfg.revision,
                references=[],
                guidance="Clear silhouette and outlines, open counters, separated colors, controlled detail and minimal texture.",
            )
            if info["status"] == "busy":
                raise HTTPException(429, "Provider busy. Retry shortly.")
            endpoint = isinstance(cfg, sketch.Endpoint)
            if endpoint and request["seed"] is None:
                request["seed"] = secrets.randbits(31)
            k = uuid4().hex
            s.sql(
                "INSERT INTO generations VALUES(?,?,?,'queued',NULL,?,NULL)",
                (k, p, json.dumps(request), time.time()),
            )
            s.generator = threading.Thread(
                target=remote_generate if endpoint else generate,
                args=(s, k, p, cfg, request, limits) + ((ref,) if endpoint else ()),
                daemon=True,
            )
            s.generator.start()
            return {"id": k}

    @app.post(api + "/{p}/cancel/{k}")
    def cancel(p: str, k: str):
        return one(
            s,
            "UPDATE generations SET state='cancelling' WHERE owner=? AND id=? AND state IN ('queued','running') RETURNING id",
            p,
            k,
        )
