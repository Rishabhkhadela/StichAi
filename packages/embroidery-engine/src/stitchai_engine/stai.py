"""Canonical native document, with independently reproducible Phase 8 derivations."""

from dataclasses import asdict
from hashlib import sha256
from contextvars import ContextVar
from contextlib import contextmanager
import json
import math
from pathlib import Path
from shapely.geometry import shape
from . import stai_shared
from .sequencing import SequencingConfig, sequence

# Most bytes of a stored document.
LIMIT = 32 * 1024 * 1024
# Most bytes of its plain form, which is what gets verified. A document between the two
# is stored in the shared form of `stai_shared`.
WHOLE = 64 * 1024 * 1024


def canonical(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def stored(doc):
    """Bytes to keep of a native document. Up to `LIMIT` they are its plain form."""
    raw = canonical(doc)
    if len(raw) <= LIMIT:
        return raw
    if len(raw) <= WHOLE:
        del raw
        raw = stai_shared.pack(doc).encode()
        if len(raw) <= LIMIT:
            return raw
    raise ValueError("native document size limit")


def parse(data):
    if len(data) > LIMIT:
        raise ValueError("document size limit")

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    try:
        obj = json.loads(data.decode("utf8"), object_pairs_hook=unique)
        if stai_shared.is_shared(obj):
            obj = stai_shared.unpack(obj, WHOLE)
        # One level of nesting after the other.
        level, depth = [[obj]], 0
        while level:
            deeper = []
            for holder in level:
                for v in holder.values() if type(holder) is dict else holder:
                    kind = type(v)
                    if kind is dict or kind is list:
                        deeper.append(v)
                    elif kind is float and not math.isfinite(v):
                        raise ValueError("invalid nesting or number")
                    if depth > 64:
                        raise ValueError("invalid nesting or number")
            level, depth = deeper, depth + 1
        return obj
    except RecursionError as exc:
        raise ValueError("nesting limit") from exc


def read_json(path):
    with Path(path).open("rb") as f:
        return parse(f.read(LIMIT + 1))


def make_document(
    name,
    plans,
    settings=None,
    constraints=None,
    threads=None,
    artwork=None,
    *,
    sealed=True,
):
    """Same plans and settings, same bytes. `sealed` adds the document's checksum."""
    if not isinstance(name, str) or not name.strip() or not plans:
        raise ValueError("design name and source plans required")
    cfg = SequencingConfig(**(settings or {}))
    if (
        cfg.max_paths > 2000
        or cfg.max_commands > 200000
        or cfg.max_edges > 100000
        or cfg.candidates > 128
        # A plan without layers is only listed. It adds no path.
        or sum(bool(p.get("layers", True)) for p in plans) > cfg.max_paths
    ):
        raise ValueError("native sequencing resource limit")
    result = sequence(plans, cfg, constraints or {})
    ids = sorted({p["color"] for p in plans})
    if threads is None:
        threads = {k: None for k in ids}
    if set(threads) != set(ids) or any(
        rgb is not None
        and (
            not isinstance(rgb, (tuple, list))
            or len(rgb) != 3
            or any(type(x) != int or not 0 <= x <= 255 for x in rgb)
        )
        for rgb in threads.values()
    ):
        raise ValueError("invalid thread chart")
    boxes = [shape(p["original"]).bounds for p in plans if p.get("original")]
    bounds = (
        [
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        ]
        if boxes
        else None
    )
    payload = dict(
        format="STAI",
        version="1.0.0",
        engine_version="0.12.0"
        if cfg.search == "contour-7"
        else "0.11.0"
        if cfg.search == "contour-6"
        else "0.10.0"
        if cfg.search == "contour-5"
        else "0.9.0"
        if cfg.search == "contour-4"
        else "0.8.0"
        if cfg.search == "contour-3"
        else "0.7.0"
        if cfg.search == "contour-2"
        else "0.6.0"
        if cfg.search == "orientation-1"
        else "0.5.0"
        if "routed" in (settings or {})
        else "0.4.0",
        name=name,
        units="mm",
        axes="right/up",
        source_bounds_mm=bounds,
        plans=plans,
        threads=threads,
        settings=asdict(cfg),
        constraints=constraints or {},
        status=result["status"],
        commands=result["commands"],
        validation=result.get("validation", {}),
        reasons=result.get("errors", [])
        + result.get("reviews", [])
        + result.get("warnings", []),
        excluded=result.get("excluded", []),
    )
    if "routed" not in (settings or {}):
        payload["settings"].pop("routed")
    if artwork is not None:
        from pathlib import PurePosixPath, PureWindowsPath
        import re

        ref = artwork["reference"]
        if (
            set(artwork) != {"reference", "sha256"}
            or not isinstance(ref, str)
            or not ref
            or chr(92) in ref
            or ":" in ref
            or PureWindowsPath(ref).drive
            or PurePosixPath(ref).is_absolute()
            or ".." in PurePosixPath(ref).parts
            or not re.fullmatch("[a-f0-9]{64}", artwork["sha256"])
        ):
            raise ValueError("invalid portable artwork reference")
        payload["artwork"] = artwork
    if sealed:
        payload["sha256"] = sha256(canonical(payload)).hexdigest()
    return payload


def _written(doc):
    """Canonical bytes of every entry of a document, in the order of its keys."""
    return {k: canonical(doc[k]) for k in sorted(doc)}


def _joined(parts):
    """The canonical bytes of the document in pieces, so that no second copy is made."""
    yield b"{"
    for n, (key, value) in enumerate(parts.items()):
        yield (b"," if n else b"") + canonical(key) + b":"
        yield value
    yield b"}"


_verified = ContextVar("verified_stai", default=None)


@contextmanager
def verification_scope():
    """One synchronous conversion. Only identical, independently rebuilt bytes can hit.

    The SHA-256 of the complete document stands for its bytes, so a large document is
    rebuilt once as well and needs no second copy in memory.
    """
    token = _verified.set(frozenset())
    try:
        yield
    finally:
        _verified.reset(token)


def verify(doc):
    if (
        not isinstance(doc, dict)
        or doc.get("format") != "STAI"
        or doc.get("version") != "1.0.0"
    ):
        raise ValueError("unsupported STAI format or version")
    written, size, whole = _written(doc), 0, sha256()
    for piece in _joined(written):
        size += len(piece)
        whole.update(piece)
    if size > WHOLE:
        raise ValueError("native document size limit")
    known = _verified.get()
    stamp = None if known is None else whole.digest()
    if stamp is not None and stamp in known:
        return doc
    expected = make_document(
        doc["name"],
        doc["plans"],
        doc["settings"],
        doc["constraints"],
        doc["threads"],
        doc.get("artwork"),
        sealed=False,
    )
    # The rebuilt document holds the same plans as objects. Only what was derived from
    # them is written again. Every entry and the checksum have to agree.
    again = {
        k: written[k] if k in doc and v is doc[k] else canonical(v)
        for k, v in sorted(expected.items())
    }
    check = sha256()
    for piece in _joined(again):
        check.update(piece)
    again["sha256"] = canonical(check.hexdigest())
    if again != written:
        raise ValueError("unsupported schema, integrity or source/stream disagreement")
    if stamp is not None and len(known) < 4:
        _verified.set(known | {stamp})
    return doc
