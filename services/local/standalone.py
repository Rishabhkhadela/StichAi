"""Loopback-only Studio. No production app imports this entry point."""

import asyncio
import base64
import json
import multiprocessing as mp
import os
import secrets
import shutil
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from stitchai_api.config import ENGINE, Design, Problem, Settings
from stitchai_api.pipeline import digest, png, process, validate
from stitchai_engine.palette_review import analyze

STATIC = Path(__file__).resolve().parents[2] / "apps/local"
ASSETS = {
    "index.html": "text/html",
    "studio.js": "text/javascript",
    "playback.js": "text/javascript",
    "style.css": "text/css",
}
PUBLIC = {
    "technical.png",
    "realistic.png",
    "processed.png",
    "segmented.png",
    "normalized.png",
    "simulation_scene.json",
    "validation.json",
    "design.stai",
    "design.dst",
    "configuration.json",
    "thread_chart.csv",
    "roundtrip.json",
    "quantization.json",
}


def limits():
    # Do not inherit credentials, storage providers or settings from the SaaS host.
    return Settings.model_validate(
        {k: f.get_default() for k, f in Settings.model_fields.items()}
    )


def protect(root, name):
    p = root / name
    if (
        not name
        or name in {".", ".."}
        or any(c in name for c in (":", "/", "\\", "\0"))
        or name.endswith((" ", "."))
        or Path(name).name != name
        or p.is_symlink()
        or p.resolve().parent != root.resolve()
    ):
        raise ValueError("Invalid workspace entry")
    return p


def convert(root, key, settings, channel, cancel):
    try:
        if os.name == "posix":
            import resource

            if hasattr(resource, "RLIMIT_AS") and os.uname().sysname == "Linux":
                resource.setrlimit(resource.RLIMIT_AS, (805306368, 805306368))
            resource.setrlimit(resource.RLIMIT_CPU, (165, 170))

        def stage(s):
            if cancel.is_set():
                raise InterruptedError
            channel.send(("stage", s))

        start = time.monotonic()
        data = protect(root, key + ".src").read_bytes()
        report, files = process(
            data, Design.model_validate_json(settings), limits(), stage
        )
        if (report["machine"] == "EXPORTED") != ("design.dst" in files):
            raise ValueError("machine status mismatch")
        tmp = protect(root, key + ".part")
        tmp.mkdir()
        manifest = {}
        for name, b in files.items():
            if name in PUBLIC:
                protect(tmp, name).write_bytes(b)
                manifest[name] = digest(b)
        if cancel.is_set():
            raise InterruptedError
        channel.send(
            (
                "ready",
                json.dumps(
                    dict(
                        files=manifest,
                        quality=report["quality"],
                        machine=report["machine"],
                        seconds=time.monotonic() - start,
                    )
                ),
            )
        )
    except (InterruptedError, MemoryError, Problem) as e:
        channel.send(("error", getattr(e, "code", type(e).__name__)))
    except Exception:
        channel.send(("error", "CONVERSION_ERROR"))
    finally:
        channel.close()


class Store:
    def __init__(self, root, timeout=180, pending=2):
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = root.resolve()
        self.db = protect(self.root, "studio.sqlite3")
        self.lock = threading.RLock()
        if (
            self.db.exists()
            and self.sql("PRAGMA quick_check(1)")[0]["quick_check"] != "ok"
        ):
            raise sqlite3.DatabaseError("Workspace integrity check failed")
        self.timeout = timeout
        self.pending = pending
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.consume, daemon=True)
        self.sql("""CREATE TABLE IF NOT EXISTS jobs(
        id TEXT PRIMARY KEY, project TEXT, name TEXT, created REAL, config TEXT, hash TEXT,
        engine TEXT, status TEXT, stage TEXT, result TEXT, retry_of TEXT)""")

    def sql(self, statement, params=()):
        with self.lock, closing(sqlite3.connect(self.db)) as db, db:
            db.row_factory = sqlite3.Row
            return [dict(x) for x in db.execute(statement, params)]

    def get(self, key):
        rows = self.sql("SELECT * FROM jobs WHERE id=?", (key,))
        if not rows:
            raise HTTPException(404)
        return rows[0]

    def recover(self):
        for row in self.sql(
            "SELECT * FROM jobs WHERE status IN ('running','cancelling','queued')"
        ):
            k = row["id"]
            if row["status"] == "queued" and row["engine"] == ENGINE:
                continue
            for suffix in (".part", ".out"):
                p = protect(self.root, k + suffix)
                if p.exists():
                    shutil.rmtree(p)
            self.sql(
                "UPDATE jobs SET status='failed', stage='INTERRUPTED' WHERE id=?", (k,)
            )

    def enqueue(self, name, data, config, project=None, retry=None):
        with self.lock:
            if (
                len(self.sql("SELECT id FROM jobs WHERE status='queued'"))
                >= self.pending
            ):
                raise HTTPException(429, "Queue full")
            if project:
                prior = self.sql("SELECT name FROM jobs WHERE project=?", (project,))
                if not prior:
                    raise HTTPException(404)
                name = prior[0]["name"]
            try:
                validate(data, limits())
            except Problem as e:
                raise HTTPException(e.status, e.code) from e
            if shutil.disk_usage(self.root).free < 300 * 1024**2:
                raise HTTPException(507)
            key = uuid4().hex
            with protect(self.root, key + ".src").open("xb") as stream:
                stream.write(data)
            self.sql(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?,'queued','waiting',NULL,?)",
                (
                    key,
                    project or uuid4().hex,
                    name,
                    time.time(),
                    config.model_dump_json(),
                    digest(data),
                    ENGINE,
                    retry,
                ),
            )
            return self.get(key)

    def cancel(self, key):
        with self.lock:
            row = self.get(key)
            if row["status"] not in ("queued", "running"):
                raise HTTPException(409)
            state = "cancelled" if row["status"] == "queued" else "cancelling"
            self.sql(
                "UPDATE jobs SET status=?, stage=? WHERE id=?", (state, state, key)
            )
            return self.get(key)

    def consume(self):
        while not self.stop.wait(0.15):
            rows = self.sql(
                "UPDATE jobs SET status='running' WHERE id=(SELECT id FROM jobs WHERE status='queued' ORDER BY rowid LIMIT 1) RETURNING *"
            )
            if not rows:
                continue
            job = rows[0]
            try:
                self.run(job)
            except Exception:
                self.sql(
                    "UPDATE jobs SET status='failed',stage='WORKER_INTERRUPTED' WHERE id=? AND status!='done'",
                    (job["id"],),
                )

    def run(self, job):
        key = job["id"]
        if digest(protect(self.root, key + ".src").read_bytes()) != job["hash"]:
            raise ValueError
        ctx = mp.get_context("spawn")
        rx, tx = ctx.Pipe(False)
        cancel = ctx.Event()
        worker = ctx.Process(
            target=convert,
            args=(self.root, key, job["config"], tx, cancel),
            daemon=True,
        )
        try:
            worker.start()
        except BaseException:
            rx.close()
            raise
        finally:
            tx.close()
        deadline = time.monotonic() + self.timeout
        result = None
        reason = "WORKER_INTERRUPTED"
        try:
            while worker.is_alive() or rx.poll():
                if (
                    self.stop.is_set()
                    or self.get(key)["status"] == "cancelling"
                    or time.monotonic() > deadline
                ):
                    reason = "INTERRUPTED" if self.stop.is_set() else "TIMEOUT"
                    cancel.set()
                    break
                if rx.poll(0.1):
                    try:
                        kind, value = rx.recv()
                    except EOFError:
                        break
                    if kind == "stage":
                        self.sql(
                            "UPDATE jobs SET stage=? WHERE id=? AND status='running'",
                            (value, key),
                        )
                    elif kind == "ready":
                        result = value
                    else:
                        reason = value
        finally:
            rx.close()
            worker.join(1)
            if worker.is_alive():
                worker.kill()
                worker.join()
            exit_code = worker.exitcode
            worker.close()
        tmp = protect(self.root, key + ".part")
        with self.lock:
            cancelled = self.get(key)["status"] == "cancelling"
            if result and exit_code == 0 and not cancelled and not cancel.is_set():
                tmp.rename(protect(self.root, key + ".out"))
                self.sql(
                    "UPDATE jobs SET result=?,status='done',stage='complete' WHERE id=? AND status='running'",
                    (result, key),
                )
            else:
                if tmp.exists():
                    shutil.rmtree(tmp)
                self.sql(
                    "UPDATE jobs SET status=?,stage=? WHERE id=?",
                    (
                        "cancelled" if cancelled else "failed",
                        "cancelled" if cancelled else reason,
                        key,
                    ),
                )

    def read(self, key, name):
        row = self.get(key)
        if name == "source":
            b = protect(self.root, key + ".src").read_bytes()
            h = row["hash"]
        else:
            if row["status"] != "done" or name not in PUBLIC:
                raise HTTPException(404)
            info = json.loads(row["result"])
            if name not in info["files"] or (
                name == "design.dst" and info["machine"] != "EXPORTED"
            ):
                raise HTTPException(404)
            b = protect(protect(self.root, key + ".out"), name).read_bytes()
            h = info["files"][name]
        if digest(b) != h:
            raise HTTPException(409, "Artifact integrity failure")
        return b


class Submission(BaseModel):
    name: str = Field(min_length=1, max_length=90)
    project: UUID | None = None
    config: Design


def create_local(store, token, port, shutdown=lambda: None):
    host = f"127.0.0.1:{port}"

    @asynccontextmanager
    async def lifespan(app):
        store.recover()
        store.thread.start()
        try:
            yield
        finally:
            store.stop.set()
            store.thread.join(6)

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    upload = asyncio.Lock()

    @app.middleware("http")
    async def guard(req, call):
        h = req.headers
        if (
            req.client.host != "127.0.0.1"
            or h.getlist("host") != [host]
            or h.getlist("origin") not in ([], ["http://" + host])
            or h.get("sec-fetch-site", "none") not in ("same-origin", "none")
        ):
            return Response(status_code=403)
        if req.url.path not in [
            "/",
            *("/" + k for k in ASSETS),
        ] and not secrets.compare_digest(
            h.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            return Response(status_code=401)
        res = await call(req)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'",
            }
        )
        return res

    @app.get("/")
    def index():
        return Response((STATIC / "index.html").read_bytes(), media_type="text/html")

    @app.get("/api/jobs")
    def jobs():
        return store.sql("SELECT * FROM jobs ORDER BY rowid DESC")

    @app.post("/api/jobs")
    async def submit(req: Request):
        if upload.locked():
            raise HTTPException(429)
        async with upload:
            if len(req.headers.get("x-design", "")) > 4096:
                raise HTTPException(400)
            try:
                meta = Submission.model_validate_json(req.headers["x-design"])
            except (KeyError, ValueError):
                raise HTTPException(422, "Invalid design settings")
            data = bytearray()
            async with asyncio.timeout(30):
                async for b in req.stream():
                    if len(data) + len(b) > 10485760:
                        raise HTTPException(413)
                    data.extend(b)
            return await run_in_threadpool(
                store.enqueue,
                meta.name,
                bytes(data),
                meta.config,
                meta.project.hex if meta.project else None,
            )

    @app.post("/api/jobs/{key}/cancel")
    def cancel(key: UUID):
        return store.cancel(key.hex)

    @app.post("/api/jobs/{key}/retry")
    def retry(key: UUID):
        row = store.get(key.hex)
        if row["status"] not in ("cancelled", "failed") or row["engine"] != ENGINE:
            raise HTTPException(409)
        return store.enqueue(
            row["name"],
            store.read(key.hex, "source"),
            Design.model_validate_json(row["config"]),
            row["project"],
            key.hex,
        )

    def palette_data(key):
        row = store.get(key)
        if row["status"] not in ("failed", "done"):
            raise HTTPException(409)
        config = Design.model_validate_json(row["config"])
        src = validate(store.read(key, "source"), limits())
        try:
            choices = analyze(src.image, config.max_colors, config.merge_delta)
        except (ValueError, RuntimeError, Problem) as e:
            raise HTTPException(
                422, "Preview requires a small logo and 2 to 8 colors"
            ) from e
        for entry in choices:
            entry["preview"] = base64.b64encode(png(entry["preview"])).decode("ascii")
        return choices

    @app.get("/api/jobs/{key}/palettes")
    async def palettes(key: UUID):
        if upload.locked():
            raise HTTPException(429)
        async with upload:
            return await run_in_threadpool(palette_data, key.hex)

    @app.get("/api/jobs/{key}/{name}")
    def read(key: UUID, name: str):
        try:
            data = store.read(key.hex, name)
        except (ValueError, KeyError, OSError, TypeError) as exc:
            raise HTTPException(409, "Missing or corrupt local artifact") from exc
        return Response(
            data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": "attachment"},
        )

    @app.post("/api/stop")
    def stop():
        shutdown()
        return {"stopping": True}

    @app.get("/{name}")
    def asset(name: str):
        if name not in ASSETS:
            raise HTTPException(404)
        return Response((STATIC / name).read_bytes(), media_type=ASSETS[name])

    return app
