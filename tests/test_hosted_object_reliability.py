"""Object jobs under failure: real workers, tenants, limits and damaged files."""

import re
import time
from uuid import UUID

import pytest
from billiard.exceptions import SoftTimeLimitExceeded
from stitchai_api import db as d
from stitchai_api import jobs
from stitchai_api.auth import subject
from stitchai_api.jobs import locked
from test_hosted_objects import OBJECTS, Finished, drawing
from workflow11 import Workflow, interrupt, services


def stored(w, job):
    """Every file that this job left in private storage."""
    return [p for p in w.s.root.rglob("*") if job["id"] in p.parts and p.is_file()]


def reaches(w, job, states, seconds=60):
    path, end = "/jobs/" + job["id"], time.monotonic() + seconds
    while time.monotonic() < end:
        now = w.get(path)
        if now["state"] in states:
            return now
        time.sleep(0.05)
    pytest.fail(f"never became {states}")


def test_two_tenants_share_real_workers_and_nothing_else(w, monkeypatch):
    monkeypatch.setenv("STITCHAI_ROOT", str(w.s.root))
    other = Workflow(w.s.root)
    for each in (w, other):
        each.version(drawing(), **OBJECTS)
    with services():
        # The same request sent twice is one job. Two tenants run side by side.
        mine, theirs = w.duplicate(), other.job()
        done = w.wait(mine), other.wait(theirs)
        for job in done:
            assert job["state"] == "SUCCEEDED", job
            assert job["number"] == 1
        # Cancelled while a worker is busy with it.
        w.version(drawing(6), **OBJECTS)
        stopped = w.job()
        reaches(w, stopped, ("RUNNING",))
        w.post("/jobs/" + stopped["id"] + "/cancel")
        assert w.wait(stopped)["state"] == "CANCELLED"
    a, b = (
        {f["name"]: f for f in each.get(f"/jobs/{job['id']}/artifacts")}
        for each, job in ((w, mine), (other, theirs))
    )
    # Equal artwork and settings give equal files, each tenant with a copy of its own.
    assert set(a) == set(b) and {"object_graph.json", "review.json"} <= set(a)
    assert a["design.stai"]["sha256"] == b["design.stai"]["sha256"]
    assert not {f["id"] for f in a.values()} & {f["id"] for f in b.values()}
    for each, job, files in ((other, mine, a), (w, theirs, b)):
        for name in ("", "/events", "/artifacts", "/results", "/approval"):
            each.call(f"/jobs/{job['id']}{name}", expected=404)
        for name in ("/cancel", "/retry"):
            each.call(f"/jobs/{job['id']}{name}", "POST", expected=404)
        for f in files.values():
            each.call(f"/artifacts/{f['id']}/download", expected=404)
    w.call(f"/jobs/{stopped['id']}/artifacts", expected=409)
    assert stored(w, mine) and not stored(w, stopped)


def test_a_killed_worker_is_replaced_and_leaves_one_result(w, monkeypatch):
    monkeypatch.setenv("STITCHAI_ROOT", str(w.s.root))
    one = Finished(w)
    replacement = None
    with services() as (worker, _):
        job = w.job()
        reaches(w, job, ("RUNNING",))
        replacement = interrupt(worker)
        time.sleep(0.4)
        with w.db.begin() as db:
            row = locked(db, UUID(job["id"]))
            assert row.state == "RUNNING"
            row.due = d.now()
        try:
            done = w.wait(job)
        finally:
            if replacement is not worker:
                replacement.kill()
                replacement.wait()
    assert done["state"] == "SUCCEEDED" and done["number"] == 2
    events = w.get(f"/jobs/{job['id']}/events")
    assert "WORKER_INTERRUPTED" in {e["error"] for e in events}
    files = w.get(f"/jobs/{job['id']}/artifacts")
    names = [f["name"] for f in files]
    assert len(names) == len(set(names))
    native = next(f for f in files if f["name"] == "design.stai")
    assert native["sha256"] == one.native


@pytest.mark.parametrize("way", ["clock", "signal"])
def test_a_slow_job_ends_at_the_limit_and_can_run_again(w, monkeypatch, way):
    w.version(drawing(), **OBJECTS)
    job = w.job()
    path = "/jobs/" + job["id"]
    with monkeypatch.context() as patch:
        if way == "clock":
            patch.setattr(w.s, "timeout", 0.3)
        else:
            # What Celery raises inside the running task on Linux.
            def busy(*args, **kw):
                raise SoftTimeLimitExceeded

            patch.setattr(jobs, "process", busy)
        # One more try, because the computer may have been busy. Then it stops.
        assert w.execute(job)["state"] == "QUEUED"
        last = w.execute(job)
        assert last["state"] == "FAILED" and last["error"] == "PROCESSING_TIMEOUT"
    w.call(path + "/artifacts", expected=409)
    assert not stored(w, job)
    w.post(path + "/retry")
    done = w.execute(job)
    assert done["state"] == "SUCCEEDED" and done["number"] == 3


def test_storage_that_fails_while_publishing_leaves_nothing_behind(w, monkeypatch):
    w.version(drawing(), **OBJECTS)
    job, save, written = w.job(), w.store.save, []

    def failing(key, data, mime):
        if key.endswith("review.json"):
            raise OSError("storage offline")
        written.append(key)
        return save(key, data, mime)

    with monkeypatch.context() as patch:
        patch.setattr(w.store, "save", failing)
        first = w.execute(job)
    assert first["state"] == "QUEUED" and written and not stored(w, job)
    done = w.execute(job)
    assert done["state"] == "SUCCEEDED" and done["number"] == 2
    names = [f["name"] for f in w.get(f"/jobs/{job['id']}/artifacts")]
    assert len(names) == len(set(names)) == len(stored(w, job))


@pytest.mark.parametrize("name", ["object_graph.json", "review.json", "design.stai"])
def test_a_damaged_file_is_refused_everywhere(w, name):
    """Nothing is shown from it, and no new version is built on it."""
    one = Finished(w)
    versions = len(w.get(w.project + "/versions"))
    edit = [
        dict(op="exclude", object=one.json("object_graph.json")["objects"][0]["id"])
    ]
    with w.db() as db:
        file = w.store.path(db.get(d.Artifact, UUID(one.files[name]["id"])).key)
    raw = file.read_bytes()
    file.write_bytes(raw[:-2] + b" }")
    one.read(name, expected=409)
    calls = {
        "object_graph.json": ("/objects", dict(edits=edit)),
        "review.json": ("/proposals/grow_marks", dict(accepted=True)),
        "design.stai": ("/approval", dict(approved=True)),
    }
    where, body = calls[name]
    body = dict(body, expected=one.native)
    if name == "design.stai":
        # An approval names a checksum. The damaged file itself is never handed out.
        w.post(one.path + where, **body)
        one.read(name, expected=409)
    else:
        w.call(one.path + where, "POST", json=body, expected=409)
    assert len(w.get(w.project + "/versions")) == versions
    file.write_bytes(raw)
    one.read(name)


def test_every_address_needs_a_signed_in_user(w):
    one = Finished(w)
    known = dict(
        job_id=one.job["id"],
        project_id=w.p,
        version_id=w.v,
        workspace_id=w.w,
        artifact_id=one.files["design.stai"]["id"],
    )
    del w.app.dependency_overrides[subject]
    seen, open_to_all = 0, set()
    for template, methods in w.app.openapi()["paths"].items():
        path = re.sub(r"{(\w+)}", lambda m: known.get(m[1], one.job["id"]), template)
        for method in methods:
            for headers in ({}, {"Authorization": "Bearer nobody.signed.this"}):
                r = w.client.request(method.upper(), path, headers=headers, json={})
                seen += 1
                if r.status_code not in (401, 503):
                    open_to_all.add((method, template, r.status_code))
                assert one.native not in r.text and w.p not in r.text
    assert seen > 50
    assert {p for _, p, _ in open_to_all} <= {"/health", "/ready"}, open_to_all


def test_oversized_requests_and_artwork_stop_early(w):
    one = Finished(w)
    many = [dict(op="exclude", object="line-000")] * 5000
    body = dict(edits=many, expected=one.native)
    r = w.client.post("/api/v1" + one.path + "/objects", json=body)
    assert r.status_code in (413, 422), r.text[:200]
    # Thousands of separate parts are refused with a clear reason, not a crash.
    from benchmark_phase11 import artwork

    w.version(artwork("fragmented"), **OBJECTS)
    job = w.execute(w.job())
    assert job["state"] in ("FAILED", "SUCCEEDED")
    if job["state"] == "FAILED":
        assert job["error"] == "RESOURCE_LIMIT_EXCEEDED"
    else:
        assert job["quality"] != "SUPPORTED" and job["machine"] == "REJECTED"
