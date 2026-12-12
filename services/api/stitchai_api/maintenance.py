"""Inspect local unreferenced files and report durable job counters."""

import argparse
import json
import time
from uuid import UUID

from sqlalchemy import func, select

from . import db as d
from .config import Settings
from .jobs import ACTIVE
from .storage import Local


def cleanup(db, store, apply=False):
    cutoff = time.time() - 86400
    found = 0
    for p in (store.root / "workspaces").rglob("*"):
        if p.is_symlink() or not p.is_file() or p.stat().st_mtime >= cutoff:
            continue
        key = p.relative_to(store.root).as_posix()
        parts = key.split("/")
        if len(parts) == 7 and parts[2] == "jobs" and parts[4] == "attempts":
            j = db.get(d.DigitizingJob, UUID(parts[3]))
            if (
                not j
                or j.state in ACTIVE
                or db.scalar(select(d.Artifact.id).where(d.Artifact.key == key))
            ):
                continue
        elif len(parts) == 6 and parts[2] == "projects" and parts[4] == "source":
            project = db.get(d.Project, UUID(parts[3]), with_for_update=True)
            if not project or db.scalar(
                select(d.SourceUpload.id).where(d.SourceUpload.key == key)
            ):
                continue
        else:
            continue
        found += 1
        if apply:
            store.delete(key)
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    cfg = Settings()
    with d.sessions(cfg).begin() as db:
        J = d.DigitizingJob
        counts = dict(db.execute(select(J.state, func.count()).group_by(J.state)).all())
        print(
            json.dumps(
                {
                    "jobs": counts,
                    "local_orphans": cleanup(db, Local(cfg), args.apply)
                    if cfg.provider == "local"
                    else None,
                    "apply": args.apply,
                }
            )
        )
