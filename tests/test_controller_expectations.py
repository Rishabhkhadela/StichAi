"""What the makers' documents ask for, checked on the bytes of the finished files.

Nothing here uses the engine's own reader, its list of commands or its reports to judge
a file. `records` reads the DST format from its description, and `Controller` does what
the manuals say:

* Brother PR1050X: a run with exactly the chosen number of jumps is a cut. Nothing is
  documented about a longer run, so one makes the file unusable here.
* Melco SUMMIT, PDF pages 143 and 144: a run that "meets or exceeds" the number is a cut.
"""

import math

import pytest
from shapely.affinity import rotate
from shapely.geometry import LineString, box, shape
from stitchai_engine.controller import CARRY, PROFILES, compile_controller
from stitchai_engine.design_modes import fitting
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_digitizer import digitize
from stitchai_engine.object_graph import (
    EmbroideryObject,
    Evidence,
    Intent,
    ObjectGraph,
    polygon_record,
)

J5, J8, J4 = "brother-pr1050x-j5", "brother-pr1050x-j8", "melco-summit-j4"
COUNTS = {J5: 5, J8: 8, J4: 4}
ROOM = Profile(width=400, height=400)
COLORS = {"one": (20, 40, 90), "two": (200, 40, 40), "three": (30, 130, 60)}

# Weight of each bit of the three bytes: (byte, bit, axis, units).
BITS = (
    (0, 0x01, 0, 1),
    (0, 0x02, 0, -1),
    (0, 0x04, 0, 9),
    (0, 0x08, 0, -9),
    (0, 0x80, 1, 1),
    (0, 0x40, 1, -1),
    (0, 0x20, 1, 9),
    (0, 0x10, 1, -9),
    (1, 0x01, 0, 3),
    (1, 0x02, 0, -3),
    (1, 0x04, 0, 27),
    (1, 0x08, 0, -27),
    (1, 0x80, 1, 3),
    (1, 0x40, 1, -3),
    (1, 0x20, 1, 27),
    (1, 0x10, 1, -27),
    (2, 0x04, 0, 81),
    (2, 0x08, 0, -81),
    (2, 0x20, 1, 81),
    (2, 0x10, 1, -81),
)


def records(data):
    """(header fields, list of (kind, dx, dy) in 0.1 mm) read from the plain bytes."""
    head = dict(
        line.split(":", 1)
        for line in data[:512].decode("ascii").split("\x1a")[0].split("\r")
        if ":" in line
    )
    rows, body = [], data[512:]
    for i in range(0, len(body), 3):
        b = body[i : i + 3]
        if b == b"\x00\x00\xf3":
            return head, rows
        move = [0, 0]
        for byte, bit, axis, units in BITS:
            if b[byte] & bit:
                move[axis] += units
        kind = {0x03: "stitch", 0x83: "jump", 0xC3: "color"}[b[2] & 0xC3]
        rows.append((kind, *move))
    raise AssertionError("no end record")


class Controller:
    """Runs a file as documented and writes down what the machine would do."""

    def __init__(self, count, at_least):
        self.count, self.at_least = count, at_least

    def run(self, rows):
        x = y = color = 0
        self.cuts, self.colors, self.sewn, self.path = [], [], [], [(0, 0)]
        self.moves = []
        cut = True
        i = 0
        while i < len(rows):
            kind, dx, dy = rows[i]
            if kind != "jump":
                x, y = x + dx, y + dy
                self.path.append((x, y))
                if kind == "color":
                    # The needle changes only when no thread is still attached.
                    assert cut, "the thread changes before it was cut"
                    assert dx == dy == 0
                    color += 1
                    self.colors.append((x, y))
                else:
                    self.sewn.append((color, x, y))
                    cut = False
                i += 1
                continue
            start, first = (x, y), i
            while i < len(rows) and rows[i][0] == "jump":
                x, y = x + rows[i][1], y + rows[i][2]
                self.path.append((x, y))
                i += 1
            size = i - first
            if size > self.count and not self.at_least:
                raise AssertionError(f"{size} jumps are not documented")
            if size >= self.count:
                self.cuts.append((start, size))
                cut = True
            else:
                self.moves.append((start, size))
        return self


def play(key, data):
    return Controller(COUNTS[key], key == J4).run(records(data)[1])


def blocks(*places, size=10, turn=0):
    """Filled squares at (x, y, color), drawn as one object each."""
    objects = tuple(
        EmbroideryObject(
            id=f"fill-{k}",
            label="block",
            kind="fill",
            color=color,
            geometry=polygon_record(
                rotate(
                    box(x - size / 2, y - size / 2, x + size / 2, y + size / 2),
                    turn,
                    origin=(0, 0),
                )
            ),
            strokes=(),
            evidence=Evidence(100.0),
            intent=Intent("directional_fill", angle_deg=float(turn)),
        )
        for k, (x, y, color) in enumerate(places)
    )
    used = {c for *_, c in places}
    reach = 2 * max(max(abs(x), abs(y)) for x, y, _ in places) + size
    palette = {k: v for k, v in COLORS.items() if k in used}
    return digitize(ObjectGraph("blocks", reach, reach, {}, palette, objects))[0]


def commands(doc, op):
    return [c for c in doc["commands"] if c["op"] == op]


def test_the_counts_are_the_documented_ones():
    assert {k: v[0] for k, v in PROFILES.items()} == COUNTS


THREE = [(-22, 0, "one"), (0, 14, "one"), (22, 0, "two"), (0, -14, "three")]


def cut_run(rows, count):
    """(first record, length) of the first cut. The start from the middle is none."""
    i = 0
    while i < len(rows):
        size = 0
        while rows[i + size][0] == "jump":
            size += 1
        if size >= count:
            return i, size
        i += size + 1
    raise AssertionError("no cut")


@pytest.mark.parametrize("key", COUNTS)
def test_every_required_cut_is_made_once_and_nothing_else_cuts(key):
    doc = blocks(*THREE)
    data = compile_controller(doc, key, ROOM)[0]
    seen = play(key, data)
    # One cut for each one the design asks for, at the last needle point before it.
    asked, last = [], None
    for c in doc["commands"]:
        if c["op"] == "STITCH":
            last = c["point"]
        elif c["op"] == "TRIM":
            asked.append(last)
    assert len(asked) == len(seen.cuts) == 3
    for (x, y), ((u, v), size) in zip(asked, seen.cuts, strict=True):
        assert math.dist((x, y), (u / 10, v / 10)) <= 0.0708
        if key != J4:
            assert size == COUNTS[key]
        assert size >= COUNTS[key]
    # A run that is no cut stays below the count.
    assert all(size < COUNTS[key] for _, size in seen.moves)


@pytest.mark.parametrize("key", COUNTS)
def test_the_threads_change_in_the_order_of_the_chart(key):
    doc = blocks(*THREE)
    data, _, _, chart, _ = compile_controller(doc, key, ROOM)
    seen = play(key, data)
    assert [c["thread"] for c in chart] == [doc["commands"][0]["color"]] + [
        c["color"] for c in commands(doc, "COLOR_CHANGE")
    ]
    assert len(seen.colors) == len(chart) - 1 == 2
    # Every needle point has the thread of the square it lies in.
    places = {(round(x / 22), round(y / 14)): c for x, y, c in THREE}
    for color, x, y in seen.sewn:
        assert places[round(x / 220), round(y / 140)] == chart[color]["thread"][6:]


@pytest.mark.parametrize("key", COUNTS)
@pytest.mark.parametrize("colors", [("one", "one"), ("one", "two")])
def test_a_long_transfer_is_exact_or_refused(key, colors):
    """From a short to a very long gap: one cut and the right place, or no file."""
    outcome = {}
    for gap in (6, 24, 34, 38, 70, 75, 130):
        doc = blocks((0, 0, colors[0]), (gap + 10, 0, colors[1]))
        points = [c["point"] for c in commands(doc, "STITCH")]
        try:
            data = compile_controller(doc, key, ROOM)[0]
        except ValueError as error:
            assert any(
                reason in str(error)
                for reason in ("marker capacity", "unintended", "ambiguous")
            )
            outcome[gap] = False
            continue
        outcome[gap] = True
        seen = play(key, data)
        assert len(seen.cuts) == 1 and len(seen.sewn) == len(points)
        for (_, x, y), p in zip(seen.sewn, points, strict=True):
            assert math.dist((x / 10, y / 10), p) <= 0.0708
        for (x, y), (u, v) in zip(seen.path, seen.path[1:]):
            assert max(abs(u - x), abs(v - y)) <= 121
    # The limit that the machine list and the order search use is the real one.
    if colors[0] == colors[1]:
        assert outcome == {g: g <= CARRY[key] for g in outcome}
    else:
        # A thread change starts a new run. It only has to stay below the count, and
        # Melco gets the whole move in front of the change.
        room = math.inf if key == J4 else 12.1 * (COUNTS[key] - 1)
        assert outcome == {g: g <= room for g in outcome}
    assert outcome[6] and outcome[24] and outcome[34]


@pytest.mark.parametrize("key", [J5, J8])
def test_brother_never_gets_a_run_longer_than_the_count(key):
    """One jump more is not a slower cut. The documents do not say what it is."""
    doc = blocks((-15, 0, "one"), (15, 0, "one"))
    _, rows = records(compile_controller(doc, key, ROOM)[0])
    at, _ = cut_run(rows, COUNTS[key])
    longer = rows[:at] + [("jump", 1, 0), ("jump", -1, 0)] + rows[at:]
    with pytest.raises(AssertionError, match="not documented"):
        Controller(COUNTS[key], False).run(longer)
    shorter = rows[:at] + rows[at + 1 :]
    assert Controller(COUNTS[key], False).run(shorter).cuts == []


def test_a_melco_run_may_be_longer_but_not_shorter():
    doc = blocks((-15, 0, "one"), (15, 0, "one"))
    _, rows = records(compile_controller(doc, J4, ROOM)[0])
    at, size = cut_run(rows, 4)
    longer = rows[:at] + [("jump", 1, 0), ("jump", -1, 0)] + rows[at:]
    assert len(Controller(4, True).run(longer).cuts) == 1
    shorter = rows[:at] + rows[at + size - 3 :]
    assert Controller(4, True).run(shorter).cuts == []


@pytest.mark.parametrize("key", COUNTS)
def test_the_start_from_the_middle_of_the_hoop_is_never_a_cut(key):
    """A far first stitch could complete a run. Such a file is refused."""
    middle = blocks((0, 0, "one"), (20, 0, "one"))
    assert len(play(key, compile_controller(middle, key, ROOM)[0]).cuts) == 1
    far = blocks((-75, 0, "one"), (-95, 0, "one"))
    if key == J8:
        # Six or seven jumps stay below eight.
        assert len(play(key, compile_controller(far, key, ROOM)[0]).cuts) == 1
    else:
        with pytest.raises(ValueError, match="unintended|ambiguous"):
            compile_controller(far, key, ROOM)


@pytest.mark.parametrize("key", COUNTS)
def test_the_hoop_is_checked_to_a_tenth_of_a_millimeter(key):
    doc = blocks((-20, 0, "one"), (20, 0, "two"))
    data = compile_controller(doc, key, ROOM)[0]
    head, rows = records(data)
    path = Controller(COUNTS[key], key == J4).run(rows).path
    xs, ys = zip(*path)
    # The sizes in the header are the real ones. A machine places the design by them.
    assert int(head["ST"]) == len(rows) + 1 or int(head["ST"]) == len(rows)
    assert [int(head[k]) for k in ("+X", "-X", "+Y", "-Y")] == [
        max(xs),
        -min(xs),
        max(ys),
        -min(ys),
    ]
    half = max(max(map(abs, xs)) / 10, 25), max(max(map(abs, ys)) / 10, 5)
    fits = Profile(width=2 * half[0] + 0.02, height=2 * half[1] + 0.02)
    assert play(key, compile_controller(doc, key, fits)[0]).cuts
    for w, h in ((0.4, 0), (0, 0.4)):
        small = Profile(width=2 * half[0] - w, height=2 * half[1] - h)
        with pytest.raises(ValueError):
            compile_controller(doc, key, small)


@pytest.mark.parametrize("key", COUNTS)
def test_a_design_turned_in_the_hoop_behaves_the_same(key):
    """Turned by 90 degrees: same cuts, threads and counts, sizes swapped."""
    flat = blocks(*THREE)
    turned = blocks(*THREE, turn=90)
    a, b = (play(key, compile_controller(d, key, ROOM)[0]) for d in (flat, turned))
    assert len(a.cuts) == len(b.cuts) and len(a.colors) == len(b.colors)
    assert abs(len(a.sewn) - len(b.sewn)) <= 0.03 * len(a.sewn)
    size = [[max(v) - min(v) for v in list(zip(*seen.sewn))[1:]] for seen in (a, b)]
    assert size[0] == pytest.approx(size[1][::-1], abs=4)
    # A narrow hoop takes only the turned one.
    narrow = Profile(width=40, height=56)
    assert play(key, compile_controller(turned, key, narrow)[0]).cuts
    with pytest.raises(ValueError):
        compile_controller(flat, key, narrow)


def test_an_oversized_design_fits_no_machine_even_when_turned():
    names = {m["machine"]: m for m in fitting(190, 300)}
    assert names["Brother PR1050X"]["fits"]
    assert names["Brother PR1050X"]["turned_90_degrees"]
    assert not names["Melco SUMMIT"]["turned_90_degrees"]
    # 212.5 mm is wider than the Brother field either way.
    names = {m["machine"]: m["fits"] for m in fitting(212.5, 221.7)}
    assert names == {"Brother PR1050X": False, "Melco SUMMIT": True}
    assert not any(m["fits"] for m in fitting(420, 420))
    # No file is written for a hoop that is too small. Nothing is scaled down.
    wide = blocks((-60, 0, "one"), (60, 0, "two"))
    for key in COUNTS:
        with pytest.raises(ValueError):
            compile_controller(wide, key, Profile(width=100, height=100))


@pytest.mark.parametrize("key", COUNTS)
def test_the_stitches_stay_inside_the_artwork(key):
    doc = blocks(*THREE)
    data = compile_controller(doc, key, ROOM)[0]
    rows = records(data)[1]
    areas = [shape(p["original"]).buffer(0.08) for p in doc["plans"]]
    x = y = 0
    before = None
    for kind, dx, dy in rows:
        here = ((x + dx) / 10, (y + dy) / 10)
        if kind == "stitch":
            leg = LineString([(x / 10, y / 10), here])
            if before == "stitch":
                assert any(a.covers(leg) for a in areas)
            assert leg.length <= 12.1
        x, y, before = x + dx, y + dy, kind
