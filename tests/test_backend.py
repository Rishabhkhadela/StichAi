import os
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import jwt
import pytest
from benchmark_phase9 import cases
from benchmark_phase11 import artwork
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from stitchai_api import db as d
from stitchai_api.auth import SupabaseAuth
from stitchai_api.config import Design, Problem, Settings
from stitchai_api.jobs import event, locked, reconcile
from stitchai_api.main import create_app
from stitchai_api.maintenance import cleanup
from stitchai_api.pipeline import digest, machine, process, validate
from stitchai_api.storage import Local
from stitchai_engine.dst_reader import decode
from stitchai_engine.stai import parse, verify
from workflow11 import Workflow, services


@pytest.mark.parametrize(
    "change",
    [
        {"env": "production"},
        {"origins": ["*"]},
        {"timeout": 0},
        {"events": 200001},
        {"issuer": "http://invalid"},
    ],
)
def test_security_config(change):
    with pytest.raises(ValueError):
        Settings(**change)


@pytest.mark.parametrize(
    "claim", ["ok", "exp", "iss", "aud", "nbf", "sub", "role", "signature", "missing"]
)
def test_security_signature(claim):
    issuer = "https://test.invalid/auth/v1"
    auth = SupabaseAuth(Settings(issuer=issuer, jwks=issuer + "/.well-known/jwks.json"))
    key = ec.generate_private_key(ec.SECP256R1())
    auth.keys = SimpleNamespace(
        get_signing_key_from_jwt=lambda t, trusted=key.public_key(): SimpleNamespace(
            key=trusted, algorithm_name="ES256"
        )
    )
    who = uuid4()
    now = int(time.time())
    payload = dict(
        iss=issuer,
        aud="authenticated",
        iat=now,
        exp=now + 60,
        sub=str(who),
        role="authenticated",
    )
    if claim == "signature":
        key = ec.generate_private_key(ec.SECP256R1())
    elif claim == "missing":
        del payload["exp"]
    elif claim != "ok":
        payload[claim] = {"exp": now - 5, "nbf": now + 120}.get(claim, "bad")
    token = jwt.encode(payload, key, algorithm="ES256", headers={"kid": "test"})
    if claim == "ok":
        assert auth.subject(token) == who
    else:
        with pytest.raises(Problem, match="INVALID_TOKEN"):
            auth.subject(token)


def test_security_no_credentials_or_secret_echo():
    c = TestClient(create_app(Settings(issuer="", jwks="")))
    assert c.get("/api/v1/me").status_code == 401
    r = c.get("/api/v1/me", headers={"Authorization": "Bearer SECRET"})
    assert r.status_code == 401 and "SECRET" not in r.text
    assert c.get("/health").is_success
    spec = c.get("/openapi.json").json()
    assert spec["paths"]["/api/v1/jobs"]["post"]["security"]
    assert "202" in spec["paths"]["/api/v1/jobs"]["post"]["responses"]


def test_security_upload():
    for bad in (b"<html>", artwork("single")[:-1], b"PK\x03\x04", b"\xff\xd8\xff\xd9"):
        with pytest.raises(Problem, match="INVALID_IMAGE"):
            validate(bad, Settings())
    with pytest.raises(Problem, match="UPLOAD_TOO_LARGE"):
        validate(artwork("jpeg"), Settings(max_upload_bytes=100))
    with pytest.raises(Problem, match="IMAGE_DIMENSIONS"):
        validate(artwork("single"), Settings(max_pixels=100))
    assert validate(artwork("transparent"), Settings()).had_transparency


def test_security_storage(tmp_path):
    store = Local(Settings(root=tmp_path))
    (tmp_path / "link").symlink_to(tmp_path.parent, target_is_directory=True)
    for k in ("../escape", "a/../../etc", "/x", "link/escape", "a\\file", "a/%2e%2e"):
        with pytest.raises(Problem):
            store.put(k, b"x", "text/plain")
    key = "ok/file"
    store.save(key, b"x", "text/plain")
    assert store.metadata(key, 10) == (1, digest(b"x"))
    with pytest.raises(Problem):
        store.read(key, 2, "wrong")
    store.delete(key)
    assert not store.exists(key)


@pytest.mark.parametrize(
    "name,strategy",
    [
        ("straight", "satin"),
        ("single", "tatami"),
        ("running", "running"),
        ("lettering", "tatami"),
    ],
)
def test_pipeline_strategy(name, strategy):
    r, f = process(artwork(name), Design(size=128), Settings())
    assert r["regions"][0]["strategy"] == strategy
    assert verify(parse(f["design.stai"]))["artwork"]["sha256"] == digest(artwork(name))
    if name == "straight":
        assert decode(f["design.dst"])["rows"][-1][0] == "END"
        other = process(artwork(name), Design(size=128, fabric="dark"), Settings())[1]
        assert (
            f["design.stai"] == other["design.stai"]
            and f["design.dst"] == other["design.dst"]
        )
    if name == "lettering":
        assert "design.dst" in f and r["regions"][0]["partition"]["path_split"]


def test_security_near_hole():
    doc = next(doc for n, _, doc, _ in cases() if n == "near-hole")
    files = {}
    state, why = machine(doc, Design(), Settings(), files)
    assert state == "REJECTED" and "hole" in why and not files


def test_security_resource_budget():
    with pytest.raises(Problem, match="RESOURCE_LIMIT"):
        process(artwork("single"), Design(), Settings(preview=128))


@pytest.fixture
def w(tmp_path):
    if os.getenv("STITCHAI_ENV") != "test":
        pytest.skip("requires isolated migrated PostgreSQL and Redis")
    return Workflow(tmp_path)


def test_migration_constraints(w):
    with w.db() as db:
        assert db.scalar(select(d.Workspace).where(d.Workspace.id == UUID(w.w)))
        uid = db.scalar(select(d.UserProfile.id).where(d.UserProfile.subject == w.user))
        db.add(d.WorkspaceMember(workspace_id=UUID(w.w), user_id=uid, role="admin"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_security_tenant(w):
    w.version()
    job = w.execute(w.job())
    path = "/jobs/" + job["id"]
    file = w.get(path + "/artifacts")[0]
    w.user = uuid4()
    for p in (
        w.project,
        w.project + "/versions",
        "/versions/" + w.v,
        "/versions/" + w.v + "/simulation",
        path,
        path + "/events",
        path + "/results",
        path + "/artifacts",
        "/artifacts/" + file["id"] + "/download",
    ):
        w.call(p, expected=404)
    w.call(w.project + "/uploads", "POST", content=artwork("single"), expected=404)
    w.call(path + "/cancel", "POST", expected=404)
    assert not w.get("/projects")
    with w.db.begin() as db:
        uid = db.scalar(select(d.UserProfile.id).filter_by(subject=w.user))
        db.add(d.WorkspaceMember(user_id=uid, workspace_id=UUID(w.w), role="viewer"))
    assert w.get(path)["state"] == "SUCCEEDED"
    w.call(w.project, "DELETE", expected=403)
    w.job(expected=403)
    w.call(w.project, "PATCH", json={"role": "owner", "name": "escalate"}, expected=422)


def test_idempotency_dispatch(w):
    w.version()
    job = w.duplicate()
    key = "check"
    q = w.job(key)
    w.job(key, False, 409)
    w.post("/jobs/" + q["id"] + "/cancel")
    reconcile(w.db, lambda ident, number: (_ for _ in ()).throw(ConnectionError()))
    with w.db.begin() as db:
        j = locked(db, UUID(job["id"]))
        assert j.state == "QUEUED"
        j.due = d.now()
    sent = []
    reconcile(w.db, lambda ident, number: sent.append(ident))
    assert job["id"] in sent
    assert w.execute(job)["state"] == "SUCCEEDED"
    assert w.execute(job)["number"] == 1
    path = "/jobs/" + job["id"]
    events = w.get(path + "/events")
    p = [e["progress"] for e in events]
    assert p == sorted(p) and p[-1] == 100
    w.call("/versions/" + w.v + "/simulation", expected=409)
    assert w.execute(w.job())["state"] == "SUCCEEDED"
    assert w.get("/versions/" + w.v + "/simulation")["events"]
    w.call(path + "/cancel", "POST", expected=409)
    w.call(path + "/retry", "POST", expected=409)


def test_security_download_and_cleanup(w):
    w.version()
    job = w.execute(w.job())
    files = w.get("/jobs/" + job["id"] + "/artifacts")
    html = next(x for x in files if x["name"] == "simulator.html")
    path = "/artifacts/" + html["id"] + "/download"
    r = w.call(path)
    assert (
        r.headers["Content-Disposition"].startswith("attachment")
        and digest(r.content) == html["sha256"]
    )
    with w.db() as db:
        k = db.get(d.Artifact, UUID(html["id"])).key
        p = w.store.path(k)
        p.write_bytes(b"corrupt")
        os.utime(p, (0, 0))
        w.call(path, expected=409)
        orphan = p.with_name("unreferenced.png")
        orphan.write_bytes(b"x")
        os.utime(orphan, (0, 0))
        assert cleanup(db, w.store) == 1 and orphan.exists()
        assert cleanup(db, w.store, True) == 1 and not orphan.exists() and p.exists()
    w.call(w.project, "DELETE")
    w.call(path, expected=404)


@pytest.mark.parametrize(
    "name,quality",
    [("pointed", "UNSUPPORTED"), ("corridor", "REVIEW"), ("rounded", "SUPPORTED")],
)
def test_security_rejection(w, name, quality):
    w.version(artwork(name), width_mm=26 if name == "rounded" else 30)
    j = w.execute(w.job())
    assert (j["quality"], j["machine"]) == (quality, "REJECTED")
    names = [f["name"] for f in w.get("/jobs/" + j["id"] + "/artifacts")]
    assert "design.dst" not in names and "design.stai" in names


def test_hole_preservation(w):
    w.version(artwork("hole"))
    j = w.execute(w.job())
    f = next(
        f
        for f in w.get("/jobs/" + j["id"] + "/artifacts")
        if f["name"] == "design.stai"
    )
    doc = verify(parse(w.call("/artifacts/" + f["id"] + "/download").content))
    assert (
        len(doc["plans"][0]["original"]["coordinates"]) == 2
        and doc["status"] == "supported"
    )


def test_publication_failure_and_retry(w, monkeypatch):
    w.version()
    j = w.job()
    path = "/jobs/" + j["id"]
    save = w.store.save

    def fail(k, b, m):
        if k.endswith(".dst"):
            raise OSError
        return save(k, b, m)

    monkeypatch.setattr(w.store, "save", fail)
    assert w.execute(j)["state"] == "QUEUED"
    assert w.execute(j)["state"] == "FAILED"
    w.call(path + "/artifacts", expected=409)
    assert not list(w.s.root.rglob("*.dst"))
    monkeypatch.setattr(w.store, "save", save)
    w.post(path + "/retry")
    assert w.execute(j)["machine"] == "EXPORTED"


def test_cancel_during_publication(w, monkeypatch):
    w.version()
    j = w.job()
    path = "/jobs/" + j["id"]
    old = w.store.save

    def cancel(key, b, m):
        if key.endswith(".dst"):
            assert w.post(path + "/cancel")["state"] == "CANCEL_REQUESTED"
        return old(key, b, m)

    monkeypatch.setattr(w.store, "save", cancel)
    assert w.execute(j)["state"] == "CANCELLED"
    assert not list(w.s.root.rglob("*.dst"))
    w.call(path + "/artifacts", expected=409)


def test_interruption_recovery(w):
    w.version()
    j = w.job()
    with w.db.begin() as db:
        job = locked(db, UUID(j["id"]))
        job.number = 1
        db.add(d.JobAttempt(job_id=job.id, number=1))
        event(db, job, "RUNNING", "starting", 1)
        job.due = d.now()
    reconcile(w.db, lambda id, number: None)
    assert w.execute(j)["number"] == 2
    assert "WORKER_INTERRUPTED" in [
        e["error"] for e in w.get("/jobs/" + j["id"] + "/events")
    ]


def test_database_unavailable():
    c = TestClient(
        create_app(
            Settings(database_url="postgresql+psycopg://bad:SECRET@127.0.0.1:1/test")
        )
    )
    r = c.get("/ready")
    assert r.status_code == 503 and "SECRET" not in r.text


def test_worker_real(w, monkeypatch):
    monkeypatch.setenv("STITCHAI_ROOT", str(w.s.root))
    w.version()
    with services():
        assert w.get("/ready")["status"] == "ready"
        job = w.wait(w.job())
        assert job["state"] == "SUCCEEDED" and job["machine"] == "EXPORTED"


def test_security_bounded_json_and_rate(w):
    w.call("/projects", "POST", content=b"x" * 33000, expected=413)
    w.s.requests_per_minute = 1
    w.call(
        "/projects", "POST", json={"workspace_id": w.w, "name": "limit"}, expected=429
    )


def test_interrupted_worker_process(w, monkeypatch):
    import psutil

    monkeypatch.setenv("STITCHAI_ROOT", str(w.s.root))
    w.version(artwork("single"), size=1024)
    with services() as (worker, dispatcher):
        j = w.job()
        path = "/jobs/" + j["id"]
        for _ in range(150):
            if w.get(path)["state"] == "RUNNING":
                break
            time.sleep(0.03)
        else:
            pytest.fail("never started")
        for child in psutil.Process(worker.pid).children():
            child.kill()
        time.sleep(0.4)
        with w.db.begin() as db:
            row = locked(db, UUID(j["id"]))
            assert row.state == "RUNNING"
            row.due = d.now()
        recovered = w.wait(j)
        assert recovered["state"] == "SUCCEEDED" and recovered["number"] == 2
        assert any(e["error"] == "WORKER_INTERRUPTED" for e in w.get(path + "/events"))
        assert sum(f["name"] == "design.dst" for f in w.get(path + "/artifacts")) == 1


def test_migration_matches_models(w):
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    with w.db() as db:
        ctx = MigrationContext.configure(db.connection())
        assert ctx.get_current_revision() == "002"
        assert not compare_metadata(ctx, d.Base.metadata)


def test_export_request_and_versions(w):
    old = w.version()
    new = w.post(
        w.project + "/versions", source_id=w.src["id"], config={"width_mm": 25}
    )["id"]
    assert old != new and w.get("/versions/" + old)["config"]["width_mm"] == 30
    first = w.execute(w.job(export=False))
    assert first["machine"] == "NOT_REQUESTED"
    path = "/versions/" + old + "/exports"
    headers = {"Idempotency-Key": "one"}
    a, b = [
        w.call(path, "POST", headers=headers, expected=202).json() for _ in range(2)
    ]
    assert a["id"] == b["id"] and w.execute(a)["machine"] == "EXPORTED"


def test_security_permission_matrix(w):
    with w.db.begin() as db:
        member = db.scalar(select(d.WorkspaceMember).filter_by(workspace_id=UUID(w.w)))
        member.role = "member"
    w.call(w.project, "PATCH", json={"name": "edited"})
    w.call(w.project, "DELETE", expected=403)
    with w.db.begin() as db:
        db.get(d.WorkspaceMember, member.id).role = "admin"
    w.call(w.project, "DELETE")
    w.call(w.project, expected=404)


def test_security_signed_http(w, monkeypatch):
    # Exercise actual bearer parsing, JWKS selection and key rotation without a hosted account.
    import json

    issuer = "https://test.invalid/auth/v1"
    auth = SupabaseAuth(Settings(issuer=issuer, jwks=issuer + "/.well-known/jwks.json"))
    w.app.dependency_overrides.clear()
    w.app.state.auth = auth
    for kid in ("first", "rotated"):
        key = ec.generate_private_key(ec.SECP256R1())
        pub = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
        monkeypatch.setattr(
            auth.keys,
            "fetch_data",
            lambda pub=pub, kid=kid: {
                "keys": [{**pub, "kid": kid, "alg": "ES256", "use": "sig"}]
            },
        )
        now = int(time.time())
        token = jwt.encode(
            dict(
                iss=issuer,
                aud="authenticated",
                sub=str(w.user),
                exp=now + 30,
                iat=now,
                role="authenticated",
            ),
            key,
            algorithm="ES256",
            headers={"kid": kid},
        )
        response = w.call(w.project, headers={"Authorization": "Bearer " + token})
        assert response.json()["id"] == w.p and token not in response.text


def test_security_supabase_adapter(monkeypatch):
    import httpx
    from stitchai_api.storage import Supabase

    objects = {}
    base = "https://test.invalid/storage/v1/object/private/"

    def transport(request):
        assert request.headers["apikey"] == "test-only"
        key = str(request.url).removeprefix(base)
        if request.method == "POST":
            objects[key] = request.content
        if request.method == "DELETE":
            objects.clear()
        if request.method in ("GET", "HEAD") and key not in objects:
            return httpx.Response(404)
        return httpx.Response(200, content=objects.get(key, b""))

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        for method in ("post", "stream", "head", "request"):
            monkeypatch.setattr(httpx, method, getattr(client, method))
        remote = Supabase(
            Settings(
                provider="supabase",
                endpoint="https://test.invalid",
                service_key="test-only",
            )
        )
        k = "test/file"
        assert remote.save(k, b"sample", "image/png") == digest(b"sample")
        assert remote.exists(k)
        remote.delete(k)
        assert not remote.exists(k)


def test_security_studio_history(w):
    raw = artwork("straight")
    w.version(raw)
    j = w.job()
    history = "/workspaces/" + w.w + "/jobs"
    src = "/versions/" + w.v + "/source"
    assert w.get("/workspaces")[0]["role"] == "owner"
    assert w.get(history)[0]["id"] == j["id"]
    assert w.call(src).content == raw
    assert w.get("/projects?workspace_id=" + str(uuid4())) == []
    w.user = uuid4()
    for url in (src, history):
        w.call(url, expected=404)


def test_ingress_and_authenticated_read_rate(w):
    w.s.reads_per_minute = 1
    assert w.get("/workspaces")
    denied = w.call("/workspaces", expected=429)
    assert denied.headers["Retry-After"] == "60"
    c = TestClient(create_app(Settings(ingress_per_minute=1)))
    assert c.get("/api/v1/me").status_code == 401
    assert c.get("/api/v1/me", headers={"X-Forwarded-For": "other"}).status_code == 429
    assert c.get("/health").status_code == 200


def test_window_memory_bound(monkeypatch):
    from stitchai_api.operations import Window

    gate = Window(3)
    for i in range(30):
        assert gate.allow(i, 1)
    assert len(gate.rows) == 3 and not gate.allow(29, 1)
    now = time.monotonic()
    monkeypatch.setattr(time, "monotonic", lambda: now + 61)
    assert gate.allow(29, 1)


def test_production_settings_require_verified_transport(monkeypatch):
    import secrets

    key = secrets.token_urlsafe(30)
    origin = "https://example.supabase.co"
    values = dict(
        env="production",
        issuer=origin + "/auth/v1",
        jwks=origin + "/auth/v1/.well-known/jwks.json",
        endpoint=origin,
        service_key="sb_secret_" + key,
        provider="supabase",
        database_url=f"postgresql+psycopg://user:{key}@db.example.org/db?sslmode=verify-full",
        redis_url=f"rediss://user:{key}@broker.example.org/0?ssl_cert_reqs=required",
    )
    assert Settings(**values).env == "production"
    for field, value in [
        ("database_url", values["database_url"].split("?")[0]),
        ("redis_url", values["redis_url"].replace("required", "none")),
        ("service_key", "test-only"),
        ("endpoint", "https://other.example.org"),
        ("origins", ["https://example.org/path"]),
        ("audience", "anon"),
    ]:
        with pytest.raises(ValueError):
            Settings(**{**values, field: value})
    monkeypatch.setenv("STUDIO_BROWSER_TEST", "enabled")
    with pytest.raises(ValueError):
        Settings(**values)


def test_retry_exhaustion_and_attempt_fencing(w, monkeypatch):
    from stitchai_api.jobs import run

    w.version()
    j = w.job()
    path = "/jobs/" + j["id"]

    def unavailable(*args):
        raise OSError("storage offline")

    monkeypatch.setattr(w.store, "put", unavailable)
    assert w.execute(j)["state"] == "QUEUED"
    run(w.db, w.s, w.store, UUID(j["id"]), 0)
    assert w.get(path)["number"] == 1
    assert w.execute(j)["state"] == "FAILED"
    w.post(path + "/retry")
    last = w.execute(j)
    assert (
        last["number"] == 3
        and last["state"] == "FAILED"
        and last["machine"] == "REJECTED"
    )
    w.call(path + "/retry", "POST", expected=409)
    w.call(path + "/artifacts", expected=409)


def test_stale_attempt_cannot_commit(w, monkeypatch):
    from stitchai_api import jobs

    w.version()
    j = w.job()
    uid = UUID(j["id"])
    original = w.store.save

    def race(*args):
        h = original(*args)
        monkeypatch.setattr(w.store, "save", original)
        with w.db.begin() as db:
            jobs.locked(db, uid).due = d.now()
        reconcile(w.db, lambda *_: None)
        jobs.run(w.db, w.s, w.store, uid, 1)
        return h

    monkeypatch.setattr(w.store, "save", race)
    current = w.execute(j)
    assert current["number"] == 2 and current["state"] == "SUCCEEDED"
    assert (
        sum(x["name"] == "design.dst" for x in w.get("/jobs/" + j["id"] + "/artifacts"))
        == 1
    )


def test_operational_summary(w):
    from stitchai_api.operations import summary

    w.version()
    w.execute(w.job())
    data = summary(w.s)
    assert data["durable_jobs"]["SUCCEEDED"] >= 1
    assert data["http_current_utc_hour"]["requests"] > 0
    assert str(w.user) not in str(data)


def test_complexity_is_explicit_resource_failure(w):
    w.version(artwork("fragmented"))
    job = w.execute(w.job())
    assert job["error"] == "RESOURCE_LIMIT_EXCEEDED"
    assert job["state"] == "FAILED" and job["machine"] == "REJECTED"
    w.call("/jobs/" + job["id"] + "/artifacts", expected=409)


def test_low_resource_mode():
    cfg = Settings(
        preview=256,
        active=1,
        queued=3,
        max_pixels=2000000,
        max_side=2048,
        stitches=50000,
        worker_memory_kib=524288,
        upload_slots=1,
    )
    report, files = process(artwork("single"), Design(size=256), cfg)
    assert (
        report["machine"] == "EXPORTED"
        and decode(files["design.dst"])["rows"][-1][0] == "END"
    )
    with pytest.raises(Problem, match="RESOURCE_LIMIT"):
        process(artwork("single"), Design(size=384), cfg)
