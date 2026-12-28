"""Loopback-only Studio. No production app imports this entry point."""

import asyncio
import base64
import json
import multiprocessing as mp
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)
from starlette.concurrency import run_in_threadpool
from stitchai_api import editing
from stitchai_api.config import ENGINE, Design, Problem, Settings
from stitchai_api.pipeline import digest, png, process, validate
from stitchai_engine.object_conversion import revise
from stitchai_engine.object_graph import GraphError, ObjectGraph
from stitchai_engine.palette_review import analyze
from stitchai_engine.readings import Shelf
from stitchai_engine.stai import canonical, parse

if __package__:
    from . import creative
    from . import studio_runtime as runtime
else:
    import creative
    import studio_runtime as runtime

STATIC = Path(__file__).resolve().parents[2] / "apps/local"
ASSETS = {
    "creative.html": "text/html",
    "creative.js": "text/javascript",
    "creative.css": "text/css",
    "workflow.js": "text/javascript",
    "index.html": "text/html",
    "areas.js": "text/javascript",
    "editor.js": "text/javascript",
    "review.js": "text/javascript",
    "studio.js": "text/javascript",
    "playback.js": "text/javascript",
    "style.css": "text/css",
}
PUBLIC = {
    "editing.json",
    "technical.png",
    "realistic.png",
    "processed.png",
    "segmented.png",
    "direction.png",
    "look.png",
    "normalized.png",
    "simulation_scene.json",
    "validation.json",
    "design.stai",
    "design.dst",
    "object_graph.json",
    "source_audit.json",
    "review.json",
    "configuration.json",
    "thread_chart.csv",
    "roundtrip.json",
    "quantization.json",
}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    strategy: Literal["auto", "running", "tatami", "satin"]
    thread: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")
    tatami_angle: float | None = Field(None, ge=0, lt=180)
    running_length: float | None = Field(None, ge=0.5, le=4)
    satin_spacing: float | None = Field(None, ge=0.3, le=0.8)
    foundation: Literal["NONE", "EDGE_WALK", "CENTER_WALK", "TATAMI", "ZIGZAG"] = "NONE"

    @model_validator(mode="after")
    def compatible(self):
        for kind, key in (
            ("satin", "satin_spacing"),
            ("running", "running_length"),
            ("tatami", "tatami_angle"),
        ):
            if self.strategy != kind and getattr(self, key) is not None:
                raise ValueError("Choose a matching stitch type first")
        if self.foundation != "NONE" and self.foundation not in {
            "satin": ["CENTER_WALK", "EDGE_WALK", "ZIGZAG"],
            "tatami": ["EDGE_WALK", "TATAMI"],
        }.get(self.strategy, []):
            raise ValueError("Incompatible foundation")
        return self


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: str = Field(min_length=1, max_length=160)
    options: Options
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class LocalDesign(Design):
    """Studio settings. The hosted service uses the same ones."""


class ObjectRevision(LocalDesign):
    """A version made by editing objects instead of traced regions."""

    parent: str
    change: dict


class ObjectEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: list[dict] = Field(min_length=1, max_length=200)
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class Proposal(BaseModel):
    """The owner accepts one named change that is visible in the artwork."""

    model_config = ConfigDict(extra="forbid")
    accepted: Literal[True]
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class Candidate(BaseModel):
    """A version to compare. It never replaces the one it comes from."""

    model_config = ConfigDict(extra="forbid")
    mode: Literal["optimized", "production", "visits"]
    profile: Literal["brother-pr1050x-j5", "brother-pr1050x-j8"] = "brother-pr1050x-j5"
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class Places(BaseModel):
    """What the owner says about disputed places. The others stay open."""

    model_config = ConfigDict(extra="forbid")
    answers: dict[str, Literal["artwork", "cloth"]] = Field(
        min_length=1, max_length=100
    )
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: bool
    expected: str = Field(pattern="^[a-f0-9]{64}$")


class Revision(LocalDesign):
    parent: str
    change: dict
    source_palette: dict[str, list[int]]
    overrides: dict[str, Options]


def settings_model(raw):
    saved = json.loads(raw)
    kind = LocalDesign
    if "overrides" in saved:
        kind = Revision
    elif "parent" in saved:
        kind = ObjectRevision
    return kind.model_validate_json(raw)


def _screen(geometry):
    """The page draws Y downward. Native geometry points Y upward."""
    if not geometry:
        return dict(type="Polygon", coordinates=[])

    def turn(v):
        return [v[0], -v[1]] if isinstance(v[0], (int, float)) else list(map(turn, v))

    return dict(type=geometry["type"], coordinates=turn(geometry["coordinates"]))


def object_record(config, report, files):
    """Inspector data for object interpretation, from published bytes only."""
    from collections import Counter

    doc = parse(files["design.stai"])
    graph = json.loads(files["object_graph.json"])
    plans = {p["region"]: p for p in doc["plans"]}
    source = {o["id"]: o for o in graph["objects"]}
    counts = Counter((cmd["region"], cmd["op"]) for cmd in doc["commands"])
    order = []
    for cmd in doc["commands"]:
        if cmd["op"] == "STITCH" and (not order or order[-1] != cmd["color"]):
            order.append(cmd["color"])
    rows = []
    for item in report["regions"]:
        plan = plans.get(item["region"])
        o = source[item["object"]]
        color = "color-" + o["color"]
        geometry = plan["original"] if plan else o["geometry"]
        rows.append(
            dict(
                region=item["region"],
                object=item["object"],
                source_color=color,
                source_rgb=graph["colors"][o["color"]],
                thread=color,
                geometry=_screen(geometry),
                stitches=counts[item["region"], "STITCH"],
                cuts=counts[item["region"], "TRIM"],
                options=None,
                foundation=[],
                angle=item["angle_deg"],
                length=None,
                pitch=o["intent"]["spacing_mm"],
            )
        )
    mm = graph["metrics"]["mm_per_source_pixel"]
    x, y = graph["metrics"]["center_source_px"]
    width, height = graph["source"]["size_px"]
    return dict(
        mode="objects",
        parent=getattr(config, "parent", None),
        change=getattr(config, "change", None),
        planner=report["diagnostics"]["algorithm"],
        engine=report["engine"],
        source=report["source"],
        settings=report["config_hash"],
        native=digest(files["design.stai"]),
        dst=digest(files["design.dst"]) if "design.dst" in files else None,
        quality=report["quality"],
        machine=report["machine"],
        reason=report["reason"],
        threads={f"color-{k}": v for k, v in graph["colors"].items()},
        order=order,
        transform=dict(
            mm_per_pixel=mm,
            source_bounds_px=[0, 0, 2 * x, 2 * y],
            canvas_width_px=width,
            canvas_height_px=height,
        ),
        regions=rows,
        regeneration="full",
        graph=report["interpretation"]["graph_sha256"],
        decisions=report["interpretation"]["decisions"],
        direction=report["interpretation"].get("direction"),
        fabric=graph["metrics"].get("fabric", {}).get("name"),
    )


def editing_record(config, report, files):
    """Build the inspector from published commands and source vectors only."""
    if "object_graph.json" in files:
        return object_record(config, report, files)
    from collections import Counter

    doc = parse(files["design.stai"])
    v = json.loads(files["vectors.json"])
    counts = Counter((cmd["region"], cmd["op"]) for cmd in doc["commands"])
    order = []
    for cmd in doc["commands"]:
        if cmd["op"] == "STITCH" and (not order or order[-1] != cmd["color"]):
            order.append(cmd["color"])
    rows = []
    for plan, src, choice in zip(
        doc["plans"], v["regions"], report["regions"], strict=True
    ):
        key = plan["region"]
        if key != choice["region"] or key != src["source_region_id"]:
            raise ValueError("Stale vector index")
        override = getattr(config, "overrides", {}).get(key)
        rows.append(
            dict(
                region=key,
                source_color=src["color_id"],
                source_rgb=getattr(config, "source_palette", doc["threads"])[
                    src["color_id"]
                ],
                thread=plan["color"],
                geometry=plan["original"],
                stitches=counts[key, "STITCH"],
                cuts=counts[key, "TRIM"],
                options=override.model_dump() if override else None,
                foundation=[
                    layer["strategy"]
                    for layer in plan["layers"]
                    if layer["role"] == "UNDERLAY"
                ],
                angle=plan["profile"]["top_angle"],
                length=plan["profile"]["length"],
                pitch=(
                    override.satin_spacing
                    if override and override.satin_spacing
                    else config.satin_spacing
                ),
            )
        )
    return dict(
        parent=getattr(config, "parent", None),
        change=getattr(config, "change", None),
        planner=report["diagnostics"]["algorithm"],
        engine=report["engine"],
        source=report["source"],
        settings=report["config_hash"],
        native=digest(files["design.stai"]),
        dst=digest(files["design.dst"]) if "design.dst" in files else None,
        quality=report["quality"],
        machine=report["machine"],
        reason=report["reason"],
        threads=doc["threads"],
        order=order,
        transform=v["coordinate_transform"],
        regions=rows,
        regeneration="full",
    )


def limits():
    # Do not inherit credentials, storage providers or settings from the SaaS host.
    return Settings.model_validate(
        {k: f.get_default() for k, f in Settings.model_fields.items()}
        | dict(compact_regions=True)
    )


def sharing_retry(operation, *args):
    """Allow short scanner/indexer locks. Fail closed for permanent ACL errors."""
    for delay in (0.025, 0.05, 0.1, 0.2, None):
        try:
            return operation(*args)
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (32, 33) or delay is None:
                raise
            time.sleep(delay)


def protect(root, name):
    p = root / name
    if (
        not name
        or name in {".", ".."}
        or re.fullmatch(
            r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]",
            name.partition(".")[0].rstrip(),
            re.I,
        )
        or any(ord(c) < 32 or c in '<>"|?*' for c in name)
        or getattr(p, "is_junction", lambda: False)()
        or any(c in name for c in (":", "/", "\\", "\0"))
        or name.endswith((" ", "."))
        or Path(name).name != name
        or p.is_symlink()
        or p.resolve().parent != root.resolve()
    ):
        raise ValueError("Invalid workspace entry")
    return p


def convert(root, key, settings, channel, cancel, expected, diagnostics=False):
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
        if digest(data) != expected:
            raise ValueError("Changed source in worker")
        config = settings_model(settings)
        kept = Shelf(protect(root, "readings"), "studio")
        report, files = process(
            data, config, limits(), stage, recovery=True, shelf=kept
        )
        files["editing.json"] = json.dumps(
            editing_record(config, report, files), allow_nan=False
        ).encode()
        if len(files["editing.json"]) > limits().artifact_bytes:
            raise Problem("RESOURCE_LIMIT_EXCEEDED")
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
        if diagnostics:
            channel.send(("exception", runtime.failure(e)))
        channel.send(("error", getattr(e, "code", type(e).__name__)))
    except Exception as exc:
        if diagnostics:
            channel.send(("exception", runtime.failure(exc)))
        channel.send(("error", "CONVERSION_ERROR"))
    finally:
        channel.close()


def receive_worker(rx):
    """Windows may report ERROR_BROKEN_PIPE from poll itself on peer close."""
    try:
        return rx.recv() if rx.poll(0.1) else None
    except EOFError:
        return ("closed", None)
    except BrokenPipeError as exc:
        if getattr(exc, "winerror", None) != 109:
            raise
        return ("closed", None)


def finish_worker(worker, ready, cancel, stop, deadline):
    """Allow a completed child to finalize. Preserve the watchdog and cancellation."""
    until = min(deadline, time.monotonic() + (10 if ready else 1))
    while worker.is_alive() and not (cancel.is_set() or stop.is_set()):
        left = until - time.monotonic()
        if left <= 0:
            break
        worker.join(min(left, 0.2))
    if worker.is_alive():
        worker.kill()
    worker.join()
    code = worker.exitcode
    worker.close()
    return code


def verify_stage(folder, summary):
    info = json.loads(summary)
    manifest = info["files"]
    if ("design.dst" in manifest) != (
        info["machine"] == "EXPORTED"
    ) or "design.stai" not in manifest:
        raise ValueError("inconsistent publication")
    if (
        set(manifest) != {item.name for item in folder.iterdir()}
        or not set(manifest) <= PUBLIC
    ):
        raise ValueError("unexpected publication files")
    for name, h in manifest.items():
        if digest(protect(folder, name).read_bytes()) != h:
            raise ValueError("changed publication bytes")


class Store:
    def __init__(self, root, timeout=180, pending=1):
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

        self.sql(
            "CREATE TABLE IF NOT EXISTS worker_events(job TEXT, stamp REAL, kind TEXT, info TEXT)"
        )
        self.sql(
            "CREATE TABLE IF NOT EXISTS version_approvals("
            "job TEXT PRIMARY KEY, native TEXT, stamp REAL)"
        )
        creative.migrate(self)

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
        for job in self.sql(
            "SELECT id FROM jobs WHERE status IN ('failed','cancelled')"
        ):
            part = protect(self.root, job["id"] + ".part")
            if part.is_dir():
                sharing_retry(shutil.rmtree, part)
        for row in self.sql(
            "SELECT * FROM jobs WHERE status IN ('running','cancelling','queued')"
        ):
            k = row["id"]
            runtime.event(
                self, k, "interrupted", reason="startup recovery", published=False
            )
            if row["status"] == "queued" and row["engine"] == ENGINE:
                continue
            for suffix in (".part", ".out"):
                p = protect(self.root, k + suffix)
                if p.exists():
                    sharing_retry(shutil.rmtree, p)
            self.sql(
                "UPDATE jobs SET status='failed', stage='INTERRUPTED' WHERE id=?", (k,)
            )

    def enqueue(
        self, name, data, config, project=None, retry=None, *, approved_art=False
    ):
        with self.lock:
            if (
                len(self.sql("SELECT id FROM jobs WHERE status='queued'"))
                >= self.pending
            ):
                raise HTTPException(429, "Queue full")
            if project:
                prior = self.sql("SELECT name FROM jobs WHERE project=?", (project,))
                if not prior and not approved_art:
                    raise HTTPException(404)
                if prior:
                    name = prior[0]["name"]
                creative.check_source(self, project, digest(data))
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
            runtime.event(self, key, "queued", engine=ENGINE)
            return self.get(key)

    def edit(self, key, edit):
        with self.lock:
            row = self.get(key)
            if row["engine"] != ENGINE or row["status"] != "done":
                raise HTTPException(
                    409, "Reconvert this version with the current engine"
                )
            record = json.loads(self.read(key, "editing.json"))
            config = settings_model(row["config"])
            if (
                record["native"] != edit.expected
                or digest(self.read(key, "design.stai")) != edit.expected
                or record["source"] != row["hash"]
                or self.read(key, "configuration.json")
                != canonical(config.model_dump())
            ):
                raise HTTPException(
                    409, "The parent or settings changed. Reopen this version."
                )
            previous = next(
                (r for r in record["regions"] if r["region"] == edit.region), None
            )
            if not previous:
                raise HTTPException(422, "Region unavailable in this source")
            prior = previous["options"] or dict(
                strategy=config.strategy,
                thread=None,
                foundation=config.underlays,
                running_length=config.running_length,
                satin_spacing=config.satin_spacing,
                tatami_angle=config.tatami_angle,
            )
            if record.get("mode") == "objects":
                raise HTTPException(409, "This version is edited by object")
            settings = Revision(
                **config.model_dump(include=set(Design.model_fields)),
                parent=key,
                source_palette={
                    r["source_color"]: r["source_rgb"] for r in record["regions"]
                },
                change=dict(
                    region=edit.region,
                    previous=prior,
                    new=edit.options.model_dump(),
                    parent_native=edit.expected,
                ),
                overrides={
                    **getattr(config, "overrides", {}),
                    edit.region: edit.options,
                },
            )
            return self.enqueue(
                row["name"], self.read(key, "source"), settings, row["project"]
            )

    def approved_settings(self, width):
        """Approved artwork keeps the region path where that path completes it."""
        return LocalDesign(width_mm=width, interpretation="auto")

    def propose(self, key, name, request):
        """Save one accepted proposal as a new version of its own."""
        with self.lock:
            review = json.loads(self.read(key, "review.json"))
            try:
                # The edits come from the published file, never from the browser.
                title, edits = editing.accepted(review, name)
            except Problem as error:
                raise HTTPException(404, "This version has no such proposal") from error
            edit = ObjectEdit.model_construct(edits=edits, expected=request.expected)
            return self.edit_objects(key, edit, note=dict(proposal=name, title=title))

    def decide(self, key, request):
        """Save decisions about disputed places as a new version."""
        with self.lock:
            review = json.loads(self.read(key, "review.json"))
            try:
                title, edits = editing.decided(review, request.answers)
            except Problem as error:
                raise HTTPException(404, "This version has no such place") from error
            edit = ObjectEdit.model_construct(edits=edits, expected=request.expected)
            return self.edit_objects(
                key, edit, note=dict(title=title, places=request.answers)
            )

    def candidate(self, key, request):
        """Save a version to compare, made from the changes that this one offers."""
        with self.lock:
            if request.mode == "visits":
                note = dict(title=f"Search for a sewing order for {request.profile}")
                return self.edit_objects(
                    key,
                    ObjectEdit.model_construct(edits=[], expected=request.expected),
                    note=note,
                    visits=request.profile,
                )
            review = json.loads(self.read(key, "review.json"))
            graph = ObjectGraph.from_dict(
                json.loads(self.read(key, "object_graph.json"))
            )
            try:
                titles, groups = getattr(editing, request.mode)(review, graph)
            except Problem as error:
                raise HTTPException(404, "This version offers no change") from error
            return self.edit_objects(
                key,
                ObjectEdit.model_construct(edits=groups[0], expected=request.expected),
                note=dict(kind=request.mode, title="; ".join(titles)),
                more=groups[1:],
            )

    def approval(self, key, request=None):
        """The owner's decision about exactly these stitches."""
        with self.lock:
            row = self.get(key)
            if row["status"] != "done":
                raise HTTPException(409, "Only a finished version can be approved")
            native = digest(self.read(key, "design.stai"))
            if request is not None:
                if request.expected != native:
                    raise HTTPException(409, "This version changed. Reopen it.")
                self.sql("DELETE FROM version_approvals WHERE job=?", (key,))
                if request.approved:
                    self.sql(
                        "INSERT INTO version_approvals VALUES(?,?,?)",
                        (key, native, time.time()),
                    )
            rows = self.sql("SELECT * FROM version_approvals WHERE job=?", (key,))
            valid = bool(rows) and rows[0]["native"] == native
            return dict(
                job=key,
                native=native,
                approved=valid,
                time=rows[0]["stamp"] if valid else None,
                covers="The artwork as these stitches show it. It is no machine test.",
            )

    def edit_objects(self, key, edit, note=None, more=(), visits=None):
        """Save object edits as a new version. The parent version never changes.

        `more` holds further groups of edits, each a revision of its own.
        """
        with self.lock:
            row = self.get(key)
            if row["engine"] != ENGINE or row["status"] != "done":
                raise HTTPException(
                    409, "Reconvert this version with the current engine"
                )
            record = json.loads(self.read(key, "editing.json"))
            config = settings_model(row["config"])
            if record.get("mode") != "objects":
                raise HTTPException(409, "This version is edited by region")
            if (
                record["native"] != edit.expected
                or digest(self.read(key, "design.stai")) != edit.expected
                or record["source"] != row["hash"]
            ):
                raise HTTPException(
                    409, "The parent or settings changed. Reopen this version."
                )
            graph = ObjectGraph.from_dict(
                json.loads(self.read(key, "object_graph.json"))
            )
            revisions = list(config.object_revisions)
            groups = editing.steps([edit.edits, *more])
            try:
                for edits in groups:
                    revisions.append(dict(parent_sha256=graph.sha256, edits=edits))
                    graph = revise(graph, edits)
            except GraphError as error:
                raise HTTPException(422, str(error)) from error
            if len(revisions) > 200:
                raise HTTPException(413, "This design has too many versions")
            keep = set(LocalDesign.model_fields) - {
                "object_revisions",
                "interpretation",
                "visits",
            }
            settings = ObjectRevision(
                **config.model_dump(include=keep),
                interpretation="objects",
                object_revisions=revisions,
                visits=visits,
                parent=key,
                change=dict(
                    edits=[e for g in groups for e in g],
                    parent_native=edit.expected,
                    **(note or {}),
                ),
            )
            return self.enqueue(
                row["name"], self.read(key, "source"), settings, row["project"]
            )

    def cancel(self, key):
        with self.lock:
            row = self.get(key)
            if row["status"] not in ("queued", "running"):
                raise HTTPException(409)
            runtime.event(self, key, "cancel_requested", reason="user")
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
            except Exception as exc:
                runtime.event(
                    self,
                    job["id"],
                    "parent_exception",
                    **runtime.failure(exc),
                    published=False,
                )
                self.sql(
                    "UPDATE jobs SET status='failed',stage='WORKER_INTERRUPTED' WHERE id=? AND status!='done'",
                    (job["id"],),
                )

    def run(self, job):
        key = job["id"]
        if digest(protect(self.root, key + ".src").read_bytes()) != job["hash"]:
            raise ValueError
        runtime.event(
            self,
            key,
            "starting",
            pid=os.getpid(),
            timeout=self.timeout,
            **runtime.identity(),
        )
        ctx = mp.get_context("spawn")
        rx, tx = ctx.Pipe(False)
        cancel = ctx.Event()
        worker = ctx.Process(
            target=runtime.launch,
            args=(self.root, key, job["config"], tx, cancel, job["hash"]),
            daemon=True,
        )
        try:
            worker.start()
            runtime.event(self, key, "spawn", pid=worker.pid)
        except BaseException:
            rx.close()
            raise
        finally:
            tx.close()
        deadline = time.monotonic() + self.timeout
        result = None
        reason = "WORKER_INTERRUPTED"
        try:
            while True:
                if (
                    self.stop.is_set()
                    or self.get(key)["status"] == "cancelling"
                    or time.monotonic() > deadline
                ):
                    reason = "INTERRUPTED" if self.stop.is_set() else "TIMEOUT"
                    runtime.event(
                        self,
                        key,
                        "stopping",
                        reason="user"
                        if self.get(key)["status"] == "cancelling"
                        else reason,
                    )
                    cancel.set()
                    break
                message = receive_worker(rx)
                if message is not None:
                    kind, value = message
                    if kind == "closed":
                        break
                    if kind in ("exception", "started", "heartbeat"):
                        runtime.event(self, key, kind, **value)
                    elif kind == "stage":
                        runtime.event(self, key, "stage", stage=value)
                        self.sql(
                            "UPDATE jobs SET stage=? WHERE id=? AND status='running'",
                            (value, key),
                        )
                    elif kind == "ready":
                        runtime.event(self, key, "ready")
                        result = value
                        # Terminal message. Join and verify exit and staged hashes below.
                        break
                    else:
                        reason = value
        finally:
            rx.close()
            exit_code = finish_worker(
                worker, result is not None, cancel, self.stop, deadline
            )
            runtime.event(self, key, "exit", code=exit_code)
        tmp = protect(self.root, key + ".part")
        with self.lock:
            cancelled = self.get(key)["status"] == "cancelling"
            if (
                result
                and exit_code == 0
                and not cancelled
                and not cancel.is_set()
                and not self.stop.is_set()
                and time.monotonic() <= deadline
            ):
                try:
                    verify_stage(tmp, result)
                except (ValueError, KeyError, TypeError, OSError):
                    sharing_retry(shutil.rmtree, tmp)
                    raise
                target = protect(self.root, key + ".out")
                if target.exists():
                    raise FileExistsError(target)
                sharing_retry(tmp.rename, target)
                self.sql(
                    "UPDATE jobs SET result=?,status='done',stage='complete' WHERE id=? AND status='running'",
                    (result, key),
                )
                runtime.event(self, key, "published", published=True)
            else:
                if self.stop.is_set():
                    reason = "INTERRUPTED"
                elif time.monotonic() > deadline:
                    reason = "TIMEOUT"
                runtime.event(
                    self,
                    key,
                    "withheld",
                    reason="user" if cancelled else reason,
                    published=False,
                )
                if tmp.exists():
                    sharing_retry(shutil.rmtree, tmp)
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
    config: LocalDesign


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
            if hasattr(store, "generator"):
                store.generator.join(3)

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
        if (
            req.method == "POST"
            and req.url.path.startswith("/api/creative")
            and not req.url.path.endswith(("/art", "/notebook"))
        ):
            size = h.get("content-length", "")
            if (
                not size.isdecimal()
                or len(size) > 6
                or int(size) > 32768
                or "transfer-encoding" in h
            ):
                return Response(status_code=413)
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

    creative.install(app, store, limits, upload)

    @app.get("/api/jobs/{key}/diagnostics")
    def diagnostics(key: UUID):
        j = store.get(key.hex)
        events = [
            dict(time=e["stamp"], kind=e["kind"], **json.loads(e["info"]))
            for e in store.sql(
                "SELECT * FROM worker_events WHERE job=? ORDER BY rowid", (key.hex,)
            )
        ]
        return dict(
            job=key.hex,
            status=j["status"],
            stage=j["stage"],
            published=j["status"] == "done",
            current=runtime.identity(),
            stopped=runtime.explain(j["status"], j["stage"], events),
            events=events,
        )

    @app.get("/")
    def index():
        return Response((STATIC / "creative.html").read_bytes(), media_type="text/html")

    @app.get("/api/ready")
    def ready():
        if store.stop.is_set() or not store.thread.is_alive():
            raise HTTPException(503, "Worker unavailable")
        store.sql("SELECT 1")
        return {"ready": True}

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

    @app.post("/api/jobs/{key}/edit")
    async def edit(key: UUID, req: Request):
        payload = bytearray()
        async with asyncio.timeout(10):
            async for part in req.stream():
                if len(payload) + len(part) > 4096:
                    raise HTTPException(413)
                payload.extend(part)
        try:
            request = Edit.model_validate_json(bytes(payload))
        except ValueError:
            raise HTTPException(422, "Check strategy, physical ranges and foundation.")
        return await run_in_threadpool(store.edit, key.hex, request)

    @app.post("/api/jobs/{key}/objects")
    async def edit_objects(key: UUID, req: Request):
        payload = bytearray()
        async with asyncio.timeout(10):
            async for part in req.stream():
                if len(payload) + len(part) > 65536:
                    raise HTTPException(413)
                payload.extend(part)
        try:
            request = ObjectEdit.model_validate_json(bytes(payload))
        except ValueError:
            raise HTTPException(422, "Invalid object edit") from None
        return await run_in_threadpool(store.edit_objects, key.hex, request)

    @app.post("/api/jobs/{key}/proposals/{name}")
    def propose(key: UUID, name: str, request: Proposal):
        return store.propose(key.hex, name, request)

    @app.post("/api/jobs/{key}/places")
    def decide(key: UUID, request: Places):
        return store.decide(key.hex, request)

    @app.post("/api/jobs/{key}/candidates")
    def candidate(key: UUID, request: Candidate):
        return store.candidate(key.hex, request)

    @app.get("/api/jobs/{key}/approval")
    def approval(key: UUID):
        return store.approval(key.hex)

    @app.post("/api/jobs/{key}/approval")
    def approve(key: UUID, request: Approval):
        return store.approval(key.hex, request)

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
            settings_model(row["config"]),
            row["project"],
            key.hex,
        )

    def palette_data(key):
        row = store.get(key)
        if row["status"] not in ("failed", "done"):
            raise HTTPException(409)
        config = settings_model(row["config"])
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
