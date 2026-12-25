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
        application="13.2",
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


def free_memory():
    """Free physical memory in MiB, or None when the system does not say."""
    with suppress(Exception):
        if os.name == "nt":
            import ctypes as c

            class Status(c.Structure):
                _fields_ = [
                    ("length", c.c_ulong),
                    ("load", c.c_ulong),
                    ("total", c.c_ulonglong),
                    ("free", c.c_ulonglong),
                    ("others", c.c_ulonglong * 5),
                ]

            info = Status()
            info.length = c.sizeof(info)
            if c.windll.kernel32.GlobalMemoryStatusEx(c.byref(info)):
                return info.free // 2**20
        else:
            text = Path("/proc/meminfo").read_text()
            return int(re.search(r"MemAvailable:\s+(\d+)", text)[1]) // 1024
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


# Exit codes with a known meaning. Windows reports them as unsigned NTSTATUS values.
NO_MEMORY = {0xC0000017, 0xC000012D}
ENDED_FROM_OUTSIDE = {1, -9, -15, 0xC000013A, 0x40010004}
# Signals of a broken program on Linux and macOS.
CRASHED = {-4, -6, -7, -8, -11}
DISK_FULL = {28, 112, 39}
LOCKED = {5, 13, 32, 33}

CAUSES = {
    "cancelled": (
        "You cancelled this conversion.",
        "Nothing was published. Convert again when you want.",
    ),
    "studio_closed": (
        "Studio was closed while this conversion was running.",
        "Your artwork and settings are safe. Convert again.",
    ),
    "studio_ended": (
        "Studio ended without being closed while this conversion was running.",
        "This happens after a power loss, a restart of Windows or when the Studio "
        "window is ended. Your artwork and settings are safe. Convert again.",
    ),
    "time_limit": (
        "This conversion took longer than the time limit.",
        "Use a smaller design or fewer colors, or close other heavy programs and "
        "convert again.",
    ),
    "out_of_memory": (
        "The computer had too little free memory for this conversion.",
        "Close other programs, or use a smaller design or picture. Then convert again.",
    ),
    "design_too_large": (
        "This design has more parts than Studio can convert at once.",
        "Use fewer colors, leave small parts out, or divide the artwork.",
    ),
    "worker_crash": (
        "The conversion program crashed.",
        "Convert again. If it happens again with this artwork, save the diagnostic "
        "report. The same artwork usually crashes at the same place.",
    ),
    "worker_ended": (
        "Something outside Studio ended the conversion program.",
        "This can be Task Manager, security software or Windows itself. Check "
        "whether a program blocked it, then convert again.",
    ),
    "worker_not_started": (
        "The conversion program did not start.",
        "Security software may block it, or the installation is damaged. Run the "
        "Windows smoke test in a separate folder.",
    ),
    "disk_full": (
        "The disk is full.",
        "Free some disk space, then convert again.",
    ),
    "file_locked": (
        "Another program kept a result file open.",
        "Pause file sync or virus scanning for the Studio folder, then convert again.",
    ),
    "older_reading": (
        "The saved changes belong to an older reading of this artwork.",
        "Studio now reads the artwork differently, so the changes could touch the "
        "wrong places. Convert the artwork again, then repeat them.",
    ),
    "several_artworks": (
        "This picture holds several separate artworks.",
        "Enter the number of the artwork you want in the design settings.",
    ),
    "cloth_color": (
        "The picture has no area with the color named as cloth or surroundings.",
        "Pick the color from the picture itself, or leave it to StitchAI.",
    ),
    "conversion_error": (
        "This artwork could not be converted.",
        "Nothing was published. Try another color limit, or save the diagnostic "
        "report.",
    ),
    "unknown": (
        "The conversion stopped, and Studio has no record of the reason.",
        "Save the diagnostic report, then convert again.",
    ),
}


def explain(status, stage, events):
    """Why a conversion stopped, from recorded facts only. None while it did not."""
    if status not in ("failed", "cancelled"):
        return None
    begin = max((i for i, e in enumerate(events) if e["kind"] == "starting"), default=0)
    events = events[begin:]
    kinds = {e["kind"] for e in events}
    code = next((e.get("code") for e in events[::-1] if e["kind"] == "exit"), None)
    errors = [e for e in events if e.get("exception")]
    names = {e["exception"] for e in errors}
    numbers = {v for e in errors for v in (e.get("errno"), e.get("winerror")) if v}
    peak = max((e.get("peak_kib") or 0 for e in events), default=0)

    if status == "cancelled":
        cause = "cancelled"
    elif stage == "INTERRUPTED":
        # Closing Studio writes a stop event. A lost Studio could not write one.
        orderly = any(
            e["kind"] in ("stopping", "withheld") and e.get("reason") == "INTERRUPTED"
            for e in events
        )
        cause = "studio_closed" if orderly else "studio_ended"
    elif stage == "TIMEOUT":
        cause = "time_limit"
    elif any("MemoryError" in n for n in names) or code in NO_MEMORY:
        cause = "out_of_memory"
    elif stage == "STALE_REGION_SELECTION":
        cause = "older_reading"
    elif stage == "CHOOSE_ONE_ARTWORK":
        cause = "several_artworks"
    elif stage == "CLOTH_COLOR_NOT_FOUND":
        cause = "cloth_color"
    elif "RESOURCE" in stage.upper():
        cause = "design_too_large"
    elif numbers & DISK_FULL:
        cause = "disk_full"
    elif stage == "WORKER_INTERRUPTED":
        if code in ENDED_FROM_OUTSIDE and not errors:
            # Task Manager and most tools end a program with one of these codes.
            cause = "worker_ended"
        elif code in CRASHED or (code or 0) >= 0xC0000000:
            cause = "worker_crash"
        elif numbers & LOCKED:
            cause = "file_locked"
        elif errors:
            cause = "conversion_error"
        elif "started" not in kinds and "starting" in kinds:
            cause = "worker_not_started"
        elif code:
            cause = "worker_crash"
        else:
            cause = "unknown"
    else:
        cause = "conversion_error"
    title, advice = CAUSES[cause]
    return dict(
        cause=cause,
        title=title,
        advice=advice,
        exit_code=code,
        exit_code_hex=None if not code or code < 0 else f"0x{code:08X}",
        peak_memory_mb=round(peak / 1024) if peak else None,
        can_convert_again=cause
        not in ("design_too_large", "older_reading", "several_artworks", "cloth_color"),
    )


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
            ch.send(("heartbeat", dict(peak_kib=memory(), free_mib=free_memory())))

    try:
        ch.send(("started", dict(pid=os.getpid(), parent=os.getppid(), **identity())))
        ch.send(("heartbeat", dict(peak_kib=memory(), free_mib=free_memory())))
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
