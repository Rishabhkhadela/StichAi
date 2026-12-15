"""Allowlisted worker telemetry. Never serialize exception messages or job payloads."""

import json
import os
import platform
import re
import sys
import threading
import time
from contextlib import suppress
from importlib.metadata import version
from pathlib import Path


def identity():
    root = Path(__file__).resolve().parents[2]
    commit = None
    for file in [root / ".git/HEAD", root / "BUILD_COMMIT"]:
        with suppress(OSError):
            ref = file.read_text().strip()
            if ref.startswith("ref: refs/heads/") and ".." not in ref:
                ref = (root / ".git" / ref[5:]).read_text().strip()
            if re.fullmatch("[0-9a-f]{40}", ref):
                commit = ref
                break
    return dict(
        application="13.1",
        commit=commit,
        python=platform.python_version(),
        bits=64 if sys.maxsize > 2**32 else 32,
        executable=("<runtime>/" if sys.prefix != sys.base_prefix else "<system>/")
        + Path(sys.executable).name,
        system=platform.system(),
        release=platform.release(),
        architecture=platform.machine(),
        isolated=sys.flags.isolated,
        dependencies={
            k: version(k)
            for k in ("Pillow", "numpy", "shapely", "fastapi", "pydantic", "uvicorn")
        },
    )


def memory():
    with suppress(Exception):
        if os.name == "nt":
            import ctypes as c

            class Counters(c.Structure):
                _fields_ = [
                    ("cb", c.c_ulong),
                    ("faults", c.c_ulong),
                    ("peak", c.c_size_t),
                    ("remaining", c.c_size_t * 7),
                ]

            info = Counters()
            info.cb = c.sizeof(info)
            if c.windll.psapi.GetProcessMemoryInfo(
                c.c_void_p(-1), c.byref(info), info.cb
            ):
                return info.peak // 1024
        else:
            import resource

            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // (
                1024 if sys.platform == "darwin" else 1
            )
    return None


def failure(exc):
    frames = []
    tb = exc.__traceback__
    while tb:
        code = tb.tb_frame.f_code
        frames.append([Path(code.co_filename).name, code.co_name, tb.tb_lineno])
        tb = tb.tb_next
    return dict(
        exception=type(exc).__name__,
        errno=getattr(exc, "errno", None),
        winerror=getattr(exc, "winerror", None),
        trace=frames[-18:],
    )


def event(store, key, kind, **info):
    try:
        store.sql(
            "INSERT INTO worker_events VALUES(?,?,?,?)",
            (key, time.time(), kind, json.dumps(info)),
        )
    except Exception:
        print("Studio diagnostic write unavailable", file=sys.stderr)


def launch(root, key, settings, pipe, cancel, expected):
    """Import conversion modules after establishing the child diagnostic channel."""
    done = threading.Event()
    lock = threading.Lock()

    class Channel:
        def send(self, msg):
            with lock:
                pipe.send(msg)

        def close(self):
            done.set()

    ch = Channel()

    def pulse():
        while not done.wait(3):
            ch.send(("heartbeat", dict(peak_kib=memory())))

    try:
        ch.send(("started", dict(pid=os.getpid(), parent=os.getppid(), **identity())))
        ch.send(("heartbeat", dict(peak_kib=memory())))
        threading.Thread(target=pulse, daemon=True).start()
        if __package__:
            from .standalone import convert
        else:
            from standalone import convert
        convert(root, key, settings, ch, cancel, expected, diagnostics=True)
    except Exception as exc:
        ch.send(("exception", failure(exc)))
        ch.send(("error", "WORKER_INTERRUPTED"))
    finally:
        done.set()
        with lock:
            pipe.close()
