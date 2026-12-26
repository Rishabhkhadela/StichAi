"""Bounded work: what a computer can carry, whose turn it is, and honest waiting times."""

import json
import time
from datetime import timedelta
from itertools import count
from types import SimpleNamespace
from uuid import UUID

import pytest
from stitchai_api import capacity, jobs
from stitchai_api import db as d
from stitchai_api.auth import subject
from stitchai_api.capacity import Waiting, choose, is_large, workers
from stitchai_api.config import Settings
from stitchai_api.jobs import locked, reconcile
from test_hosted_objects import OBJECTS, drawing
from workflow11 import Workflow


def test_workers_fit_into_memory_and_processors():
    cfg = Settings(concurrency=4)
    assert cfg.worker_memory_kib == 768 * 1024
    for memory, cpus, expected in (
        (4096, 8, 4),
        (4096, 3, 3),
        (2303, 8, 2),
        (1536, 8, 2),
        (1535, 8, 1),
        # One job must always be possible. The container limit still protects the rest.
        (300, 8, 1),
    ):
        assert workers(cfg, memory, cpus) == expected, (memory, cpus)
    # Nothing is started that was not asked for.
    assert workers(Settings(), 65536, 64) == 1
    budget = Settings(concurrency=4, memory_budget_mib=1600)
    assert workers(budget, cpus=8) == 2


def test_limits_of_a_container_are_read(tmp_path):
    root = str(tmp_path)
    (tmp_path / "memory.max").write_text("2147483648\n")
    (tmp_path / "cpu.max").write_text("150000 100000\n")
    assert capacity.memory_mib(root) == 2048 - capacity.RESERVE_MIB
    assert workers(Settings(concurrency=4), capacity.memory_mib(root), 8) == 2
    assert capacity.processors(root) == 1
    (tmp_path / "cpu.max").write_text("max 100000\n")
    assert capacity.processors(root) >= 1
    (tmp_path / "memory.max").write_text("max\n")
    whole = capacity.memory_mib(root)
    assert whole is None or whole > 0


def test_the_size_of_a_job_is_a_fixed_rule():
    big = 900 * 1024
    assert not is_large({}, big, 4000, 4000)
    assert not is_large({"interpretation": "regions"}, big, 4000, 4000)
    assert is_large({"interpretation": "objects"}, big, 1000, 1000)
    assert is_large({"interpretation": "auto"}, big, 1000, 1000)
    # Only the part inside the crop counts. A crop beyond the picture is the picture.
    small = {"interpretation": "objects", "crop": [0, 0, 100, 100]}
    assert not is_large(small, big, 1000, 1000)
    wide = {"interpretation": "objects", "crop": [-9, -9, 5000, 5000]}
    assert not is_large(wide, 30 * 1024, 1000, 1000)


def order(waiting, busy=(), **limits):
    return [j.id for j in choose(waiting, list(busy), **limits)]


def test_everybody_gets_a_turn():
    mine = [Waiting(k, "a") for k in range(12)]
    line = [*mine, Waiting("b", "b"), Waiting("c", "c")]
    assert order(line, active=2, service=3) == [0, "b", "c"]
    assert order(line, [("a", False)], active=2, service=3) == ["b", "c"]
    assert order(line, active=2) == [0, "b", "c", 1]
    assert order(line, active=0) == []
    assert order(line, [("x", False)] * 3, active=2, service=3) == []


def test_large_jobs_wait_for_each_other_and_let_small_ones_pass():
    line = [Waiting(1, "a", True), Waiting(2, "b", True), Waiting(3, "c")]
    assert order(line, active=2, service=4, large=1) == [1, 3]
    assert order(line, [("z", True)], active=2, service=4, large=1) == [3]
    assert order(line, active=2, service=4, large=2) == [1, 2, 3]


@pytest.fixture
def quiet(w):
    """No job of another test is waiting or running."""
    with w.db.begin() as db:
        J = d.DigitizingJob
        for j in db.query(J).filter(J.state.in_(("QUEUED", *jobs.ACTIVE))):
            j.state = "CANCELLED"
    return w


def another(w):
    """A second person at the same service, with artwork of their own."""
    other = Workflow(w.s.root)
    other.version()
    return other


def sends(w, **limits):
    sent = []
    reconcile(w.db, lambda id, number: sent.append(id), **limits)
    return sent


def change(w, job, **values):
    with w.db.begin() as db:
        row = locked(db, UUID(job["id"]))
        for key, value in values.items():
            setattr(row, key, value)


def begin(w, job, seconds=100):
    """The job is running somewhere, as far as the database knows."""
    with w.db.begin() as db:
        row = locked(db, UUID(job["id"]))
        row.number += 1
        db.add(d.JobAttempt(job_id=row.id, number=row.number))
        jobs.event(db, row, "RUNNING", "starting", 1)
        row.due = d.now() + timedelta(seconds=seconds)


def test_one_person_cannot_fill_the_service(quiet):
    w = quiet
    w.version()
    mine = [w.job()["id"] for _ in range(5)]
    other = another(w)
    theirs = other.job()["id"]
    assert sends(w, active=2, service=2) == [mine[0], theirs]
    # What was handed over holds its place, so nothing more follows.
    assert sends(w, active=2, service=2) == []
    assert sends(w, active=2, service=3) == [mine[1]]
    assert sends(w, active=2) == []
    # A copy that no worker took is sent again.
    change(w, dict(id=theirs), due=d.now())
    assert sends(w, active=2, service=3) == [theirs]


def test_more_workspaces_give_no_more_places(quiet, monkeypatch):
    w = quiet
    w.version()
    monkeypatch.setattr(w.s, "queued", 3)
    first = [w.job()["id"] for _ in range(2)]
    second = w.post("/workspaces", name="second")["id"]
    w.project = "/projects/" + w.post("/projects", name="p", workspace_id=second)["id"]
    w.version()
    third = w.job()["id"]
    assert w.job(expected=429)["code"] == "QUEUE_FULL"
    assert sends(w, active=2) == first
    w.post("/jobs/" + first[0] + "/cancel")
    assert w.job()["state"] == "QUEUED"
    assert third not in sends(w, active=1)


def test_a_full_service_says_so(quiet, monkeypatch):
    w = quiet
    w.version()
    monkeypatch.setattr(w.s, "service_queued", 1)
    key = "the same request"
    job = w.job(key)
    other = Workflow(w.s.root)
    other.version()
    monkeypatch.setattr(other.s, "service_queued", 1)
    refused = other.call(
        "/jobs",
        "POST",
        json=dict(version_id=other.v, export=True),
        headers={"Idempotency-Key": "k"},
        expected=503,
    )
    assert refused.json() == dict(code="SERVICE_BUSY", retryable=True)
    assert refused.headers["Retry-After"] == "60"
    # A repeated request is no new job. It finds the one that waits.
    assert w.job(key)["id"] == job["id"]
    assert w.execute(job)["state"] == "SUCCEEDED"
    assert other.job()["state"] == "QUEUED"


def test_only_one_large_job_at_a_time(quiet, monkeypatch):
    w = quiet
    # The drawing is tiny, so the rule is set to call it large.
    monkeypatch.setattr(capacity, "SMALL_BYTES", 10)
    w.version(drawing(), **OBJECTS)
    first, other = w.job(), Workflow(w.s.root)
    other.version(drawing(), **OBJECTS)
    second = other.job()
    other.version()
    small = other.job()
    ids = [first["id"], small["id"]]
    assert sends(w, active=2, service=4, large=1) == ids
    begin(w, first)
    # An old copy in the broker cannot start it either.
    assert other.execute(second)["state"] == "QUEUED"
    assert other.execute(small)["state"] == "SUCCEEDED"
    assert sends(w, active=2, service=4, large=1) == []
    w.post("/jobs/" + first["id"] + "/cancel")
    # Cancelled, but the worker is still busy with it.
    assert sends(w, active=2, service=4, large=1) == []
    change(w, first, due=d.now())
    assert sends(w, active=2, service=4, large=1) == [second["id"]]
    assert w.get("/jobs/" + first["id"])["state"] == "CANCELLED"
    done = other.execute(second)
    assert done["state"] == "SUCCEEDED" and done["number"] == 1


def test_waiting_and_running_are_two_figures(quiet, monkeypatch):
    w = quiet
    w.version()
    job = w.job()
    with w.db.begin() as db:
        event = db.query(d.JobEvent).filter_by(job_id=UUID(job["id"])).one()
        event.created = d.now() - timedelta(seconds=300)
    # Handing it over again and again must not shorten the time it waited.
    for _ in range(3):
        assert sends(w) == [job["id"]]
        change(w, job, due=d.now())
    # Five minutes in the queue are no part of the limit.
    assert w.s.timeout == 180
    assert w.execute(job)["state"] == "SUCCEEDED"
    results = w.get("/jobs/" + job["id"] + "/results")
    assert 300_000 <= results["queued_ms"] < 330_000
    assert 0 < results["duration_ms"] < 60_000
    with w.db() as db:
        attempt = db.query(d.JobAttempt).filter_by(job_id=UUID(job["id"])).one()
        assert attempt.queued_ms == results["queued_ms"]
    start = next(
        e for e in w.get("/jobs/" + job["id"] + "/events") if e["state"] == "RUNNING"
    )
    assert start["elapsed_ms"] == results["queued_ms"]

    from stitchai_api.operations import summary

    w.job()
    facts = json.loads(json.dumps(summary(w.s)))
    assert facts["longest_queued_s"] >= 300 and facts["mean_queued_s"] > 0
    assert 0 <= facts["oldest_waiting_s"] < 60 and facts["active_large"] == 0
    assert facts["mean_ended_attempt_s"] < 300


def test_a_large_job_that_ran_out_of_time_is_not_repeated(quiet, monkeypatch):
    w = quiet
    monkeypatch.setattr(capacity, "SMALL_BYTES", 10)
    w.version(drawing(), **OBJECTS)
    job = w.job()
    with monkeypatch.context() as patch:
        patch.setattr(w.s, "timeout", 0.3)
        last = w.execute(job)
    assert last["state"] == "FAILED" and last["number"] == 1
    assert last["error"] == "PROCESSING_TIMEOUT"
    # A person may still ask for it.
    w.post("/jobs/" + job["id"] + "/retry")
    assert w.execute(job)["state"] == "SUCCEEDED"


def test_a_repeat_after_trouble_counts_as_large(quiet):
    w = quiet
    w.version()
    job = w.job()
    begin(w, job, seconds=-1)
    assert sends(w) == []
    with w.db() as db:
        row = db.get(d.DigitizingJob, UUID(job["id"]))
        assert row.state == "QUEUED" and row.large and not row.sent
    # Lost once more, it stops.
    begin(w, job, seconds=-1)
    sends(w)
    last = w.get("/jobs/" + job["id"])
    assert last["state"] == "FAILED" and last["error"] == "WORKER_INTERRUPTED"


def test_a_job_without_enough_memory_is_not_repeated(quiet, monkeypatch):
    w = quiet
    w.version()

    def hungry(*args, **kw):
        raise MemoryError("Unable to allocate 9 GiB")

    monkeypatch.setattr(jobs, "process", hungry)
    last = w.execute(w.job())
    assert last["state"] == "FAILED" and last["number"] == 1
    assert last["error"] == "RESOURCE_LIMIT_EXCEEDED"


def test_places_are_given_away_one_after_another(quiet):
    """Two dispatchers at once hand over no more than the service allows."""
    from concurrent.futures import ThreadPoolExecutor

    w = quiet
    w.version()
    for _ in range(3):
        w.job()
    other = another(w)
    for _ in range(3):
        other.job()
    with ThreadPoolExecutor(4) as pool:
        sent = list(pool.map(lambda _: sends(w, active=2, service=3), range(4)))
    ids = [id for part in sent for id in part]
    assert len(ids) == len(set(ids)) == 3


def test_later_settings_reach_the_dispatcher(monkeypatch):
    from stitchai_api import worker

    seen, turns = [], count()
    monkeypatch.setattr(worker, "reconcile", lambda *a: seen.append(a[2:]))
    monkeypatch.setattr(
        worker,
        "Redis",
        SimpleNamespace(
            from_url=lambda *a, **k: SimpleNamespace(
                llen=lambda q: 100 * next(turns), setex=lambda *a: None
            )
        ),
    )

    class Enough(Exception):
        pass

    def stop(seconds):
        if len(seen) == 2:
            raise Enough

    monkeypatch.setattr(time, "sleep", stop)
    monkeypatch.setattr(
        worker, "cfg", Settings(active=2, service_active=3, large_active=1)
    )
    with pytest.raises(Enough):
        worker.dispatch()
    # With a full broker nothing new is handed over, but lost work is still found.
    assert seen == [(2, 3, 1), (0, 3, 1)]


def test_a_person_never_sees_or_stops_the_jobs_of_another(quiet):
    w = quiet
    w.version()
    job = w.job()
    other = another(w)
    for path in ("", "/events", "/results"):
        other.call("/jobs/" + job["id"] + path, expected=404)
    other.call("/jobs/" + job["id"] + "/cancel", "POST", expected=404)
    assert w.get("/jobs/" + job["id"])["state"] == "QUEUED"
    assert w.app.dependency_overrides[subject]() != other.user
