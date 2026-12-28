"""A smaller way to write a native document that says exactly the same.

A design of 1,500 objects repeats itself: the outline of an object stands in it three
times, and every stitch names its object, thread and layer. Here equal parts are written
once and referred to, a list of equal records becomes one list per field, and a value
that stays the same for many records is written with its count. Numbers are not rounded.
Reading it back gives the same document, to the last digit.

Only a document that is too large in its plain form is written this way, so every older
file keeps its bytes. What is verified is always the plain form.
"""

import json

FORMAT, VERSION = "STAI-SHARED", "1.0.0"
# Names with a meaning in this form. A document that uses such a name is refused.
REF, TABLE, RUNS = "#", "#table", "#runs"
# Shorter parts than this are not worth a reference.
WORTH = 40
# A table needs at least this many records.
RECORDS = 4
DEEPEST = 64


# One writer for all parts. `json.dumps` would make a new one each time.
_text = json.JSONEncoder(
    ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
).encode


class _Part:
    """Text with other parts in it. Equal parts are the same object."""

    __slots__ = ("pieces", "uses", "ref")

    def __init__(self, pieces):
        self.pieces, self.uses, self.ref = pieces, 0, None

    def write(self):
        return "".join(p if type(p) is str else p.ref or p.write() for p in self.pieces)


def _numbers_only(value):
    """True for a list, also of lists, that holds no record."""
    for v in value:
        kind = type(v)
        if kind is dict or (kind is list or kind is tuple) and not _numbers_only(v):
            return False
    return True


def pack(doc):
    """The shared form of a document, as text."""
    known, parts = {}, []

    def one(pieces):
        """Text for something short, and otherwise the one part with these pieces."""
        if all(type(p) is str for p in pieces):
            text = "".join(pieces)
            if len(text) < WORTH:
                return text
            pieces = (text,)
        else:
            pieces = tuple(pieces)
        part = known.get(pieces)
        if part is None:
            part = known[pieces] = _Part(pieces)
            parts.append(part)
        return part

    def listed(items):
        out = ["["]
        for n, item in enumerate(items):
            if n:
                out.append(",")
            out.append(item)
        out.append("]")
        return one(out)

    def column(items):
        """The values of one field, with a count where they repeat."""
        runs = []
        for item in items:
            if runs and (runs[-1][1] is item or runs[-1][1] == item):
                runs[-1][0] += 1
            else:
                runs.append([1, item])
        if 2 * len(runs) > len(items):
            return listed(items)
        out = [f'{{"{RUNS}":[']
        for n, (count, item) in enumerate(runs):
            out += ["," if n else "", f"[{count},", item, "]"]
        return one([*out, "]}"])

    def small(value):
        kind = type(value)
        if kind is dict:
            if any(type(k) is not str or k.startswith(REF) for k in value):
                raise ValueError("this document cannot be written in shared form")
            out = ["{"]
            for n, k in enumerate(sorted(value)):
                out += [("," if n else "") + _text(k) + ":", small(value[k])]
            return one([*out, "}"])
        if kind is not list and kind is not tuple or _numbers_only(value):
            return one([_text(value)])
        names = set(value[0]) if type(value[0]) is dict else None
        if (
            not names
            or len(value) < RECORDS
            or any(type(v) is not dict or v.keys() != names for v in value)
        ):
            return listed([small(v) for v in value])
        if any(type(k) is not str or k.startswith(REF) for k in names):
            raise ValueError("this document cannot be written in shared form")
        out = [f'{{"{TABLE}":{{']
        for n, k in enumerate(sorted(names)):
            values = column([small(v[k]) for v in value])
            out += [("," if n else "") + _text(k) + ":", values]
        return one([*out, "}}"])

    top = small(doc)
    if type(top) is str:
        top = _Part((top,))
    for part in parts:
        for p in part.pieces:
            if type(p) is not str:
                p.uses += 1
    shared = []
    # A part is listed after everything it holds.
    for part in parts:
        if part.uses > 1:
            text = part.write()
            part.ref = f'{{"{REF}":{len(shared)}}}'
            shared.append(text)
    return (
        f'{{"document":{top.write()},"format":"{FORMAT}",'
        f'"shared":[{",".join(shared)}],"version":"{VERSION}"}}'
    )


def is_shared(obj):
    return type(obj) is dict and obj.get("format") == FORMAT


def unpack(obj, most):
    """The document in plain form. Refuses one that would grow beyond `most` bytes."""
    if set(obj) != {"document", "format", "shared", "version"}:
        raise ValueError("unsupported shared document")
    if obj["version"] != VERSION or type(obj["shared"]) is not list:
        raise ValueError("unsupported shared document")
    shared, sizes = obj["shared"], []

    def mark(value):
        """The special meaning of a record, if it has one."""
        if len(value) == 1:
            (name,) = value
            if name in (REF, TABLE, RUNS):
                return name
        if any(k.startswith(REF) for k in value):
            raise ValueError("invalid shared document")
        return None

    def number(value, high):
        if type(value) is not int or not 0 <= value < high:
            raise ValueError("invalid shared document")
        return value

    def runs(value):
        if type(value) is not list or any(
            type(r) is not list or len(r) != 2 or number(r[0], most) < 1 for r in value
        ):
            raise ValueError("invalid shared document")
        return value

    def fields(value):
        if type(value) is not dict or not value or any(k[:1] == REF for k in value):
            raise ValueError("invalid shared document")
        return value

    # What a part grows to is known before anything is built from it.
    def weigh(value, before, depth=0):
        """(least bytes in plain form, entries when it is a list, else None)"""
        if depth > DEEPEST:
            raise ValueError("invalid nesting or number")
        kind, count = type(value), None
        if kind is str:
            size = len(value) + 2
        elif kind is list:
            count = len(value)
            size = 1 + count + sum(weigh(v, before, depth + 1)[0] for v in value)
        elif kind is not dict:
            size = 1
        else:
            what = mark(value)
            if what == REF:
                size, count = sizes[number(value[REF], before)]
            elif what == RUNS:
                rows = runs(value[RUNS])
                count = sum(n for n, _ in rows)
                size = 1 + sum(
                    n * (1 + weigh(v, before, depth + 1)[0]) for n, v in rows
                )
            elif what == TABLE:
                size = 1
                for name, held in fields(value[TABLE]).items():
                    inner, rows = weigh(held, before, depth + 1)
                    if rows is None or count not in (None, rows):
                        raise ValueError("invalid shared document")
                    count = rows
                    size += inner + count * (len(name) + 4)
            else:
                size = 2 + sum(
                    len(k) + 4 + weigh(v, before, depth + 1)[0]
                    for k, v in value.items()
                )
        if size > most:
            raise ValueError("document size limit")
        return size, count

    for n, part in enumerate(shared):
        sizes.append(weigh(part, n))
    weigh(obj["document"], len(shared))

    def grow(value, depth=0):
        """A copy of its own for every place, so that no two places share a list."""
        if depth > DEEPEST:
            raise ValueError("invalid nesting or number")
        kind = type(value)
        if kind is list:
            return [grow(v, depth + 1) if type(v) in (list, dict) else v for v in value]
        if kind is not dict:
            return value
        what = mark(value)
        if what == REF:
            return grow(shared[value[REF]], depth)
        if what == RUNS:
            return [grow(v, depth + 1) for n, v in value[RUNS] for _ in range(n)]
        if what == TABLE:
            names = list(value[TABLE])
            columns = [grow(v, depth) for v in value[TABLE].values()]
            return [dict(zip(names, row)) for row in zip(*columns)]
        return {k: grow(v, depth + 1) for k, v in value.items()}

    return grow(obj["document"])
