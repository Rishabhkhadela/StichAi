"""Isolated integration harness. Never loaded by the application."""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from stitchai_api.auth import subject
from stitchai_api.config import Settings
from stitchai_api.jobs import run
from stitchai_api.main import create_app
from stitchai_api.pipeline import Image, png


class Workflow:
    def __init__(self, root=None):
        self.s = Settings(**({"root": root} if root else {}))
        assert self.s.env == "test" and self.s.provider == "local"
        self.app = create_app(self.s)
        self.db = self.app.state.sessions
        self.store = self.app.state.storage
        self.user = uuid4()
        self.app.dependency_overrides[subject] = lambda: self.user
        self.client = TestClient(self.app)
        self.latency = {}
        self.w = self.post("/workspaces", name="test")["id"]
        self.p = self.post("/projects", name="test", workspace_id=self.w)["id"]
        self.project = "/projects/" + self.p

    def call(self, path, method="GET", expected=None, **kw):
        start = time.perf_counter()
        r = self.client.request(
            method,
            "/api/v1" + path if path not in ("/health", "/ready") else path,
            **kw,
        )
        metric = (
            method
            + " "
            + (
                path
                if path in ("/health", "/ready", "/projects", "/jobs")
                else "upload"
                if path.endswith("/uploads")
                else "status"
                if path.startswith("/jobs/") and path.count("/") == 2
                else "other"
            )
        )
        self.latency.setdefault(metric, []).append(
            round((time.perf_counter() - start) * 1000, 3)
        )
        assert r.status_code == expected if expected else r.is_success, (
            path,
            r.status_code,
            r.text[:300],
        )
        return r

    def post(self, path, **kw):
        return self.call(path, "POST", json=kw).json()

    def get(self, path):
        return self.call(path).json()

    def version(self, data=None, **config):
        self.src = self.call(
            self.project + "/uploads",
            "POST",
            content=data
            if data is not None
            else png(Image.new("RGBA", (120, 16), "red")),
        ).json()
        self.v = self.post(
            self.project + "/versions", source_id=self.src["id"], config=config
        )["id"]
        return self.v

    def job(self, key=None, export=True, expected=202):
        self.request = dict(version_id=self.v, export=export)
        return self.call(
            "/jobs",
            "POST",
            json=self.request,
            headers={"Idempotency-Key": key or str(uuid4())},
            expected=expected,
        ).json()

    def duplicate(self):
        key = str(uuid4())
        with ThreadPoolExecutor(2) as pool:
            jobs = list(pool.map(self.job, [key, key]))
        assert jobs[0]["id"] == jobs[1]["id"]
        return jobs[0]

    def execute(self, j):
        run(self.db, self.s, self.store, UUID(j["id"]))
        return self.get("/jobs/" + j["id"])

    def wait(self, j):
        for i in range(400):
            result = self.get("/jobs/" + j["id"])
            if result["state"] in ("FAILED", "CANCELLED", "SUCCEEDED"):
                return result
            time.sleep(0.1)
        raise TimeoutError


# Production workers run on Linux, where every task has its own process. Windows has
# no such pool, so tests there use threads. Hard time limits are a Linux feature.
POOL = ["-P", "threads"] if sys.platform == "win32" else []


def start_worker():
    command = "celery -A stitchai_api.worker:app worker -c 2".split()
    quiet = ["--without-mingle", "--without-gossip", "-l", "WARNING"]
    return subprocess.Popen([sys.executable, "-m", *command, *quiet, *POOL])


def interrupt(worker):
    """Kill the process that runs the task. Return the worker that is alive after it."""
    if POOL:
        worker.kill()
        worker.wait()
        return start_worker()
    import psutil

    for child in psutil.Process(worker.pid).children():
        child.kill()
    return worker


@contextmanager
def services():
    assert Settings().env == "test"
    from redis import Redis
    from stitchai_api.worker import app, cfg, url

    worker = start_worker()
    dispatcher = subprocess.Popen([sys.executable, "-m", "stitchai_api.worker"])
    try:
        # A Celery pong does not establish dispatcher readiness. Wait for the
        # actual broker heartbeat checked by the API before exposing the pair.
        with Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) as broker:
            # Cold imports and process creation can take much longer than
            # a broker round trip. Bound startup separately from job time.
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if worker.poll() is not None or dispatcher.poll() is not None:
                    raise RuntimeError("test service exited during startup")
                if app.control.ping(timeout=0.4) and broker.exists(
                    "dispatcher:" + cfg.queue
                ):
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("worker or dispatcher not responding")
        yield worker, dispatcher
    finally:
        for p in [dispatcher, worker]:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
