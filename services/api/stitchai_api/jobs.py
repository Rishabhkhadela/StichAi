import json
import logging
import mimetypes
from datetime import timedelta
from time import perf_counter

import httpx
from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import func, select
from stitchai_engine.readings import Shelf

from . import db as d
from .capacity import Waiting, choose
from .config import ENGINE, Design, Problem
from .pipeline import canonical, process

LEGAL = {
    "CREATED": {"QUEUED"},
    "QUEUED": {"RUNNING", "CANCELLED"},
    "RUNNING": {"CANCEL_REQUESTED", "FAILED", "SUCCEEDED"},
    "CANCEL_REQUESTED": {"CANCELLED"},
    "FAILED": {"QUEUED"},
}
ACTIVE = ("RUNNING", "CANCEL_REQUESTED")
RETRY = ("STORAGE_UNAVAILABLE", "WORKER_INTERRUPTED", "PROCESSING_TIMEOUT")
# Names the lock under which places are given away. Any fixed number does.
PLACES = 20041
STAGES = (
    "validating_source",
    "preprocessing",
    "segmenting",
    "vectorizing",
    "selecting_strategies",
    "generating_stitches_underlay_compensation",
    "sequencing",
    "validating_geometry",
    "saving_native",
    "validating_export",
    "rendering",
    "publishing",
)
# Share of a job at the start of each stage, in percent, from measured run times.
OBJECT_STAGES = dict(
    validating_source=3,
    interpreting_artwork=5,
    sewing_objects=36,
    comparing_with_source=72,
    validating_geometry=76,
    checking_details=78,
    validating_export=84,
    rendering=88,
    publishing=94,
)


class Progress:
    """Percent done. It never falls, also when "auto" tries a second way."""

    def __init__(self, mode):
        self.mode = mode
        self.objects = mode == "objects"
        self.last = 1

    def at(self, name):
        if name == "interpreting_artwork":
            self.objects = True
        if self.objects:
            now = OBJECT_STAGES[name]
            if self.mode == "auto":
                now = 30 + round(0.7 * now)
        else:
            now = 5 + 8 * STAGES.index(name)
            if self.mode == "auto":
                now = round(0.3 * now)
        self.last = max(self.last, now)
        return self.last


def event(db, j, state, stage, progress, error=None, elapsed=None):
    if j.state != state and state not in LEGAL.get(j.state, ()):
        raise Problem("INVALID_TRANSITION", 409)
    if state != "QUEUED" and progress < j.progress:
        raise Problem("INVALID_PROGRESS", 409)
    stamp = d.now()
    if elapsed is None:
        elapsed = max(0, int((stamp - j.updated).total_seconds() * 1000))
    j.state, j.stage, j.progress, j.updated, j.error = (
        state,
        stage,
        progress,
        stamp,
        error,
    )
    db.add(
        d.JobEvent(
            job_id=j.id,
            number=j.number,
            state=state,
            stage=stage,
            progress=progress,
            elapsed_ms=elapsed,
            error=error,
        )
    )
    logging.getLogger("stitchai").info(
        json.dumps(
            dict(
                job=str(j.id),
                workspace=str(j.workspace_id),
                attempt=j.number,
                status=state,
                stage=stage,
                duration_ms=elapsed,
                error=error,
            )
        )
    )


def enqueue(db, j, delay=0):
    j.due = d.now() + timedelta(seconds=delay)
    j.sent = False
    j.quality = "PENDING"
    if j.machine != "NOT_REQUESTED":
        j.machine = "PENDING"
    event(db, j, "QUEUED", "queued", 0)


def fail(db, j, a, code):
    a.error = code
    a.ended = d.now()
    if j.state == "CANCEL_REQUESTED":
        event(db, j, "CANCELLED", "cancelled", j.progress, "JOB_CANCELLED")
    else:
        event(db, j, "FAILED", "failed", j.progress, code)
        if code == "INVALID_GEOMETRY":
            j.quality = "INVALID"
        if code == "UNSUPPORTED_GEOMETRY":
            j.quality = "UNSUPPORTED"
        # The same work needs the same time and memory again. A second try helps only
        # when the job shared the computer, so from now on it counts as a large one.
        again = j.number < 2 and not (code == "PROCESSING_TIMEOUT" and j.large)
        if code in ("PROCESSING_TIMEOUT", "WORKER_INTERRUPTED"):
            j.large = True
        if code in RETRY and again:
            enqueue(db, j, 2**j.number)
    if j.state != "QUEUED" and j.machine == "PENDING":
        j.machine = "REJECTED"


def locked(db, id):
    return db.scalar(
        select(d.DigitizingJob).where(d.DigitizingJob.id == id).with_for_update()
    )


def count(db, w, states):
    return db.scalar(
        select(func.count())
        .select_from(d.DigitizingJob)
        .where(d.DigitizingJob.workspace_id == w, d.DigitizingJob.state.in_(states))
    )


def person(workspace):
    """Who a workspace belongs to: its first owner, else the workspace itself."""
    m = d.WorkspaceMember
    owner = (
        select(m.user_id)
        .where(m.workspace_id == workspace, m.role == "owner")
        .order_by(m.created, m.id)
        .limit(1)
        .correlate(d.DigitizingJob)
        .scalar_subquery()
    )
    return func.coalesce(owner, workspace)


def admit(db, cfg, w):
    """Refuse a job when a queue is full. The caller holds the lock of the workspace."""
    J = d.DigitizingJob
    waiting = select(func.count()).select_from(J).where(J.state == "QUEUED")
    # More workspaces do not give one person more places.
    whose = db.scalar(select(person(w)))
    if db.scalar(waiting.where(person(J.workspace_id) == whose)) >= cfg.queued:
        raise Problem("QUEUE_FULL", 429)
    if db.scalar(waiting) >= cfg.service_queued:
        raise Problem("SERVICE_BUSY", 503)


def waited_ms(db, j):
    since = db.scalar(
        select(func.max(d.JobEvent.created)).where(
            d.JobEvent.job_id == j.id, d.JobEvent.state == "QUEUED"
        )
    )
    return max(0, round(1000 * (d.now() - since).total_seconds())) if since else None


def shelf(cfg, workspace):
    """Kept readings of one workspace. No other workspace can find them."""
    if cfg.readings is None:
        return None
    return Shelf(
        cfg.readings,
        f"workspace {workspace}",
        most=cfg.readings_mib * 2**20,
        days=cfg.readings_days,
    )


def run(factory, cfg, store, id, expected_number=None):
    with factory.begin() as db:
        db.execute(select(func.pg_advisory_xact_lock(PLACES)))
        job = db.get(d.DigitizingJob, id)
        if not job:
            return
        db.get(d.Workspace, job.workspace_id, with_for_update=True)
        db.expire(job)
        j = locked(db, id)
        if expected_number is not None and j.number != expected_number:
            return
        if j.state != "QUEUED" or count(db, j.workspace_id, ACTIVE) >= cfg.active:
            return
        J = d.DigitizingJob
        # A late copy in the broker must not start one more large job than allowed.
        others = select(func.count()).where(
            J.large, J.state.in_(ACTIVE), J.due > d.now()
        )
        if j.large and db.scalar(others) >= cfg.large_active:
            return
        v = db.get(d.DesignVersion, j.version_id)
        src = db.get(d.SourceUpload, v.source_id)
        j.number += 1
        waited = waited_ms(db, j)
        a = d.JobAttempt(job_id=id, number=j.number, queued_ms=waited)
        db.add(a)
        db.flush()
        event(db, j, "RUNNING", "starting", 1, elapsed=waited)
        j.due = d.now() + timedelta(seconds=cfg.timeout + 30)
    attempt = a.id
    started = perf_counter()

    def check(db):
        job = locked(db, id)
        if job.number != a.number or job.state != "RUNNING":
            raise Problem("JOB_CANCELLED")
        if perf_counter() - started > cfg.timeout:
            raise Problem("PROCESSING_TIMEOUT")
        return job

    saved = []
    try:
        design = Design(**v.config)
        progress = Progress(design.interpretation)

        def stage(name):
            with factory.begin() as db:
                job = check(db)
                # Long stages report often, so that they can be cancelled at any time.
                if job.stage != name:
                    event(db, job, "RUNNING", name, progress.at(name))

        raw = store.read(src.key, cfg.max_upload_bytes, v.sha256)
        if v.engine != ENGINE:
            raise Problem("ENGINE_VERSION_MISMATCH")
        report, files = process(
            raw,
            design,
            cfg,
            stage,
            export=j.machine == "PENDING",
            shelf=shelf(cfg, j.workspace_id),
        )
        publish = perf_counter()
        rows = []
        for name, b in files.items():
            if name.endswith(".dst") and (
                report["quality"] != "SUPPORTED" or report["machine"] != "EXPORTED"
            ):
                raise Problem("EXPORT_NOT_ELIGIBLE")
            key = f"workspaces/{j.workspace_id}/jobs/{id}/attempts/{attempt}/{name}"
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
            h = store.save(key, b, mime)
            saved.append(key)
            rows.append(
                d.Artifact(
                    attempt_id=attempt,
                    version_id=v.id,
                    key=key,
                    name=name,
                    mime=mime,
                    sha256=h,
                    size=len(b),
                    engine=ENGINE,
                    validation=report["machine"]
                    if name.endswith(".dst")
                    else "EXPERIMENTAL"
                    if name.startswith("experimental-")
                    else report["quality"],
                )
            )
        report["publication_ms"] = round(1000 * (perf_counter() - publish), 3)
        report["duration_ms"] = round(1000 * (perf_counter() - started), 3)
        # Waiting never counts against the time limit.
        report["queued_ms"] = waited
        with factory.begin() as db:
            job = check(db)
            job.quality, job.machine = report["quality"], report["machine"]
            db.get(d.JobAttempt, attempt).ended = d.now()
            db.add_all(rows)
            db.add(
                d.ValidationSummary(
                    attempt_id=attempt, report=json.loads(canonical(report))
                )
            )
            event(db, job, "SUCCEEDED", "complete", 100)
        return
    except Exception as exc:
        code = "INTERNAL_ERROR"
        if isinstance(exc, Problem):
            code = exc.code
        elif isinstance(exc, SoftTimeLimitExceeded):
            code = "PROCESSING_TIMEOUT"
        elif isinstance(exc, (OSError, httpx.HTTPError)):
            code = "STORAGE_UNAVAILABLE"
        elif isinstance(exc, MemoryError):
            code = "RESOURCE_LIMIT_EXCEEDED"
        elif isinstance(exc, ValueError):
            code = (
                "RESOURCE_LIMIT_EXCEEDED" if "limit" in str(exc) else "INVALID_GEOMETRY"
            )
        with factory.begin() as db:
            job = locked(db, id)
            if job.number == a.number and job.state in ACTIVE:
                fail(db, job, db.get(d.JobAttempt, attempt), code)
            elif job.state == "SUCCEEDED":
                return
        for key in saved:
            try:
                store.delete(key)
            except Exception:
                logging.warning('{"error":"ORPHAN_PENDING"}')


def reconcile(factory, send, active=2, service=None, large=None):
    """Reclaim expired attempts and lease pending dispatches for eventual redelivery."""
    J = d.DigitizingJob
    with factory.begin() as db:
        db.execute(select(func.pg_advisory_xact_lock(PLACES)))
        for j in db.scalars(
            select(J)
            .where(J.state.in_(ACTIVE), J.due <= d.now())
            .order_by(J.due)
            .limit(50)
            .with_for_update(skip_locked=True)
        ):
            attempt = db.scalar(
                select(d.JobAttempt).where(
                    d.JobAttempt.job_id == j.id, d.JobAttempt.number == j.number
                )
            )
            fail(db, j, attempt, "WORKER_INTERRUPTED")
        busy, waiting = [], []
        for id, state, sent, due, big, who in db.execute(
            select(J.id, J.state, J.sent, J.due, J.large, person(J.workspace_id))
            .where(J.state.in_(ACTIVE + ("QUEUED",)))
            .order_by(J.created, J.id)
        ):
            if state != "QUEUED" or (sent and due > d.now()):
                busy.append((who, big))
            elif due <= d.now():
                waiting.append(Waiting(id, who, big))
        chosen = [j.id for j in choose(waiting, busy, active, service, large)]
        # One that was cancelled meanwhile, or that someone holds, waits for next time.
        rows = {
            j.id: j
            for j in db.scalars(
                select(J)
                .where(J.id.in_(chosen), J.state == "QUEUED")
                .with_for_update(skip_locked=True)
            )
        }
        pending = []
        for j in (rows[id] for id in chosen if id in rows):
            j.sent, j.due = True, d.now() + timedelta(seconds=10)
            pending.append((str(j.id), j.number))
    for id, number in pending:
        try:
            send(id, number)
        except Exception:
            logging.warning('{"error":"QUEUE_UNAVAILABLE"}')
