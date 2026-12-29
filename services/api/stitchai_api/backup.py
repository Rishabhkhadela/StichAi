"""Copies of the stored artwork and results, to go with a dump of the database.

    python -m stitchai_api.backup save FOLDER      from the storage into a folder
    python -m stitchai_api.backup check FOLDER     the folder against its own list
    python -m stitchai_api.backup restore FOLDER   from the folder into an empty storage

A dump holds no pictures and no machine files. `save` reads the list of files from the
database, so make the dump first and stop new jobs before both. Every file is compared
with the checksum in the database. A second `save` into the same folder goes on where
the first one stopped. `restore` reads the list from the restored database, never
replaces a stored file, and reports what is missing. No name or key is printed.
"""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path

from sqlalchemy import select

from . import db as d
from .config import Settings
from .storage import checked, storage

LIST = "files.json"


def wanted(db):
    """{key: (sha256, size, mime)} of every file that the database knows."""
    out = {}
    for table in (d.SourceUpload, d.Artifact):
        rows = select(table.key, table.sha256, table.size, table.mime)
        out |= {key: (sha, size, mime) for key, sha, size, mime in db.execute(rows)}
    return out


def _intact(path, sha, size):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    return sha256(path.read_bytes()).hexdigest() == sha


def save(db, store, folder):
    folder = Path(folder)
    rows, copied, failed = wanted(db), 0, []
    (folder / "files").mkdir(parents=True, exist_ok=True, mode=0o700)
    for key, (sha, size, _) in rows.items():
        path = folder / "files" / checked(key)
        if _intact(path, sha, size):
            continue
        try:
            data = store.read(key, size, sha)
        except Exception:
            # One damaged file must not stop the copy of all others.
            failed.append(key)
            continue
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = path.with_name(path.name + ".part")
        part.write_bytes(data)
        os.replace(part, path)
        copied += 1
    listed = {k: v for k, v in rows.items() if k not in set(failed)}
    part = folder / (LIST + ".part")
    part.write_text(json.dumps(listed, sort_keys=True), encoding="utf8")
    os.replace(part, folder / LIST)
    return dict(files=len(rows), copied=copied, failed=len(failed))


def check(folder):
    folder = Path(folder)
    rows = json.loads((folder / LIST).read_text(encoding="utf8"))
    bad = [
        k
        for k, (sha, size, _) in rows.items()
        if not _intact(folder / "files" / checked(k), sha, size)
    ]
    return dict(files=len(rows), failed=len(bad))


def restore(db, store, folder):
    rows, copied, failed = wanted(db), 0, 0
    for key, (sha, size, mime) in rows.items():
        path = Path(folder) / "files" / checked(key)
        if store.exists(key):
            # Something is there already. It is right, or a person has to look.
            try:
                store.read(key, size, sha)
            except Exception:
                failed += 1
        elif _intact(path, sha, size):
            store.save(key, path.read_bytes(), mime)
            copied += 1
        else:
            failed += 1
    return dict(files=len(rows), copied=copied, failed=failed)


def main(args=None):
    parser = argparse.ArgumentParser(description="Copies of stored files")
    parser.add_argument("do", choices=("save", "check", "restore"))
    parser.add_argument("folder")
    given = parser.parse_args(args)
    if given.do == "check":
        result = check(given.folder)
    else:
        cfg = Settings()
        factory = d.sessions(cfg)
        try:
            with factory() as db:
                do = save if given.do == "save" else restore
                result = do(db, storage(cfg), given.folder)
        finally:
            factory.kw["bind"].dispose()
    print(json.dumps(dict(action=given.do, **result)))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
