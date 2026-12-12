"""Isolated recovery drill. Creates a fresh private cluster and bucket in a temp directory."""

import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx
import psutil
from stitchai_engine.dst_reader import decode
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.stai import parse, verify

OUT = Path("outputs/phase12.1")
OUT.mkdir(exist_ok=True, parents=True)


def write(n, r):
    (OUT / (n + ".json")).write_text(json.dumps(r, indent=2))
    print(n, flush=True)


def wait(fn, seconds=45):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        try:
            result = fn()
            if result:
                return result
        except (httpx.TransportError, ConnectionError):
            pass
        time.sleep(0.12)
    raise TimeoutError("service or job not ready")


def drill(tmp):
    if os.geteuid() == 0:
        raise RuntimeError("Run as a non-root user")
    for port in (8000, 55432, 56379):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    user = secrets.token_hex(16)
    root = tmp / "storage"
    pg = tmp / "pg"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("STITCHAI_", "STUDIO_", "PG"))
    }
    env.update(
        STITCHAI_ENV="test",
        STITCHAI_ROOT=str(root),
        STITCHAI_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:55432/postgres",
        STITCHAI_REDIS_URL="redis://127.0.0.1:56379/0",
        STUDIO_BROWSER_TEST=user,
        STUDIO_RECOVERY_SUBJECT=str(uuid4()),
        STITCHAI_ACTIVE="1",
        STITCHAI_CONCURRENCY="1",
        OPENBLAS_NUM_THREADS="1",
        PGHOST="127.0.0.1",
        PGPORT="55432",
        PGUSER="postgres",
        PGDATABASE="postgres",
    )

    def run(*args):
        return sp.check_output(args, env=env, text=True)

    def sql(query, db="postgres"):
        return run(
            "psql", "-X", "-At", "-v", "ON_ERROR_STOP=1", "-d", db, "-c", query
        ).strip()

    def startpg():
        run(
            "pg_ctl",
            "-D",
            pg,
            "-l",
            tmp / "postgres.log",
            "-o",
            "-k '' -h 127.0.0.1 -p 55432",
            "start",
        )

    def stoppg():
        run("pg_ctl", "-D", pg, "-m", "fast", "stop")

    processes = {}
    log = (tmp / "services.log").open("w")

    def spawn(key, *args):
        processes[key] = sp.Popen(args, env=env, stdout=log, stderr=log)

    def stop(key):
        proc = processes.pop(key)
        proc.terminate()
        proc.wait(20)

    def redis():
        spawn(
            "redis",
            "redis-server",
            "--dir",
            tmp,
            "--bind",
            "127.0.0.1",
            "--port",
            "56379",
            "--appendonly",
            "yes",
        )

    def dispatch():
        spawn("dispatcher", sys.executable, "-m", "stitchai_api.worker")

    c = httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=12)

    def startapi():
        spawn("api", sys.executable, "scripts/browser12.py")
        wait(lambda: c.get("/health").is_success)
        res = c.post(
            "/auth/v1/token", json={"email": "studio@test.invalid", "password": user}
        )
        c.headers["Authorization"] = "Bearer " + res.json()["access_token"]

    def api(path, method="GET", **kwargs):
        r = c.request(method, "/api/v1/" + path, **kwargs)
        r.raise_for_status()
        return r.json()

    def post(path, **data):
        return api(path, "POST", json=data)

    def submit(v):
        return api(
            "jobs",
            "POST",
            headers={"Idempotency-Key": str(uuid4())},
            json={"version_id": v, "export": True},
        )["id"]

    def finished(j):
        def check():
            d = api("jobs/" + j)
            return d if d["state"] in ("SUCCEEDED", "FAILED", "CANCELLED") else None

        result = wait(check, 75)
        assert result["state"] == "SUCCEEDED" and result["number"] == 1, result["state"]
        return result

    def schema():
        return (
            sql(
                "select table_name,column_name,data_type,is_nullable from information_schema.columns where table_schema='public' order by 1,2"
            )
            + "\n"
            + sql(
                "select indexdef from pg_indexes where schemaname='public' order by 1"
            )
            + "\n"
            + sql(
                "select pg_get_constraintdef(oid) from pg_constraint where connamespace='public'::regnamespace order by 1"
            )
        )

    run("initdb", "-U", "postgres", "-A", "trust", "-D", pg)
    startpg()
    try:
        run("alembic", "upgrade", "head")
        initial = schema()
        run("alembic", "downgrade", "base")
        assert (
            sql(
                "select count(*) from pg_tables where schemaname='public' and tablename!='alembic_version'"
            )
            == "0"
        )
        run("alembic", "upgrade", "head")
        run("alembic", "check")
        assert initial == schema()
        migration = {
            "upgrade_downgrade_reupgrade": "PASSED",
            "schema_sha256": hashlib.sha256(initial.encode()).hexdigest(),
            "revision": sql("select version_num from alembic_version"),
            "constraints": sql(
                "select contype,count(*) from pg_constraint where connamespace='public'::regnamespace group by 1"
            ),
        }
        redis()
        startapi()
        w = post("workspaces", name="Recovery")["id"]
        p = post("projects", workspace_id=w, name="Private sample")["id"]

        def source(f, config):
            a = api("projects/" + p + "/uploads", "POST", content=f.read_bytes())
            return post(
                "projects/" + p + "/versions", source_id=a["id"], config=config
            )["id"]

        v = source(root / "single.png", {"size": 256})
        complex_v = source(
            Path("apps/web/public/summit.png"),
            {"width_mm": 48, "strategy": "tatami", "size": 256},
        )
        spawn(
            "worker",
            sys.executable,
            "-m",
            "celery",
            "-A",
            "stitchai_api.worker:app",
            "worker",
            "-c",
            "1",
            "--without-mingle",
            "--without-gossip",
            "-l",
            "WARNING",
        )
        dispatch()
        wait(lambda: c.get("/ready").is_success)
        first = submit(v)
        assert finished(first)["machine"] == "EXPORTED"
        stop("dispatcher")
        second = submit(v)
        assert api("jobs/" + second)["state"] == "QUEUED"
        stop("redis")
        assert c.get("/ready").status_code == 503
        assert api("jobs/" + second)["state"] == "QUEUED"
        redis()
        dispatch()
        wait(lambda: c.get("/ready").is_success)
        finished(second)
        third = submit(complex_v)
        wait(lambda: api("jobs/" + third)["state"] == "RUNNING")
        stop("api")
        startapi()
        assert finished(third)["machine"] == "REJECTED"
        assert not any(
            a["name"].endswith(".dst") for a in api("jobs/" + third + "/artifacts")
        )
        stoppg()
        assert c.get("/ready").status_code == 503
        startpg()
        wait(lambda: c.get("/ready").is_success)
        assert api("projects/" + p)["name"] == "Private sample"
        assert len(api("workspaces/" + w + "/jobs")) == 3
        assert finished(first)["machine"] == "EXPORTED"
        costs = {}
        for name, query in {
            "project_list": f"select p.* from projects p join members m on p.workspace_id=m.workspace_id where p.workspace_id='{w}' and p.deleted is null order by p.created,p.id limit 100",
            "history": f"select j.*,v.project_id from jobs j join versions v on v.id=j.version_id join projects p on p.id=v.project_id where j.workspace_id='{w}' and p.deleted is null order by j.created desc,j.id desc limit 100",
            "poll": f"select * from jobs where id='{first}'",
        }.items():
            plan = json.loads(sql("explain (analyze, format json) " + query))[0]
            costs[name] = {
                "execution_ms": plan["Execution Time"],
                "rows": plan["Plan"]["Actual Rows"],
                "plan": plan["Plan"]["Node Type"],
            }
        migration["small_dataset_queries"] = costs
        write("database_migration_report", migration)
        stats = {}
        for k, proc in processes.items():
            parent = psutil.Process(proc.pid)
            group = [parent, *parent.children(recursive=True)]
            stats[k] = {
                "rss_sum_bytes": sum(z.memory_info().rss for z in group),
                "cpu_seconds": sum(
                    z.cpu_times().user + z.cpu_times().system for z in group
                ),
            }
        metrics = json.loads(run(sys.executable, "-m", "stitchai_api.operations"))
        write(
            "job_recovery_report",
            dict(
                api_restart_while_running=True,
                dispatcher_stop_durable_queue=True,
                redis_stop_readiness_503=True,
                redis_restart_completed=True,
                db_restart_readiness_and_persistence=True,
                successful_attempts=3,
                logical_jobs=3,
                unauthorized_dst_count=0,
                process_snapshot=stats,
                metrics=metrics,
            ),
        )
        for k in list(processes):
            stop(k)
        start = time.monotonic()
        dump = tmp / "snapshot.dump"
        run("pg_dump", "--no-owner", "--no-privileges", "-Fc", "-f", dump)
        shutil.copytree(root / "workspaces", tmp / "backup" / "workspaces")
        saved = time.monotonic()
        run("createdb", "restored")
        run(
            "pg_restore",
            "--exit-on-error",
            "--no-owner",
            "--no-privileges",
            "-d",
            "restored",
            dump,
        )
        shutil.copytree(tmp / "backup", tmp / "restored")
        assert sql("select name from projects", "restored") == "Private sample"
        rows = sql(
            "select key,sha256 from uploads union all select key,sha256 from artifacts",
            "restored",
        ).splitlines()
        regenerated = 0
        for row in rows:
            key, sha = row.split("|")
            f = tmp / "restored" / key
            assert hashlib.sha256(f.read_bytes()).hexdigest() == sha
            if f.suffix == ".dst":
                data = f.read_bytes()
                assert decode(data)["rows"][-1][0] == "END"
                assert (
                    compile_export(
                        verify(parse(f.with_suffix(".stai").read_bytes())), Profile()
                    )[0]
                    == data
                )
                regenerated += 1
        assert regenerated == 2
        write(
            "backup_restore_report",
            dict(
                engine=run("pg_dump", "--version").strip(),
                dump_bytes=dump.stat().st_size,
                backup_seconds=saved - start,
                restore_and_verify_seconds=time.monotonic() - saved,
                restored_projects=1,
                checked_objects=len(rows),
                regenerated_dst=regenerated,
                mode="Quiescent local PostgreSQL dump and private object copy into fresh database and root",
            ),
        )
    finally:
        for k in list(processes):
            stop(k)
        c.close()
        if (pg / "postmaster.pid").exists():
            stoppg()
        log.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        drill(Path(directory))
