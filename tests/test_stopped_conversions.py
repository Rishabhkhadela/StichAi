"""Studio tells apart why a conversion stopped, from recorded facts only."""

import json
import os
import signal
import subprocess
import sys
import time

import pytest

from services.local import studio_runtime as runtime
from services.local.standalone import Store
from tests.test_local123 import artwork, client, submit


def run(*extra, code=None, started=True):
    events = [dict(kind="queued"), dict(kind="starting"), dict(kind="spawn")]
    if started:
        events.append(dict(kind="started"))
    events.append(dict(kind="heartbeat", peak_kib=204800))
    events += extra
    if code is not None:
        events.append(dict(kind="exit", code=code))
    return events


CASES = [
    ("cancelled", "cancelled", run(code=1), "cancelled"),
    (
        "failed",
        "INTERRUPTED",
        run(dict(kind="stopping", reason="INTERRUPTED"), code=1),
        "studio_closed",
    ),
    (
        "failed",
        "INTERRUPTED",
        run(dict(kind="interrupted", reason="startup recovery")),
        "studio_ended",
    ),
    ("failed", "TIMEOUT", run(code=-15), "time_limit"),
    (
        "failed",
        "MemoryError",
        run(dict(kind="exception", exception="MemoryError"), code=0),
        "out_of_memory",
    ),
    (
        "failed",
        "CONVERSION_ERROR",
        run(dict(kind="exception", exception="_ArrayMemoryError"), code=0),
        "out_of_memory",
    ),
    ("failed", "WORKER_INTERRUPTED", run(code=0xC0000017), "out_of_memory"),
    ("failed", "RESOURCE_LIMIT_EXCEEDED", run(code=0), "design_too_large"),
    ("failed", "WORKER_INTERRUPTED", run(code=0xC0000005), "worker_crash"),
    ("failed", "WORKER_INTERRUPTED", run(code=-11), "worker_crash"),
    ("failed", "WORKER_INTERRUPTED", run(code=7), "worker_crash"),
    ("failed", "WORKER_INTERRUPTED", run(code=1), "worker_ended"),
    ("failed", "WORKER_INTERRUPTED", run(code=-9), "worker_ended"),
    (
        "failed",
        "WORKER_INTERRUPTED",
        run(code=3, started=False),
        "worker_not_started",
    ),
    (
        "failed",
        "WORKER_INTERRUPTED",
        run(dict(kind="parent_exception", exception="OSError", winerror=112)),
        "disk_full",
    ),
    (
        "failed",
        "WORKER_INTERRUPTED",
        run(dict(kind="parent_exception", exception="PermissionError", winerror=32)),
        "file_locked",
    ),
    (
        "failed",
        "CONVERSION_ERROR",
        run(dict(kind="exception", exception="ValueError"), code=0),
        "conversion_error",
    ),
    ("failed", "WORKER_INTERRUPTED", run(code=0), "unknown"),
]


@pytest.mark.parametrize("status,stage,events,cause", CASES)
def test_each_reason_has_its_own_message(status, stage, events, cause):
    found = runtime.explain(status, stage, events)
    assert found["cause"] == cause
    assert (found["title"], found["advice"]) == runtime.CAUSES[cause]


def test_messages_are_different_and_a_finished_job_has_none():
    assert len({t for t, _ in runtime.CAUSES.values()}) == len(runtime.CAUSES)
    assert runtime.explain("done", "complete", run(code=0)) is None
    assert runtime.explain("running", "stitches", run()) is None


def test_only_the_last_start_counts():
    before = run(dict(kind="exception", exception="MemoryError"), code=0)
    after = run(code=0xC0000005)
    found = runtime.explain("failed", "WORKER_INTERRUPTED", before + after)
    assert found["cause"] == "worker_crash"
    assert found["exit_code_hex"] == "0xC0000005"


def until(check, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = check()
        if found:
            return found
        time.sleep(0.05)
    raise AssertionError("no answer in time")


def started(store, key):
    for e in store.sql("SELECT kind,info FROM worker_events WHERE job=?", (key,)):
        if e["kind"] == "started":
            return json.loads(e["info"])["pid"]
    return None


def end(pid):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/PID", str(pid)], check=True, capture_output=True
        )
    else:
        os.kill(pid, signal.SIGKILL)


def stopped(c, key):
    return c.get(f"/api/jobs/{key}/diagnostics").json()["stopped"]


def test_a_worker_that_is_ended_from_outside(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        key = submit(c, artwork("multi")).json()["id"]
        end(until(lambda: started(store, key)))
        until(lambda: store.get(key)["status"] == "failed")
        assert stopped(c, key)["cause"] == "worker_ended"
        assert not (tmp_path / (key + ".out")).exists()
        # The same artwork converts again afterwards.
        again = c.post(f"/api/jobs/{key}/retry").json()
        done = until(
            lambda: store.get(again["id"])["status"] in ("done", "failed"), 120
        )
        assert done and store.get(again["id"])["status"] == "done"


def test_closing_studio_is_not_a_crash(tmp_path):
    store = Store(tmp_path)
    with client(store) as c:
        key = submit(c, artwork("multi")).json()["id"]
        until(lambda: started(store, key))
    with client(Store(tmp_path)) as c:
        assert stopped(c, key)["cause"] == "studio_closed"


LOST = """
import sys, time
from pathlib import Path
from services.local.standalone import Store
from tests.test_local123 import artwork, Design

if __name__ == "__main__":
    store = Store(Path(sys.argv[1]))
    key = store.enqueue("lost", artwork("multi"), Design())["id"]
    store.thread.start()
    print(key, flush=True)
    time.sleep(60)
"""


def test_a_lost_studio_is_reported_after_the_restart(tmp_path):
    script, work = tmp_path / "lost_studio.py", tmp_path / "work"
    script.write_text(LOST)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = [root, *(p for p in sys.path if p)]
    studio = subprocess.Popen(
        [sys.executable, str(script), str(work)],
        stdout=subprocess.PIPE,
        text=True,
        env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
        cwd=root,
    )
    try:
        key = studio.stdout.readline().strip()
        store = Store(work)
        until(lambda: started(store, key))
    finally:
        studio.kill()
        studio.wait()
        studio.stdout.close()
    with client(Store(work)) as c:
        found = stopped(c, key)
    assert found["cause"] == "studio_ended"
    assert found["can_convert_again"]
