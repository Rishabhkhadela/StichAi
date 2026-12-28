import asyncio
import json
import logging
from datetime import datetime
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from redis import Redis, RedisError
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from stitchai_schemas import HealthResponse

from . import db as d
from . import editing
from .auth import SupabaseAuth, subject
from .capacity import is_large
from .config import ENGINE, Design, Problem, Settings
from .jobs import ACTIVE, RETRY, admit, enqueue, event, locked
from .operations import Window, record
from .pipeline import canonical, digest, validate
from .storage import storage

LIMITATIONS = [
    "Digital only. No sew-outs or physical trim verification.",
    "Raster arcs, pointed caps, complex lettering, JPEG fragmentation (prior coverage 62.625%) and narrow corridors may fail or need review.",
    "Direct hidden travel only. Experimental material and penetration settings.",
    "Curved, rounded and variable satin can fail quantization. Four Phase 9 expectations differed.",
    "Windows unverified. Large browser playback at 50k–100k unmeasured. Full redraw exceeds 30 FPS budget.",
    "Static and browser shading differ. Thread appearance and time are approximate. Standalone DST lacks artwork, RGB and strategy/layer metadata.",
]


class Error(BaseModel):
    code: str
    retryable: bool


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Name(Input):
    name: str = Field(min_length=1, max_length=100)


class WorkspaceIn(Name):
    kind: Literal["personal", "business"] = "personal"


class ProjectIn(Name):
    workspace_id: UUID


class VersionIn(Input):
    source_id: UUID
    config: Design = Design()
    # Object edits belong to one reading of the artwork. They follow from this version.
    keep_edits_from: UUID | None = None


Stamp = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


class ObjectEdits(Input):
    """Edits of named objects, for exactly the stitches in `expected`."""

    edits: list[dict] = Field(min_length=1, max_length=200)
    expected: Stamp


class ProposalIn(Input):
    """One visible change is accepted, completely or only at the listed places."""

    accepted: Literal[True]
    expected: Stamp
    places: list[int] | None = Field(None, min_length=1, max_length=200)


class CandidateIn(Input):
    """A version to compare. It never replaces the one it comes from."""

    mode: Literal["optimized", "production", "enlarged", "shades", "visits"]
    expected: Stamp
    width_mm: float | None = Field(None, ge=1, le=400)
    # The machine setting whose longest movement counts, for the mode "visits".
    profile: Literal["brother-pr1050x-j5", "brother-pr1050x-j8"] = "brother-pr1050x-j5"


class PlacesIn(Input):
    """Decisions about disputed places. Only the named places are decided."""

    answers: dict[
        Annotated[str, Field(pattern="^(place-[0-9]{1,3}|small-places)$")],
        Literal["artwork", "cloth"],
    ] = Field(min_length=1, max_length=100)
    expected: Stamp


class ApprovalIn(Input):
    approved: bool
    expected: Stamp


class Approval(BaseModel):
    job_id: UUID
    native: str
    # A version with changed objects can be downloaded for a machine only after this.
    required: bool
    approved: bool
    decided: datetime | None
    covers: str = "The artwork as these stitches show it. It is no machine test."


class JobIn(Input):
    version_id: UUID
    export: bool = False


class Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created: datetime


class Workspace(Row):
    role: Literal["owner", "admin", "member", "viewer"]
    name: str
    kind: str


class Project(Row):
    name: str
    workspace_id: UUID


class Upload(Row):
    project_id: UUID
    mime: str
    size: int
    sha256: str
    width: int
    height: int


class Version(Row):
    project_id: UUID
    config: Design
    source_id: UUID
    engine: str
    sha256: str
    parent_id: UUID | None = None
    change: dict | None = None


class Job(Row):
    version_id: UUID
    state: str
    quality: str
    machine: str
    number: int
    stage: str
    progress: int
    updated: datetime
    error: str | None
    physical: Literal["UNVERIFIED"] = "UNVERIFIED"


class History(Job):
    project_id: UUID


class Event(Row):
    state: str
    number: int
    stage: str
    progress: int
    elapsed_ms: int
    error: str | None


class Artifact(Row):
    name: str
    sha256: str
    size: int
    mime: str
    validation: str
    engine: str


class Results(BaseModel):
    quality: str
    machine: str
    physical: str
    reason: str | None
    warnings: list
    regions: list
    stage_ms: dict
    duration_ms: float | None = None
    model_config = ConfigDict(extra="allow")


class Page:
    def __init__(
        self,
        offset: int = Query(0, ge=0, le=100000),
        limit: int = Query(50, ge=1, le=100),
    ):
        self.offset, self.limit = offset, limit

    def rows(self, db, q, table):
        return db.scalars(
            q.order_by(table.created, table.id).offset(self.offset).limit(self.limit)
        ).all()


Paging = Annotated[Page, Depends()]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)]


class Access:
    def __init__(self, db, user):
        self.db, self.user = db, user

    def permit(self, w, write=False, manage=False):
        m = self.db.scalar(
            select(d.WorkspaceMember).where(
                d.WorkspaceMember.user_id == self.user,
                d.WorkspaceMember.workspace_id == w,
            )
        )
        if not m:
            raise Problem("RESOURCE_NOT_FOUND", 404)
        if (write and m.role == "viewer") or (
            manage and m.role not in ("admin", "owner")
        ):
            raise Problem("ACCESS_DENIED", 403)

    def project(self, id, write=False, manage=False):
        p = self.db.get(d.Project, id, with_for_update=write)
        if not p or p.deleted:
            raise Problem("PROJECT_NOT_FOUND", 404)
        self.permit(p.workspace_id, write, manage)
        return p

    def version(self, id, write=False):
        v = self.db.get(d.DesignVersion, id)
        if not v:
            raise Problem("VERSION_NOT_FOUND", 404)
        return v, self.project(v.project_id, write)

    def job(self, id, write=False):
        j = self.db.get(d.DigitizingJob, id)
        if not j:
            raise Problem("JOB_NOT_FOUND", 404)
        self.version(j.version_id, write)
        if write:
            self.db.expire(j)
            j = locked(self.db, id)
        return j

    def save(self, row, w=None, action="create"):
        self.db.add(row)
        self.db.flush()
        if w:
            self.db.add(
                d.AuditEvent(
                    workspace_id=w, user_id=self.user, resource=row.id, action=action
                )
            )
        self.db.commit()
        return row


def error(code, status, detail=None):
    body = {"code": code, "retryable": status in (429, 503)}
    if detail:
        body["detail"] = detail
    response = JSONResponse(body, status_code=status)
    response.headers["X-Error-Code"] = code
    if status == 429 or code == "SERVICE_BUSY":
        response.headers["Retry-After"] = "60"
    if status == 401:
        response.headers["WWW-Authenticate"] = "Bearer"
    return response


def create_app(cfg=None):
    s = cfg or Settings()
    app = FastAPI(
        openapi_url=None if s.env == "production" else "/openapi.json",
        title="StitchAI",
        version="1.0.0",
        description="Private logo workflow. " + " ".join(LIMITATIONS),
    )
    app.state.auth = SupabaseAuth(s)
    factory = d.sessions(s)
    app.state.sessions = factory
    store = storage(s)
    app.state.storage = store
    redis = Redis.from_url(
        s.redis_url.get_secret_value(), socket_connect_timeout=2, socket_timeout=2
    )
    logging.getLogger("stitchai").setLevel(s.log_level)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    gates = Window()
    slots = asyncio.Semaphore(s.upload_slots)
    metrics_redis = Redis.from_url(
        s.redis_url.get_secret_value(), socket_timeout=0.15, socket_connect_timeout=0.15
    )

    @app.middleware("http")
    async def trace(request: Request, call_next):
        rid = str(uuid4())
        start = perf_counter()
        try:
            if request.url.path.startswith("/api/") and not gates.allow(
                ("peer", request.client.host if request.client else "unknown"),
                s.ingress_per_minute,
            ):
                raise Problem("RATE_LIMITED", 429)
            # JSON commands are tiny. Cap chunked input before Pydantic parses it.
            if request.method in ("POST", "PATCH") and not request.url.path.rstrip(
                "/"
            ).endswith("/uploads"):
                buf = bytearray()
                async for chunk in request.stream():
                    if len(buf) + len(chunk) > 32768:
                        raise Problem("REQUEST_TOO_LARGE", 413)
                    buf.extend(chunk)
                request._body = bytes(buf)
            if (
                request.url.path.rstrip("/").endswith("/uploads")
                and request.method == "POST"
            ):
                if slots.locked():
                    raise Problem("UPLOAD_BUSY", 429)
                async with slots:
                    response = await call_next(request)
            else:
                response = await call_next(request)
        except Problem as e:
            response = error(e.code, e.status)
        except Exception:
            response = error("INTERNAL_ERROR", 500)
        code = response.headers.get("X-Error-Code")
        await run_in_threadpool(
            record, metrics_redis, s, response.status_code, perf_counter() - start, code
        )
        response.headers.update(
            {
                "X-Request-ID": rid,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            }
        )
        logging.getLogger("stitchai").info(
            json.dumps(
                dict(
                    request_id=rid,
                    error=code,
                    status=response.status_code,
                    duration_ms=round(1000 * (perf_counter() - start), 2),
                    route=getattr(request.scope.get("route"), "path", None),
                )
            )
        )
        return response

    @app.exception_handler(Problem)
    async def problem(req, e):
        return error(e.code, e.status, e.detail)

    @app.exception_handler(RequestValidationError)
    async def invalid(req, e):
        return error("INVALID_CONFIGURATION", 422)

    @app.exception_handler(SQLAlchemyError)
    async def database(req, e):
        return error("DATABASE_UNAVAILABLE", 503)

    @app.exception_handler(RedisError)
    async def broker(req, e):
        return error("QUEUE_UNAVAILABLE", 503)

    @app.exception_handler(httpx.HTTPError)
    @app.exception_handler(OSError)
    async def unavailable(req, e):
        return error("STORAGE_UNAVAILABLE", 503)

    @app.get("/health", response_model=HealthResponse)
    def health():
        return HealthResponse(status="ok", service="stitchai-api", version="0.1.0")

    @app.get("/ready")
    def ready() -> dict:
        with factory() as db:
            db.execute(text("select id from jobs limit 1"))
        redis.ping()
        if not redis.exists("dispatcher:" + s.queue):
            raise Problem("DISPATCHER_UNAVAILABLE", 503)
        return {"status": "ready"}

    def access(req: Request, sub: UUID = Depends(subject)):
        if req.method == "GET" and not gates.allow(("read", sub), s.reads_per_minute):
            raise Problem("RATE_LIMITED", 429)
        if req.method != "GET":
            key = f"rate:{sub}"
            n = redis.eval(
                "local n = redis.call('incr',KEYS[1]) if n == 1 then redis.call('expire',KEYS[1],60) end return n",
                1,
                key,
            )
            if n > s.requests_per_minute:
                raise Problem("RATE_LIMITED", 429)
        with factory() as db:
            db.execute(
                insert(d.UserProfile).values(subject=sub).on_conflict_do_nothing()
            )
            uid = db.scalar(
                select(d.UserProfile.id).where(d.UserProfile.subject == sub)
            )
            db.commit()
            yield Access(db, uid)

    A = Annotated[Access, Depends(access, scope="function")]
    api = APIRouter(
        prefix="/api/v1",
        responses={
            n: {"model": Error} for n in (401, 403, 404, 409, 413, 422, 429, 503)
        },
    )

    @api.get("/me")
    def me(a: A) -> dict:
        return dict(
            id=a.user,
            limitations=LIMITATIONS,
            experimental=s.experimental,
            limits=dict(
                bytes=s.max_upload_bytes,
                side=s.max_side,
                pixels=s.max_pixels,
                preview=s.preview,
            ),
        )

    @api.post("/workspaces", status_code=201)
    def workspace(body: WorkspaceIn, a: A) -> Workspace:
        w = d.Workspace(**body.model_dump())
        a.db.add(w)
        a.db.flush()
        a.db.add(d.WorkspaceMember(workspace_id=w.id, user_id=a.user, role="owner"))
        w.role = "owner"
        return a.save(w, w.id)

    @api.get("/workspaces")
    def workspaces(a: A, page: Paging) -> list[Workspace]:
        memberships = a.db.execute(
            select(d.Workspace, d.WorkspaceMember.role)
            .join(d.WorkspaceMember)
            .where(d.WorkspaceMember.user_id == a.user)
            .order_by(d.Workspace.created, d.Workspace.id)
            .offset(page.offset)
            .limit(page.limit)
        )
        return [
            Workspace(id=w.id, name=w.name, created=w.created, kind=w.kind, role=role)
            for w, role in memberships
        ]

    @api.get("/workspaces/{wid}/jobs")
    def history(wid: UUID, a: A, page: Paging) -> list[History]:
        a.permit(wid)
        query = (
            select(d.DigitizingJob, d.DesignVersion.project_id)
            .join(d.DesignVersion)
            .join(d.Project)
            .where(
                d.Project.workspace_id == wid,
                d.Project.deleted.is_(None),
                d.DigitizingJob.workspace_id == wid,
            )
            .order_by(d.DigitizingJob.created.desc(), d.DigitizingJob.id.desc())
            .offset(page.offset)
            .limit(page.limit)
        )
        return [
            History(**Job.model_validate(job).model_dump(), project_id=pid)
            for job, pid in a.db.execute(query)
        ]

    @api.get("/versions/{vid}/source", response_class=StreamingResponse)
    def source(vid: UUID, a: A):
        v, p = a.version(vid)
        upload = a.db.get(d.SourceUpload, v.source_id)
        if not upload or upload.project_id != p.id:
            raise Problem("UPLOAD_NOT_FOUND", 404)
        data = store.read(upload.key, s.max_upload_bytes, v.sha256)
        return StreamingResponse(
            iter([data]),
            media_type=upload.mime,
            headers={
                "Content-Disposition": "attachment",
                "Content-Security-Policy": "sandbox; default-src 'none'",
            },
        )

    @api.post("/projects", status_code=201)
    def project(body: ProjectIn, a: A) -> Project:
        a.permit(body.workspace_id, True)
        return a.save(d.Project(**body.model_dump()), body.workspace_id)

    @api.get("/projects")
    def projects(a: A, page: Paging, workspace_id: UUID | None = None) -> list[Project]:
        return page.rows(
            a.db,
            select(d.Project)
            .where(d.Project.workspace_id == workspace_id if workspace_id else True)
            .join(
                d.WorkspaceMember,
                d.WorkspaceMember.workspace_id == d.Project.workspace_id,
            )
            .where(d.WorkspaceMember.user_id == a.user, d.Project.deleted.is_(None)),
            d.Project,
        )

    @api.get("/projects/{pid}")
    def get_project(pid: UUID, a: A) -> Project:
        return a.project(pid)

    @api.patch("/projects/{pid}")
    def patch(pid: UUID, body: Name, a: A) -> Project:
        p = a.project(pid, True)
        p.name = body.name
        return a.save(p, p.workspace_id, "rename")

    @api.delete("/projects/{pid}")
    def delete(pid: UUID, a: A) -> dict:
        p = a.project(pid, True, True)
        if a.db.scalar(
            select(d.DigitizingJob)
            .join(d.DesignVersion)
            .where(
                d.DesignVersion.project_id == pid,
                d.DigitizingJob.state.in_(ACTIVE + ("QUEUED",)),
            )
        ):
            raise Problem("JOB_ALREADY_ACTIVE", 409)
        p.deleted = d.now()
        a.save(p, p.workspace_id, "archive")
        return {"archived": True}

    @api.post(
        "/projects/{pid}/uploads",
        status_code=201,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    m: {"schema": {"type": "string", "format": "binary"}}
                    for m in ["image/png", "image/jpeg"]
                },
            }
        },
    )
    async def upload(pid: UUID, request: Request, a: A) -> Upload:
        def authorize():
            a.project(pid, True)
            a.db.rollback()

        await run_in_threadpool(authorize)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > s.max_upload_bytes:
                raise Problem("UPLOAD_TOO_LARGE", 413)
            data.extend(chunk)

        def save():
            pre = validate(data, s)
            p = a.project(pid, True)
            key = f"workspaces/{p.workspace_id}/projects/{pid}/source/{uuid4()}"
            mime = "image/" + pre.format.value.lower()
            h = store.save(key, bytes(data), mime)
            return a.save(
                d.SourceUpload(
                    project_id=pid,
                    key=key,
                    mime=mime,
                    sha256=h,
                    size=len(data),
                    width=pre.image.width,
                    height=pre.image.height,
                ),
                p.workspace_id,
                "upload",
            )

        return await run_in_threadpool(save)

    def store_version(a, p, source, sha256, config, parent=None, change=None):
        if config.size > s.preview:
            raise Problem("RESOURCE_LIMIT_EXCEEDED")
        if config.controller and not s.experimental:
            raise Problem("EXPERIMENTAL_DISABLED", 409)
        return a.save(
            d.DesignVersion(
                project_id=p.id,
                source_id=source,
                sha256=sha256,
                config=config.model_dump(),
                engine=ENGINE,
                parent_id=parent.id if parent else None,
                change=change,
            ),
            p.workspace_id,
            "version",
        )

    @api.post("/projects/{pid}/versions", status_code=201)
    def version(pid: UUID, body: VersionIn, a: A) -> Version:
        p = a.project(pid, True)
        src = a.db.get(d.SourceUpload, body.source_id)
        if not src or src.project_id != pid:
            raise Problem("UPLOAD_NOT_FOUND", 404)
        config, parent = body.config, None
        if config.object_revisions:
            # Only the edit routes create them, from published objects.
            raise Problem("EDITS_NEED_PARENT")
        if body.keep_edits_from:
            parent = a.db.get(d.DesignVersion, body.keep_edits_from)
            if not parent or parent.project_id != pid:
                raise Problem("VERSION_NOT_FOUND", 404)
            old = Design(**parent.config)
            if parent.source_id != src.id or not editing.same_reading(old, config):
                raise Problem("EDITS_NEED_SAME_READING", 409)
            config = Design(
                **{**config.model_dump(), "object_revisions": old.object_revisions}
            )
        return store_version(a, p, src.id, src.sha256, config, parent)

    @api.get("/projects/{pid}/versions")
    def versions(pid: UUID, a: A, page: Paging) -> list[Version]:
        a.project(pid)
        return page.rows(
            a.db,
            select(d.DesignVersion).where(d.DesignVersion.project_id == pid),
            d.DesignVersion,
        )

    @api.get("/versions/{vid}")
    def get_version(vid: UUID, a: A) -> Version:
        return a.version(vid)[0]

    def submit(body, a, key, op):
        v, p = a.version(body.version_id, True)
        w = p.workspace_id
        db = a.db
        db.get(d.Workspace, w, with_for_update=True)
        match = dict(workspace_id=w, operation=op, key=key)
        stamp = digest(canonical(body.model_dump(mode="json")))
        old = db.scalar(select(d.IdempotencyRecord).filter_by(**match))
        if old:
            if old.digest != stamp:
                raise Problem("IDEMPOTENCY_CONFLICT", 409)
            return db.get(d.DigitizingJob, old.job_id)
        admit(db, s, w)
        src = db.get(d.SourceUpload, v.source_id)
        j = d.DigitizingJob(
            workspace_id=w,
            version_id=v.id,
            large=is_large(v.config, src.size, src.width, src.height),
            machine="PENDING" if body.export else "NOT_REQUESTED",
        )
        db.add(j)
        db.flush()
        enqueue(db, j)
        db.add(d.IdempotencyRecord(**match, digest=stamp, job_id=j.id))
        if body.export:
            db.add(d.ExportRequest(job_id=j.id, requested_by=a.user))
        return a.save(j, w, op)

    @api.post("/jobs", status_code=202)
    def create_job(body: JobIn, a: A, key: Key) -> Job:
        return submit(body, a, key, "job")

    @api.post("/versions/{vid}/exports", status_code=202)
    def export(vid: UUID, a: A, key: Key) -> Job:
        return submit(JobIn(version_id=vid, export=True), a, key, "export")

    @api.get("/jobs/{jid}")
    def job(jid: UUID, a: A) -> Job:
        return a.job(jid)

    @api.get("/jobs/{jid}/events")
    def events(jid: UUID, a: A, page: Paging) -> list[Event]:
        a.job(jid)
        return page.rows(
            a.db, select(d.JobEvent).where(d.JobEvent.job_id == jid), d.JobEvent
        )

    @api.post("/jobs/{jid}/cancel", status_code=202)
    def cancel(jid: UUID, a: A) -> Job:
        j = a.job(jid, True)
        if j.state == "QUEUED":
            event(a.db, j, "CANCELLED", "cancelled", 0, "JOB_CANCELLED")
            if j.machine == "PENDING":
                j.machine = "REJECTED"
        elif j.state == "RUNNING":
            event(a.db, j, "CANCEL_REQUESTED", j.stage, j.progress)
        else:
            raise Problem("INVALID_TRANSITION", 409)
        return a.save(j, j.workspace_id, "cancel")

    @api.post("/jobs/{jid}/retry", status_code=202)
    def retry(jid: UUID, a: A) -> Job:
        existing = a.job(jid)
        a.version(existing.version_id, True)
        a.db.get(d.Workspace, existing.workspace_id, with_for_update=True)
        j = a.job(jid, True)
        if j.state != "FAILED" or j.error not in RETRY or j.number >= 3:
            raise Problem("RETRY_NOT_ALLOWED", 409)
        admit(a.db, s, j.workspace_id)
        enqueue(a.db, j)
        return a.save(j, j.workspace_id, "retry")

    def current(a, j):
        if j.state != "SUCCEEDED":
            raise Problem("RESULTS_UNAVAILABLE", 409)
        return a.db.scalar(
            select(d.JobAttempt.id).where(
                d.JobAttempt.job_id == j.id, d.JobAttempt.number == j.number
            )
        )

    @api.get("/jobs/{jid}/results")
    def results(jid: UUID, a: A) -> Results:
        attempt = current(a, a.job(jid))
        return a.db.scalar(
            select(d.ValidationSummary.report).where(
                d.ValidationSummary.attempt_id == attempt
            )
        )

    @api.get("/jobs/{jid}/artifacts")
    def artifacts(jid: UUID, a: A, page: Paging) -> list[Artifact]:
        attempt = current(a, a.job(jid))
        return page.rows(
            a.db, select(d.Artifact).where(d.Artifact.attempt_id == attempt), d.Artifact
        )

    def published(a, j, name):
        """One file of the finished attempt, or None."""
        return a.db.scalar(
            select(d.Artifact).filter_by(attempt_id=current(a, j), name=name)
        )

    def finished(a, jid, expected):
        """(job, version, project, objects, review) of exactly the expected stitches."""
        j = a.job(jid)
        v, p = a.version(j.version_id)
        a.permit(p.workspace_id, write=True)
        native = published(a, j, "design.stai")
        graph, review = (
            published(a, j, name) for name in ("object_graph.json", "review.json")
        )
        if not native or native.sha256 != expected:
            raise Problem("VERSION_CHANGED", 409)
        if v.engine != ENGINE:
            raise Problem("ENGINE_VERSION_MISMATCH", 409)
        if not graph or not review:
            raise Problem("NOT_AN_OBJECT_VERSION", 409)
        read = (store.read(f.key, s.artifact_bytes, f.sha256) for f in (graph, review))
        return j, v, p, editing.open_graph(next(read)), json.loads(next(read))

    def derived(a, j, v, p, config, change):
        note = dict(change, job=str(j.id))
        # Reading and checking objects takes a moment. Only now lock the project.
        p = a.project(p.id, True)
        return store_version(a, p, v.source_id, v.sha256, config, v, note)

    @api.post("/jobs/{jid}/objects", status_code=201)
    def edit_objects(jid: UUID, body: ObjectEdits, a: A) -> Version:
        """Save changed objects as a new version. The finished one stays as it is."""
        j, v, p, graph, _ = finished(a, jid, body.expected)
        config = editing.revised(Design(**v.config), graph, [body.edits])
        change = dict(kind="edit", title="Edited objects", edits=body.edits)
        return derived(a, j, v, p, config, change)

    @api.post("/jobs/{jid}/proposals/{key}", status_code=201)
    def accept(jid: UUID, key: str, body: ProposalIn, a: A) -> Version:
        """Save one offered change as a new version of its own."""
        j, v, p, graph, review = finished(a, jid, body.expected)
        title, edits = editing.accepted(review, key, body.places)
        config = editing.revised(Design(**v.config), graph, [edits])
        change = dict(kind="proposal", title=title, proposal=key, places=body.places)
        return derived(a, j, v, p, config, change)

    @api.post("/jobs/{jid}/places", status_code=201)
    def decide(jid: UUID, body: PlacesIn, a: A) -> Version:
        """Save what is pale artwork and what is bare cloth, place by place."""
        j, v, p, graph, review = finished(a, jid, body.expected)
        title, edits = editing.decided(review, body.answers)
        config = editing.revised(Design(**v.config), graph, [edits])
        change = dict(kind="places", title=title, answers=body.answers)
        return derived(a, j, v, p, config, change)

    @api.post("/jobs/{jid}/candidates", status_code=201)
    def candidate(jid: UUID, body: CandidateIn, a: A) -> Version:
        """Save a version to compare: small changes at this size, or a larger size."""
        j, v, p, graph, review = finished(a, jid, body.expected)
        old = Design(**v.config)
        change: dict = dict(kind=body.mode)
        if body.mode == "visits":
            config = editing.searched(old, body.profile)
            change["title"] = f"Search for a sewing order for {body.profile}"
        elif body.mode in ("optimized", "production"):
            make = getattr(editing, body.mode)
            titles, groups = make(review, graph)
            config = editing.revised(old, graph, groups)
            change["title"] = "; ".join(titles)
        elif body.mode == "shades":
            config = editing.shaded(old)
            change["title"] = "Read again with light and dark shades kept apart"
            change["edits_left_behind"] = len(old.object_revisions)
        else:
            config = editing.enlarged(old, review, body.width_mm)
            change["title"] = f"Read again at a width of {config.width_mm:g} mm"
            change["edits_left_behind"] = len(old.object_revisions)
        return derived(a, j, v, p, config, change)

    def approval(a, j, v):
        native = published(a, j, "design.stai")
        if not native:
            raise Problem("ARTIFACT_NOT_FOUND", 404)
        last = a.db.scalar(
            select(d.VersionApproval)
            .filter_by(version_id=v.id, native=native.sha256)
            .order_by(d.VersionApproval.created.desc(), d.VersionApproval.id)
            .limit(1)
        )
        return Approval(
            job_id=j.id,
            native=native.sha256,
            required=bool(v.config.get("object_revisions")),
            approved=bool(last and last.approved),
            decided=last.created if last else None,
        )

    @api.get("/jobs/{jid}/approval")
    def get_approval(jid: UUID, a: A) -> Approval:
        j = a.job(jid)
        return approval(a, j, a.version(j.version_id)[0])

    @api.post("/jobs/{jid}/approval")
    def approve(jid: UUID, body: ApprovalIn, a: A) -> Approval:
        """An owner or admin decides about exactly these stitches. All decisions stay."""
        j = a.job(jid)
        v, p = a.version(j.version_id, True)
        a.permit(p.workspace_id, manage=True)
        now = approval(a, j, v)
        if now.native != body.expected:
            raise Problem("VERSION_CHANGED", 409)
        row = d.VersionApproval(
            version_id=v.id,
            job_id=j.id,
            user_id=a.user,
            native=now.native,
            approved=body.approved,
        )
        action = "approve" if body.approved else "withdraw_approval"
        a.save(row, p.workspace_id, action)
        return approval(a, j, v)

    def download(a, f, j, acknowledged=False):
        if not f or current(a, j) != f.attempt_id:
            raise Problem("ARTIFACT_NOT_FOUND", 404)
        test = f.name.startswith("experimental-")
        if test and not acknowledged:
            raise Problem("EXPERIMENTAL_NOT_ACKNOWLEDGED", 409)
        if test or f.name.endswith(".dst"):
            now = approval(a, j, a.version(j.version_id)[0])
            if now.required and not now.approved:
                raise Problem("APPROVAL_REQUIRED", 409)
        if f.name.endswith(".dst") and (
            j.machine != "EXPORTED" or j.quality != "SUPPORTED"
        ):
            raise Problem("EXPORT_NOT_ELIGIBLE", 409)
        b = store.read(f.key, s.artifact_bytes, f.sha256)
        return StreamingResponse(
            (b[i : i + 65536] for i in range(0, len(b), 65536)),
            media_type=f.mime,
            headers={
                "Content-Disposition": f'attachment; filename="{f.name}"',
                "Content-Security-Policy": "sandbox; default-src 'none'",
            },
        )

    @api.get("/artifacts/{aid}/download", response_class=StreamingResponse)
    def artifact(
        aid: UUID,
        a: A,
        acknowledge: Literal["unverified-machine-test"] | None = None,
    ):
        f = a.db.get(d.Artifact, aid)
        if not f:
            raise Problem("ARTIFACT_NOT_FOUND", 404)
        try:
            job = a.job(a.db.get(d.JobAttempt, f.attempt_id).job_id)
        except Problem as exc:
            raise Problem("ARTIFACT_NOT_FOUND", 404) from exc
        return download(a, f, job, acknowledge is not None)

    @api.get("/versions/{vid}/simulation", response_class=StreamingResponse)
    def simulation(vid: UUID, a: A):
        a.version(vid)
        j = a.db.scalar(
            select(d.DigitizingJob)
            .filter_by(version_id=vid)
            .order_by(d.DigitizingJob.created.desc())
        )
        if not j:
            raise Problem("ARTIFACT_NOT_FOUND", 404)
        return download(
            a,
            a.db.scalar(
                select(d.Artifact).filter_by(
                    attempt_id=current(a, j), name="simulation_scene.json"
                )
            ),
            j,
        )

    app.include_router(api)
    return app


app = create_app()
