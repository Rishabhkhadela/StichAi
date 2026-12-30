"""Backup, restore and migrations on throwaway databases beside the hosted tests."""

import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import Session
from stitchai_api import backup
from stitchai_api import db as d
from stitchai_api.storage import Local, storage
from stitchai_engine.dst_reader import decode
from stitchai_engine.machine_export import Profile, compile_export
from stitchai_engine.object_graph import ObjectGraph
from stitchai_engine.stai import parse, verify
from test_hosted_objects import OBJECTS, Finished

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
select 'column', table_name, column_name, data_type, is_nullable, column_default
from information_schema.columns where table_schema = 'public'
union all select 'index', indexname, indexdef, '', '', ''
from pg_indexes where schemaname = 'public'
union all select 'rule', conrelid::regclass::text, conname, pg_get_constraintdef(oid),
'', '' from pg_constraint where connamespace = 'public'::regnamespace
order by 1, 2, 3, 4
"""


@pytest.fixture
def spare():
    """Makes empty databases on the test server and removes them afterwards."""
    if os.getenv("STITCHAI_ENV") != "test":
        pytest.skip("requires isolated migrated PostgreSQL and Redis")
    url = make_url(os.environ["STITCHAI_DATABASE_URL"])
    assert url.host in ("127.0.0.1", "localhost", "postgres")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    made = []

    def make():
        name = "spare_" + uuid4().hex
        with admin.connect() as c:
            c.execute(text(f'create database "{name}"'))
        made.append(name)
        return url.set(database=name)

    yield make
    with admin.connect() as c:
        for name in made:
            c.execute(text(f'drop database "{name}" with (force)'))
    admin.dispose()


def rows(url, query):
    engine = create_engine(url)
    try:
        with engine.connect() as c:
            return [tuple(r) for r in c.execute(text(query))]
    finally:
        engine.dispose()


def structure(url):
    """Columns, indexes and rules. A restore writes the types in a rule differently."""
    plain = [
        tuple(re.sub(r"::[a-z ]+(\[\])?|[()\s]", "", str(v)) for v in row)
        for row in rows(url, SCHEMA)
    ]
    return sorted(plain)


def migrate(url, *command):
    env = {
        **os.environ,
        "STITCHAI_DATABASE_URL": url.render_as_string(hide_password=False),
    }
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *command],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr[-800:]


def tool(name):
    found = shutil.which(name, path=os.getenv("STITCHAI_PG_BIN")) or shutil.which(name)
    if not found:
        pytest.skip(f"{name} is not installed. Set STITCHAI_PG_BIN to its folder")
    return found


def test_migrations_go_up_and_down_and_up_again(spare):
    url = spare()
    migrate(url, "upgrade", "head")
    first = rows(url, SCHEMA)
    assert first
    migrate(url, "downgrade", "base")
    left = "select tablename from pg_tables where schemaname = 'public'"
    assert rows(url, left) == [("alembic_version",)]
    migrate(url, "upgrade", "head")
    assert rows(url, SCHEMA) == first


def test_a_backup_gives_back_a_design_and_its_machine_file(w, spare, tmp_path):
    """Dump and file copy into a new database and a new folder, then sew from there."""
    dump_tool, restore_tool = tool("pg_dump"), tool("pg_restore")
    out = io.BytesIO()
    im = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(im).rectangle([20, 20, 220, 60], fill=(30, 45, 105))
    im.save(out, "PNG")
    finished = Finished(w, w.version(out.getvalue(), **{**OBJECTS, "width_mm": 40}))
    assert finished.job["machine"] == "EXPORTED"
    assert "design.stai" in finished.files
    source = make_url(os.environ["STITCHAI_DATABASE_URL"])

    def server(url):
        # The password never appears among the arguments.
        env = {**os.environ, "PGPASSWORD": url.password or ""}
        where = ["-h", url.host, "-p", str(url.port or 5432), "-U", url.username]
        return env, where

    env, where = server(source)
    dump = tmp_path / "backup.dump"
    options = ["--no-owner", "--no-privileges"]
    subprocess.run(
        [dump_tool, *where, *options, "-Fc", "-f", str(dump), source.database],
        env=env,
        check=True,
        timeout=120,
    )
    folder = tmp_path / "backup"
    empty = Local(SimpleNamespace(root=tmp_path / "empty"))
    with d.sessions(w.s)() as db:
        # Other tests leave rows in this database whose files are gone. The copy
        # counts them as failed, and still holds everything of this workspace.
        keys = [
            *db.scalars(select(d.SourceUpload.key)),
            *db.scalars(select(d.Artifact.key)),
        ]
        mine = {key for key in keys if key.startswith(f"workspaces/{w.w}/")}
        done = backup.save(db, storage(w.s), folder)
        assert done["files"] == len(keys) and done["copied"] == len(mine) > 0
        assert done["failed"] == len(keys) - len(mine)
        # A second copy only adds what is new.
        assert backup.save(db, storage(w.s), folder)["copied"] == 0
    assert backup.check(folder) == dict(files=len(mine), failed=0)

    target = spare()
    env, where = server(target)
    subprocess.run(
        [restore_tool, "--exit-on-error", *where, *options, "-d", target.database]
        + [str(dump)],
        env=env,
        check=True,
        timeout=120,
    )
    for table in ("workspaces", "members", "projects", "uploads", "versions", "jobs"):
        count = f"select count(*) from {table}"
        assert rows(target, count) == rows(source, count), table
    assert structure(target) == structure(source)

    # The list of files comes from the restored database.
    engine = create_engine(target)
    with Session(engine) as db:
        back = backup.restore(db, empty, folder)
        assert back == done
        assert backup.restore(db, empty, folder)["copied"] == 0
    engine.dispose()

    held = rows(
        target,
        f"""select a.key, a.sha256, a.name from artifacts a
        join attempts t on t.id = a.attempt_id
        where t.job_id = '{finished.job["id"]}'""",
    )
    assert {name for _, _, name in held} == set(finished.files)
    kept = {}
    for key, sha, name in held:
        kept[name] = (tmp_path / "empty" / key).read_bytes()
        assert hashlib.sha256(kept[name]).hexdigest() == sha, name
    # The design still verifies, and gives the same machine file bit by bit.
    document = verify(parse(kept["design.stai"]))
    ObjectGraph.from_dict(finished.json("object_graph.json"))
    machine = [name for name in kept if name.endswith(".dst")]
    assert machine == ["design.dst"], sorted(kept)
    again = compile_export(document, Profile())[0]
    assert decode(again)["rows"][-1][0] == "END"
    assert again == kept["design.dst"]
