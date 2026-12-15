"""Portable controller. Run with Python 3.12. No hosted credentials needed."""

import argparse
import json
import os
import platform
import struct
import secrets
import re
import sqlite3
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for folder in [
    "packages/embroidery-engine/src",
    "packages/shared-schemas/src",
    "services/api",
    "services/local",
]:
    sys.path.insert(0, str(REPO / folder))
for k in list(os.environ):
    if k.startswith(("STITCHAI_", "NEXT_PUBLIC_SUPABASE_")) and k not in (
        "STITCHAI_SKETCH_PROVIDER",
        "STITCHAI_LOCAL_DIR",
        "STITCHAI_LOCAL_PORT",
    ):
        del os.environ[k]
os.environ["OPENBLAS_NUM_THREADS"] = "1"


class WorkspaceBusy(SystemExit):
    """Raised only for a held or unavailable application lock."""


class LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise OSError("Unexpected redirect from Studio")


def require_owner(root):
    # Never send the saved token to a recycled port after a crash.
    try:
        with exclusive(root):
            raise SystemExit("Stale Studio session. Start Studio again.")
    except WorkspaceBusy:
        return


def preflight():
    # Redirected Windows terminals may use a legacy code page. Preserve paths
    # internally and escape only characters unavailable in that stream.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    if sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise SystemExit("Use 64-bit Python 3.12. Check py -3.12 -V and py -0p.")
    print(
        platform.system(),
        platform.machine(),
        "Python",
        platform.python_version(),
        sys.executable,
    )


def runtime_check():
    from importlib.metadata import PackageNotFoundError, version

    missing = []
    for line in (REPO / "services/local/runtime.lock").read_text().splitlines():
        pin, _, condition = line.partition(";")
        if not pin.strip() or (condition and os.name != "nt"):
            continue
        package, required = pin.strip().split("==")
        try:
            if version(package) != required:
                missing.append(package)
        except PackageNotFoundError:
            missing.append(package)
    if missing:
        raise SystemExit(
            "Incomplete Studio runtime ("
            + ", ".join(missing)
            + "). Run setup with this data folder."
        )


@contextmanager
def exclusive(root):
    with (root / "studio.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise WorkspaceBusy("This workspace is already open or locked") from e
        yield


def session_state(root):
    file = root / "session.json"
    try:
        if file.is_symlink() or file.stat().st_size > 256:
            raise ValueError
        port, token = json.loads(file.read_bytes())
        if (
            type(port) is not int
            or not 1024 <= port <= 65535
            or not isinstance(token, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
        ):
            raise ValueError
        return port, token
    except (ValueError, TypeError, OSError) as e:
        raise SystemExit("Invalid or missing local session. Start Studio again.") from e


def request(port, path, token):
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/" + path,
        headers={"Authorization": "Bearer " + token},
        method="POST" if path == "stop" else "GET",
    )
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly()).open(
        req, timeout=2
    ) as r:
        return r.status


def serve(root, port, pending, auto):
    import uvicorn
    from standalone import Store, create_local, sharing_retry

    token = secrets.token_urlsafe(32)
    store = Store(root, pending=pending)
    app = create_local(store, token, port, lambda: setattr(server, "should_exit", True))
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            proxy_headers=False,
            access_log=False,
            limit_concurrency=16,
            timeout_keep_alive=3,
            ws="none",
        )
    )
    session = root / "session.json"
    announced = threading.Event()

    def remove(file):
        sharing_retry(lambda: file.unlink(missing_ok=True))

    remove(session)
    remove(root / "session.pending")

    def ready():
        for _ in range(450):
            time.sleep(0.1)
            if server.should_exit:
                return
            if server.started:
                try:
                    if request(port, "ready", token) != 200:
                        continue
                except OSError:
                    continue
                # Publish a complete private session record even on slow file systems.
                pending_file = root / "session.pending"
                try:
                    with pending_file.open("x") as f:
                        json.dump([port, token], f)
                    sharing_retry(os.replace, pending_file, session)
                    announced.set()
                except OSError:
                    server.should_exit = True
                    return
                if auto:
                    webbrowser.open(f"http://127.0.0.1:{port}/#{token}")
                print(
                    "Studio ready. Use the opened tab or run local.py open.", flush=True
                )
                return
        server.should_exit = True

    watcher = threading.Thread(target=ready, daemon=True)
    watcher.start()
    try:
        server.run()
    finally:
        server.should_exit = True
        watcher.join(3)
        remove(session)
        remove(root / "session.pending")
    if not announced.is_set():
        raise SystemExit(
            "Studio could not confirm worker readiness or publish its local session. Check disk access, then restart."
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["doctor", "setup", "init", "start", "open", "stop"]
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(
            os.getenv(
                "STITCHAI_LOCAL_DIR",
                Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share"))
                / "StitchAI",
            )
        ),
    )
    parser.add_argument(
        "--port", type=int, default=os.getenv("STITCHAI_LOCAL_PORT", "8765")
    )
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--pending", type=int, choices=[1, 2], default=1)
    parser.add_argument("--no-browser", action="store_true")
    a = parser.parse_args()
    if not 1024 <= a.port <= 65535:
        parser.error("Invalid port")
    preflight()
    root = a.root.expanduser().resolve()
    if root.is_relative_to(REPO):
        parser.error("Select an application directory outside the repository")
    if os.name != "nt":
        os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    py = root / (
        "runtime/Scripts/python.exe" if os.name == "nt" else "runtime/bin/python"
    )
    if a.action in ["stop", "open"]:
        state = root / "session.json"
        if not state.exists():
            raise SystemExit("No active Studio session")
        port, token = session_state(root)
        require_owner(root)
        if a.action == "stop":
            request(port, "stop", token)
            for _ in range(200):
                if not state.exists():
                    print("Studio stopped")
                    return
                time.sleep(0.1)
            raise SystemExit(
                "Shutdown still pending. Wait for Studio to exit before backing up."
            )
        elif request(port, "ready", token) == 200:
            webbrowser.open(f"http://127.0.0.1:{port}/#{token}")
        return
    if (
        a.action == "start"
        and Path(sys.prefix).resolve() != (root / "runtime").resolve()
    ):
        if not py.exists():
            raise SystemExit("Run setup first")
        raise SystemExit(
            subprocess.call(
                [str(py), "-I", str(Path(__file__).resolve()), *sys.argv[1:]]
            )
        )
    with exclusive(root):
        if a.action in ("doctor", "setup", "start"):
            with socket.socket() as sock:
                if os.name != "nt":
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.bind((a.host, a.port))
                except OSError as e:
                    raise SystemExit(
                        f"Loopback port {a.port} unavailable. Close the other session or use --port 8877."
                    ) from e
            free = shutil.disk_usage(root).free
            if free < (1024 if a.action != "start" else 300) * 1024**2:
                raise SystemExit("Insufficient free disk space")
            print(
                "Loopback port available",
                a.port,
                "Python",
                sys.version.split()[0],
                "Free MiB",
                free // 1024**2,
            )
        if a.action in ("doctor", "setup"):
            npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
            if not npm or not shutil.which("node"):
                raise SystemExit("Install Node 22 or 24 with npm")
            v = subprocess.check_output(["node", "-v"], text=True).strip()
            if int(v.split(".")[0][1:]) not in (22, 24):
                raise SystemExit("Use Node 22 or 24")
            print(
                "Node",
                v,
                "npm",
                subprocess.check_output([npm, "-v"], text=True).strip(),
            )
            if a.action == "doctor":
                return
            subprocess.run(
                [sys.executable, "-m", "venv", str(root / "runtime")], check=True
            )
            subprocess.run(
                [
                    str(py),
                    "-m",
                    "pip",
                    "install",
                    "-r",
                    str(REPO / "services/local/runtime.lock"),
                ],
                check=True,
            )
            for args in [["ci", "--ignore-scripts", "--no-audit"], ["run", "build"]]:
                subprocess.run([npm, *args], cwd=REPO / "apps/local", check=True)
            from_cmd = (
                "import sys; sys.path[:0]=%r;from standalone import Store;from pathlib import Path; Store(Path(sys.argv[1]))"
                % sys.path[:4]
            )
            subprocess.run([str(py), "-c", from_cmd, str(root)], check=True)
        elif a.action == "init":
            from standalone import Store

            Store(root)
        else:
            runtime_check()
            if not (REPO / "apps/local/playback.js").exists():
                raise SystemExit("Run setup first")
            serve(root, a.port, a.pending, not a.no_browser)


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"Setup or dependency check failed ({error.returncode}). Check Python, Node, npm and package network access."
        ) from None
    except ImportError:
        raise SystemExit(
            "Runtime packages unavailable. Run setup with this private data directory."
        ) from None
    except sqlite3.DatabaseError:
        raise SystemExit(
            "Workspace database is unavailable or corrupt. Stop Studio and restore a verified backup."
        ) from None
    except PermissionError:
        raise SystemExit(
            "Access denied. Select a private writable --root directory."
        ) from None
    except (OSError, ValueError):
        raise SystemExit(
            "Studio session or storage unavailable. Check the workspace and run doctor."
        ) from None
