"""Single-owner local creative domain. Only an explicit approval can start a handoff."""

import asyncio
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException, Request, Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool
from stitchai_api.config import Design, Problem
from stitchai_api.pipeline import digest, png, validate
from stitchai_engine.segmentation import (
    SegmentationComplexityError,
    SegmentationConfig,
    segment_image,
)


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True
    )


class Brief(Input):
    name: str = Field(min_length=1, max_length=78)
    mode: Literal["describe", "reference", "direct"] = "describe"
    description: str = Field("", max_length=2000)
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
        if self.mode == "describe" and not self.description:
            raise ValueError("Describe your idea")
        return self


class Change(Input):
    operation: Literal["rotate", "crop", "scale", "palette", "clean"]
    value: int = Field(0, ge=0, le=100)


class Generator(Input):
    executable: str
    model: str = Field(min_length=1, max_length=100)
    revision: str = Field(min_length=1, max_length=100)
    timeout: int = Field(180, ge=1, le=900)


class Prompt(Input):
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
    inspect(data, limits)
    with s.lock:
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
    if im.width * im.height > 262144:
        notes.append(
            "Detail scan exceeds the preview limit. Review segmentation in Studio."
        )
        return result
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
        if result["narrow"]:
            notes.append("Components under 1 mm may lose detail.")
        if len(regions) > 32 or not seg.supported or seg.excluded_mask.any():
            notes.append("Complex detail. Review isolated components.")
        if not regions:
            notes.append("No stitchable foreground detected.")
    except (SegmentationComplexityError, ValueError):
        notes.append("Segmentation limited. Simplify the source or review in Studio.")
    return result


def refine(im, q):
    n = q.value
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
        cfg = Generator.model_validate_json(
            os.environ.get("STITCHAI_SKETCH_PROVIDER", "")
        )
        path = Path(cfg.executable)
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return cfg
    except (ValueError, OSError):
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


def install(app, s, limits, upload):
    api = "/api/creative"
    cfg = provider()

    @app.get(api)
    def dashboard():
        return dict(
            provider=cfg.model_dump(exclude={"executable"}) if cfg else None,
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

    @app.post(api + "/{p}/art/{c}/revise")
    def revision(p: str, c: str, q: Change):
        original = source(s, p, c)
        data = png(refine(inspect(original["art"], limits), q))
        return save(
            s,
            p,
            data,
            dict(kind="edit", original=original["hash"], **q.model_dump()),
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
        with s.lock:
            if s.sql(
                "SELECT id FROM generations WHERE state IN ('queued','running','cancelling')"
            ):
                raise HTTPException(429, "Finish or cancel the active sketch first.")
            request = dict(
                **q.model_dump(),
                brief=project(s, p),
                model=cfg.model,
                revision=cfg.revision,
                references=[],
                guidance="Clear silhouette and outlines, open counters, separated colors, controlled detail and minimal texture.",
            )
            k = uuid4().hex
            s.sql(
                "INSERT INTO generations VALUES(?,?,?,'queued',NULL,?,NULL)",
                (k, p, json.dumps(request), time.time()),
            )
            s.generator = threading.Thread(
                target=generate, args=(s, k, p, cfg, request, limits), daemon=True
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
