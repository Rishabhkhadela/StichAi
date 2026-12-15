"""Check persisted generic DST bytes against source, command mapping and chart.

The geometry pass in counters128 checks every decoded stitch against its source
and excluded counters. This pass separately checks movement and provenance.
"""

from collections import Counter
from hashlib import sha256
from math import hypot, dist
import json
from evaluate121 import save
from evaluate128 import ROOT
from stitchai_engine.dst_reader import decode


def read(p):
    return json.loads(p.read_bytes())


def check(folder):
    info = read(folder / "case.json")
    path = folder / "design.dst"
    assert path.exists() == info["dst"]
    source = next(folder.glob("source.*"))
    row = dict(
        case=folder.relative_to(ROOT).as_posix(),
        strict=info["dst"],
        sha256=sha256(source.read_bytes()).hexdigest(),
    )
    if info["native"]:
        doc = read(folder / "design.stai")
        assert doc["artwork"]["sha256"] == row["sha256"]
        row.update(engine=doc["engine_version"], native=doc["sha256"])
    if not info["dst"]:
        return row
    assert (
        info["machine"] == "EXPORTED"
        and doc["status"] == "supported"
        and not info["experimental"]
    )
    cfg = read(folder / "machine_profile.json")["limits"]
    assert cfg["trim"] == "reject" and cfg["origin_x"] == cfg["origin_y"] == 0
    binary = path.read_bytes()
    data = decode(binary)
    assert json.loads(json.dumps(data)) == read(folder / "decoded.json")
    points = data["points"]
    moves = data["rows"]
    assert len(moves) <= cfg["records"] and moves[-1][0] == "END"
    steps = read(folder / "quantization.json")
    cursor = 0
    active = None
    lengths = []
    errors = []
    for c, trace in zip(doc["commands"], steps, strict=True):
        op = c["op"]
        assert op in ("JUMP", "STITCH", "COLOR_CHANGE", "END")
        assert trace["first_record"] == cursor and trace["command"] == c["id"]
        if active is None or op == "COLOR_CHANGE":
            active = c["color"]
        assert c["color"] == active and active in doc["threads"]
        n = trace["record_count"]
        assert n > 0 and (op == "JUMP" or n == 1)
        for i in range(cursor, cursor + n):
            actual, dx, dy = moves[i]
            assert op == actual
            if op == "STITCH":
                length = hypot(dx, dy) / 10
                assert cfg["minimum"] - 1e-8 <= length <= cfg["maximum"] + 1e-8
                lengths.append(length)
            elif op == "JUMP":
                assert 0 < max(abs(dx), abs(dy)) <= cfg["jump_limit"]
            x, y = points[i + 1]
            assert (
                abs(x / 10) <= cfg["width"] / 2 - cfg["margin"]
                and abs(y / 10) <= cfg["height"] / 2 - cfg["margin"]
            )
        cursor += n
        if op in ("STITCH", "JUMP"):
            error = dist(c["point"], (x / 10, y / 10))
            assert (
                error <= cfg["tolerance"] + 1e-12
                and abs(trace["error_mm"] - error) < 1e-10
            )
            assert list(points[cursor]) == trace["position_units"]
            errors.append(error)
    assert cursor == len(moves)
    row.update(
        dst=sha256(binary).hexdigest(),
        counts=Counter(op for op, x, y in moves),
        max_error_mm=max(errors),
        shortest_mm=min(lengths),
        longest_mm=max(lengths),
    )
    return row


if __name__ == "__main__":
    rows = [check(f.parent) for f in sorted(ROOT.glob("*/*/case.json"))]
    assert len(rows) == 248
    save(ROOT / "strict_decode_audit.json", rows)
    print(len(rows), sum(r["strict"] for r in rows))
