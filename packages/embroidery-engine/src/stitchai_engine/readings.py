"""Finished readings of artwork, kept for the next version of the same design.

Reading a picture takes up to two thirds of a job, and a changed version reads the same
picture again. A kept reading holds the object graph before any edit and the first plan
of every object. Everything that depends on edits, thread order, machine or preview is
made anew each time.

A reading is found only for the same owner, picture, settings and engine. The name of
the entry is a hash of all of them, and the entry repeats them in full. So an edited
picture, another size, a decided place or a changed line of engine code never finds an
old reading. A damaged or strange entry counts as missing.
"""

import hashlib
import json
import os
import re
import tempfile
import time
import zlib
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from .object_graph import ObjectGraph

SCHEMA = 1
MARK = b"STAI-READING-1\n"
# Largest entry, packed and unpacked, in bytes.
LARGEST, WHOLE = 32 * 2**20, 256 * 2**20


@lru_cache(1)
def engine_print():
    """Hash of the engine's own code and of the libraries that decide its numbers."""
    from importlib.metadata import version

    found = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        found.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    for name in ("numpy", "pillow", "shapely"):
        found.update(f"{name}={version(name)}\0".encode())
    return found.hexdigest()


def _plain(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def record(owner, raw, cfg, name):
    """Everything that a reading depends on."""
    return json.loads(
        _plain(
            dict(
                schema=SCHEMA,
                engine=engine_print(),
                owner=str(owner),
                picture=hashlib.sha256(raw).hexdigest(),
                settings=asdict(cfg),
                name=name,
            )
        )
    )


def pack(facts, graph, plans):
    """One entry as bytes. `plans` holds {id: (object, first plan)}.

    Plans of objects that the finished reading changed or dropped are never used again.
    """
    final = {o.id: o for o in graph.objects}
    body = _plain(
        dict(
            facts=facts,
            graph=graph.to_dict(),
            graph_sha256=graph.sha256,
            plans={k: plan for k, (o, plan) in plans.items() if final.get(k) == o},
        )
    )
    if len(body) > WHOLE:
        raise ValueError("reading size limit")
    packed = zlib.compress(body, 1)
    return MARK + hashlib.sha256(packed).digest() + packed


def unpack(data, facts):
    """(graph, {id: (object, plan)}). Refuses whatever is not exactly this reading."""
    head = len(MARK) + 32
    if not data.startswith(MARK) or len(data) > LARGEST:
        raise ValueError("not a kept reading")
    packed = data[head:]
    if hashlib.sha256(packed).digest() != data[len(MARK) : head]:
        raise ValueError("damaged reading")
    wide = zlib.decompressobj()
    body = wide.decompress(packed, WHOLE)
    if not wide.eof:
        raise ValueError("reading size limit")
    found = json.loads(body)
    del body
    if found["facts"] != facts:
        raise ValueError("reading of something else")
    graph = ObjectGraph.from_dict(found["graph"])
    if graph.sha256 != found["graph_sha256"]:
        raise ValueError("changed reading")
    objects = {o.id: o for o in graph.objects}
    return graph, {k: (objects[k], plan) for k, plan in found["plans"].items()}


class Shelf:
    """Kept readings of one owner in a private folder, bounded in size and age.

    Several workers may share the folder. An entry appears complete or not at all.
    """

    def __init__(self, root, owner, *, most=512 * 2**20, days=7):
        self.root, self.owner = Path(root), str(owner)
        self.most, self.seconds = most, days * 86400
        # The name of a folder tells nobody who the owner is.
        name = hashlib.sha256(b"owner\0" + self.owner.encode()).hexdigest()[:40]
        self.folder = self.root / name
        self.report = dict(result="unused")

    def _path(self, facts):
        return self.folder / (hashlib.sha256(_plain(facts)).hexdigest() + ".reading")

    def load(self, raw, cfg, name):
        """(graph, plans) or None."""
        self.tidy()
        begun = time.perf_counter()
        facts = record(self.owner, raw, cfg, name)
        path = self._path(facts)
        self.report = dict(result="miss", key=path.stem)
        try:
            if path.stat().st_size > LARGEST:
                raise ValueError("reading size limit")
            found = unpack(path.read_bytes(), facts)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError, zlib.error):
            # Reading the picture again is always right.
            self.report["result"] = "refused"
            _drop(path)
            return None
        self.report.update(result="hit", seconds=round(time.perf_counter() - begun, 3))
        return found

    def save(self, raw, cfg, name, graph, plans):
        """Keep a reading. A full or broken disk only means that nothing is kept."""
        begun = time.perf_counter()
        facts = record(self.owner, raw, cfg, name)
        path, part = self._path(facts), None
        try:
            data = pack(facts, graph, plans)
            if len(data) > min(LARGEST, self.most):
                return False
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            handle, part = tempfile.mkstemp(".part", "new-", self.folder)
            with os.fdopen(handle, "wb") as out:
                out.write(data)
            os.replace(part, path)
            part = None
            self.tidy(path)
        except (OSError, ValueError):
            return False
        finally:
            if part:
                _drop(Path(part))
        self.report.update(
            kept_bytes=len(data), keep_seconds=round(time.perf_counter() - begun, 3)
        )
        return True

    def tidy(self, newest=None):
        """Drop what is too old, and the oldest while all owners together keep too much."""
        now, kept = time.time(), []
        for path in self.root.glob("*/*"):
            if not re.fullmatch(r"[0-9a-f]{64}\.reading|new-\w+\.part", path.name):
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            # A half written entry of a stopped worker is of no use after an hour.
            limit = self.seconds if path.suffix == ".reading" else 3600
            if now - info.st_mtime > limit:
                _drop(path)
            elif path.suffix == ".reading":
                kept.append((path != newest, -info.st_mtime, info.st_size, path))
        total = 0
        for _, _, size, path in sorted(kept, key=lambda v: v[:2]):
            total += size
            if total > self.most:
                _drop(path)

    def forget(self):
        """Remove every reading of this owner."""
        for path in self.folder.glob("*"):
            _drop(path)


def _drop(path):
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
