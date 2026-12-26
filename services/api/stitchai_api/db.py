from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    UUID,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    false,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def now():
    return datetime.now(timezone.utc)


def date(**kw):
    return Column(DateTime(timezone=True), **kw)


def fk(name):
    return Column(
        UUID, ForeignKey(name + ".id", ondelete="RESTRICT"), nullable=False, index=True
    )


def col(t=String, **kw):
    return Column(t, nullable=False, **kw)


class Base(DeclarativeBase):
    id = Column(UUID, primary_key=True, default=uuid4)
    created = date(default=now, nullable=False, index=True)


class UserProfile(Base):
    __tablename__ = "profiles"
    subject = col(UUID, unique=True)


class Workspace(Base):
    __tablename__ = "workspaces"
    name = col()
    kind = col()


class WorkspaceMember(Base):
    __tablename__ = "members"
    workspace_id = fk("workspaces")
    user_id = fk("profiles")
    role = col()
    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id"),
        CheckConstraint("role in ('owner','admin','member','viewer')"),
    )


class Project(Base):
    __tablename__ = "projects"
    workspace_id = fk("workspaces")
    name = col()
    deleted = date()


class SourceUpload(Base):
    __tablename__ = "uploads"
    project_id = fk("projects")
    key = col(unique=True)
    sha256 = col()
    size = col(Integer)
    mime = col()
    width = col(Integer)
    height = col(Integer)


class DesignVersion(Base):
    __tablename__ = "versions"
    project_id = fk("projects")
    source_id = fk("uploads")
    sha256 = col()
    config = col(JSON)
    engine = col()
    # A version made by editing another one keeps the link and the exact change.
    parent_id = Column(
        UUID, ForeignKey("versions.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    change = Column(JSON, nullable=True)


class VersionApproval(Base):
    """One decision about exactly one set of stitches. Rows are only ever added."""

    __tablename__ = "approvals"
    version_id = fk("versions")
    job_id = fk("jobs")
    user_id = fk("profiles")
    native = col()
    approved = col(Boolean)


class DigitizingJob(Base):
    __tablename__ = "jobs"
    workspace_id = fk("workspaces")
    version_id = fk("versions")
    state = col(index=True, default="CREATED")
    quality = col(default="PENDING")
    machine = col(default="NOT_REQUESTED")
    stage = col(default="created")
    progress = col(Integer, default=0)
    number = col(Integer, default=0)
    error = Column(String)
    due = date(index=True, default=now)
    # Counted against the few large jobs that may run at the same time.
    large = col(Boolean, default=False, server_default=false())
    # Handed to the workers. It holds a place until it starts, or until `due`.
    sent = col(Boolean, default=False, server_default=false())
    updated = date(default=now, onupdate=now, nullable=False)
    __table_args__ = (
        CheckConstraint("progress between 0 and 100"),
        CheckConstraint(
            "state in ('CREATED','QUEUED','RUNNING','CANCEL_REQUESTED','SUCCEEDED','FAILED','CANCELLED')"
        ),
    )


class JobAttempt(Base):
    __tablename__ = "attempts"
    job_id = fk("jobs")
    number = col(Integer)
    ended = date()
    error = Column(String)
    # From the queue to the start. The run itself is `ended` minus `created`.
    queued_ms = Column(Integer, nullable=True)
    __table_args__ = (UniqueConstraint("job_id", "number"),)


class JobEvent(Base):
    __tablename__ = "events"
    job_id = fk("jobs")
    number = col(Integer)
    stage = col()
    state = col()
    progress = col(Integer)
    elapsed_ms = col(Integer)
    error = Column(String)


class Artifact(Base):
    __tablename__ = "artifacts"
    attempt_id = fk("attempts")
    version_id = fk("versions")
    name = col()
    key = col(unique=True)
    size = col(Integer)
    sha256 = col()
    mime = col()
    engine = col()
    validation = col()
    __table_args__ = (UniqueConstraint("attempt_id", "name"),)


class ExportRequest(Base):
    __tablename__ = "exports"
    job_id = fk("jobs")
    requested_by = fk("profiles")


class ValidationSummary(Base):
    __tablename__ = "summaries"
    attempt_id = fk("attempts")
    report = col(JSON)
    __table_args__ = (UniqueConstraint("attempt_id"),)


class IdempotencyRecord(Base):
    __tablename__ = "idempotency"
    workspace_id = fk("workspaces")
    operation = col()
    key = col()
    digest = col()
    job_id = fk("jobs")
    __table_args__ = (UniqueConstraint("workspace_id", "operation", "key"),)


class AuditEvent(Base):
    __tablename__ = "audit"
    workspace_id = fk("workspaces")
    user_id = fk("profiles")
    action = col()
    resource = col(UUID)


def sessions(cfg):
    return sessionmaker(
        create_engine(
            cfg.database_url.get_secret_value(),
            pool_pre_ping=True,
            pool_size=4,
            max_overflow=2,
            pool_timeout=5,
            hide_parameters=True,
            connect_args={"connect_timeout": 4},
        ),
        expire_on_commit=False,
    )


Index(
    "ix_jobs_workspace_history",
    DigitizingJob.workspace_id,
    DigitizingJob.created,
    DigitizingJob.id,
)
Index("ix_projects_workspace_list", Project.workspace_id, Project.created, Project.id)
Index("ix_jobs_dispatch", DigitizingJob.state, DigitizingJob.due)
