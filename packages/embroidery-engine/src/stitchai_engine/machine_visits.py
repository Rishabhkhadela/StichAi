"""A second visit of one thread, where a machine cannot carry the needle far enough.

A cut marker of five jumps leaves three more for the move behind it, so the needle can
go 36.3 mm. Two parts of one thread that lie farther apart need another way. Nothing may
be sewn between them, no cut may go, and no undocumented code may be sent. But after a
color change a new run of jumps begins, and up to four of them are no cut. The machine
then stops, the operator keeps the same spool, and the needle can go 48.4 mm.

This costs one more stop for each visit. It is offered with that price and never chosen
unasked. The stitches of every object stay the same.
"""

import math
import re
from dataclasses import replace

import numpy as np

from .controller import AT_LEAST, CARRY, PROFILES
from .object_digitizer import (
    _entries,
    _gates,
    digitize,
    plan_object,
    region_id,
    sequence_hint,
)
from .object_graph import GraphError, apply_edits
from .object_order import Stop, arrange

STEP = 12.1
# Tries on one thread while many thread orders are compared.
QUICK = 40
# So many of the best trials are measured completely, once one is known to be better.
MEASURED = 8


def limits(profile):
    """Longest move per axis (behind a cut, behind a color change) in millimeters."""
    count, _ = PROFILES[profile]
    return CARRY[profile], STEP * (count - 1)


def _reach(profile, trimmed, stopped):
    """Longest move per axis that a file for this profile can say without doubt."""
    # One jump less than a cut has. This is all without a cut, also at the very start.
    run = STEP * (PROFILES[profile][0] - 1)
    if not trimmed:
        return run
    if profile in AT_LEAST:
        # The move continues the jumps of the cut, before the thread changes.
        return math.inf
    return run if stopped else CARRY[profile]


def long_moves(document, profile):
    """Moves this profile cannot carry: (color, region before, region after, mm)."""
    out, last, before = [], (0.0, 0.0), None
    trimmed = stopped = False
    for c in document.get("commands", ()):
        if c["op"] == "TRIM":
            trimmed = True
        elif c["op"] == "COLOR_CHANGE":
            stopped = True
        elif c["op"] == "STITCH":
            before, trimmed, stopped = c["region"], False, False
        elif c["op"] == "JUMP":
            size = max(abs(a - b) for a, b in zip(c["point"], last))
            if size > _reach(profile, trimmed, stopped):
                out.append(
                    dict(
                        color=c["color"].removeprefix("color-"),
                        before=None if stopped else before,
                        after=c["region"],
                        mm=round(size, 1),
                    )
                )
        if c["point"]:
            last = c["point"]
    return out


class _Search:
    """Thread orders with more visits, measured with the same travel as the planner."""

    def __init__(self, graph, plans, profile):
        self.cut, self.change = limits(profile)
        # The same sequence as in `digitize`, so that both find the same order.
        self.objects = {o.id: o for o in sequence_hint(graph) if plans[o.id]["layers"]}
        below = {k: set() for k in self.objects}
        for r in graph.relations:
            if r.kind == "above" and r.a in below and r.b in below:
                below[r.a].add(r.b)
        self.below = below
        gates = _gates(list(self.objects.values()))
        self.stops = {}
        for k, o in self.objects.items():
            entries, exits = _entries(o, plans[k], gates.get(k, ()))
            self.stops[k] = Stop(k, "", entries, exits, set())
        self.memo, self.tried = {}, 0

    def travel(self, blocks, quick=False):
        """(moves that are too long, order, report) for blocks of (thread, objects).

        `quick` searches less. It ranks many trials, and the best is measured again.
        """
        self.tried += 1
        stops, names = [], []
        for color, mine in blocks:
            # Equal blocks share what is known about them.
            name = color + "#" + ",".join(sorted(mine))
            names.append(name)
            stops += [
                replace(self.stops[k], color=name, after=set(self.below[k]))
                for k in self.objects
                if k in mine
            ]
        less = dict(kicks=3, tries=QUICK) if quick else {}
        order, _, report = arrange(stops, names, memo=self.memo, earlier={}, **less)
        owner = {k: n for n, (_, mine) in enumerate(blocks) for k in mine}
        long_ = []
        for a, b, m in report["long_moves"]:
            most = self.cut if owner[a] == owner[b] else self.change
            if m > most:
                long_.append((a, b, m - most))
        # The planner keeps the way to the first stitch short for every machine. Here
        # one machine is chosen, and its own limit counts.
        first = next(s for s in stops if s.key == order[0])
        begin = first.entries[report["slots"][0]]
        report = dict(report, opens_far=float(np.abs(begin).max()) > self.change)
        return long_, order, report

    def allowed(self, blocks):
        """Whether every object still lies on top of what it was drawn over."""
        at = {k: n for n, (_, mine) in enumerate(blocks) for k in mine}
        return all(at[b] <= at[a] for a, under in self.below.items() for b in under)

    def near(self, k, others):
        """The object of `others` that lies closest to `k`."""

        def gap(j):
            return min(self.gap(k, j), self.gap(j, k))

        return min(others, key=lambda j: (gap(j), j))

    def gap(self, a, b):
        """Shortest move from the end of `a` to a start of `b`, per axis."""
        p, q = self.stops[a].exits, self.stops[b].entries
        return float(np.abs(p[:, None] - q[None]).max(axis=2).min())

    def bridges(self, blocks, long_, order, some=3):
        """Blocks with one object of any thread sewn between the ends of a long move."""
        owner = {k: n for n, (_, mine) in enumerate(blocks) for k in mine}
        for a, b, _ in long_:
            ways = []
            for k in self.objects:
                if k in (a, b) or len(blocks[owner[k]][1]) < 2:
                    continue
                there, back = self.gap(a, k), self.gap(k, b)
                if max(there, back) <= self.change:
                    ways.append((there + back, k))
            good = 0
            for _, k in sorted(ways):
                if good == some:
                    break
                n = owner[a]
                parts = [(c, mine - {k}) for c, mine in blocks]
                color, mine = parts[n]
                stone = (blocks[owner[k]][0], {k})
                if owner[b] == n:
                    run = [v for v in order if v in mine]
                    tail = set(run[run.index(b) :])
                    middle = [(color, mine - tail), stone, (color, tail)]
                else:
                    middle = [(color, mine), stone]
                trial = [*parts[:n], *middle, *parts[n + 1 :]]
                if self.allowed(trial):
                    good += 1
                    yield trial

    def parts(self, blocks, long_, order):
        """Objects that could get a visit of their own, for each long move."""
        owner = {k: n for n, (_, mine) in enumerate(blocks) for k in mine}
        found = []
        for a, b, _ in long_:
            if owner[a] == owner[b]:
                mine = [k for k in order if owner[k] == owner[a]]
                at = mine.index(b)
                found += [(owner[a], set(mine[at:])), (owner[a], set(mine[:at]))]
                continue
            for here, there in ((a, b), (b, a)):
                # The part of one thread that lies next to the far end.
                mine = blocks[owner[here]][1]
                found.append((owner[here], {self.near(there, sorted(mine))}))
        out = []
        for n, part in found:
            if part and part < blocks[n][1] and (n, part) not in out:
                out.append((n, part))
        return out

    def moved(self, blocks, long_, order):
        """Blocks with a part of a thread at every other place of the order."""
        for n, part in self.parts(blocks, long_, order):
            color, mine = blocks[n]
            rest = [*blocks[:n], (color, mine - part), *blocks[n + 1 :]]
            for place in range(len(rest) + 1):
                yield [*rest[:place], (color, set(part)), *rest[place:]]

    def best(self, ways, blocks, long_, order, limit, progress):
        """The trial with the fewest long moves, or None if none has fewer than now.

        A quick look at every trial gives the order in which they are measured. The first
        one without a long move ends the search. So does a better one among the first
        `MEASURED`, because a customer waits for the answer.
        """
        ranked = []
        for n, trial in enumerate(ways(blocks, long_, order)):
            if any(a[0] == b[0] for a, b in zip(trial, trial[1:])):
                continue
            if len(trial) > limit or not self.allowed(trial):
                continue
            progress("another visit of a thread")
            ranked.append((self.value(trial, self.travel(trial, quick=True)), n, trial))
        ranked.sort(key=lambda v: v[:2])
        found = []
        for place, (_, n, trial) in enumerate(ranked):
            if found and place >= MEASURED:
                break
            got = self.travel(trial)
            if got[2]["opens_far"]:
                # The way to the first stitch would read like a cut.
                continue
            if len(got[0]) < len(long_):
                found.append((self.value(trial, got), n, trial, got))
                if not got[0]:
                    break
        return min(found, key=lambda v: v[:2])[2:] if found else None

    @staticmethod
    def value(trial, got):
        """How good an order is: fewer long moves first, then fewer stops."""
        long_, _, report = got
        return (
            report["opens_far"],
            len(long_),
            len(trial),
            round(sum(m for *_, m in long_), 3),
            report["total_move_mm"],
        )

    def run(self, blocks, most, progress):
        """Blocks without a long move, or None. Every step takes the best new visit."""
        limit = len(blocks) + most
        long_, order, _ = self.travel(blocks)
        while long_:
            for ways in (self.moved, self.bridges):
                # Bridges cost more stops. They are for what a moved part cannot do.
                found = self.best(ways, blocks, long_, order, limit, progress)
                if found:
                    break
            else:
                return None
            blocks, (long_, order, _) = found
        return blocks


def _edits(graph, old, blocks):
    """The found blocks as edits, one for each added visit."""
    names, first = {}, {}
    for n, (color, mine) in enumerate(blocks):
        first.setdefault(color, []).append(n)
    used = set(graph.colors)
    new = []
    for color, at in first.items():
        # The largest block keeps the name of the thread.
        main = max(at, key=lambda n: (len(blocks[n][1]), -n))
        names[main] = color
        for n in at:
            if n != main:
                stem = re.sub(r"-visit-\d+$", "", color)
                name = next(
                    v for k in range(2, 100) if (v := f"{stem}-visit-{k}") not in used
                )
                used.add(name)
                names[n] = name
                new.append((n, color))
    edits = []
    for step, (n, color) in enumerate(new):
        # Threads that a later edit adds are not known yet.
        later = {m for m, _ in new[step + 1 :]}
        order = [names[m] for m in range(len(blocks)) if m not in later]
        edits.append(
            dict(
                op="split_thread",
                color=color,
                objects=sorted(blocks[n][1]),
                order=order,
            )
        )
    return edits


def visits(graph, document, profile, *, first=None, most=6, progress=lambda *_: None):
    """(edits, graph, document, facts) that this profile can carry, or None.

    The result is planned completely. It counts only when no long move is left. `first`
    holds the first plan of every object, see `digitize`. The search starts from them,
    so that the edits alone lead to the same stitches again.
    """
    if not long_moves(document, profile):
        return None
    if {o.id for o in graph.active} != {p["object"]["id"] for p in document["plans"]}:
        return None
    fabric = graph.metrics.get("fabric")
    plans = {}
    for o in graph.active:
        plans[o.id] = (first or {}).get(o.id)
        if plans[o.id] is None:
            progress("sewing " + o.id)
            plans[o.id] = plan_object(o, fabric=fabric)
    begun, mine = [], {}
    for c in document.get("commands", ()):
        if c["op"] == "STITCH":
            color = c["color"].removeprefix("color-")
            if color not in mine:
                begun.append(color)
            mine.setdefault(color, set()).add(c["region"])
    ids = {region_id(o): o.id for o in graph.active}
    blocks = [(color, {ids[r] for r in mine[color]}) for color in begun]
    found = _Search(graph, plans, profile).run(blocks, most, progress)
    if not found or len(found) == len(blocks):
        return None
    edits = _edits(graph, blocks, found)
    try:
        now = apply_edits(graph, edits)
    except GraphError:
        return None
    # Only thread names changed, so every plan holds.
    known = {o.id: (o, _recolored(plans[o.id], "color-" + o.color)) for o in now.active}
    doc, _ = digitize(now, known=known, progress=progress)
    if long_moves(doc, profile):
        return None
    ops = [c["op"] for c in doc["commands"]]
    old = [c["op"] for c in document["commands"]]
    facts = dict(
        profile=profile,
        added_stops=ops.count("COLOR_CHANGE") - old.count("COLOR_CHANGE"),
        cuts_before=old.count("TRIM"),
        cuts=ops.count("TRIM"),
        stitches_before=old.count("STITCH"),
        stitches=ops.count("STITCH"),
        operator="Load the same spool again, or map both color numbers to one needle.",
    )
    return edits, now, doc, facts


def _recolored(plan, color):
    """The same plan under the name of another visit."""
    if plan["color"] == color:
        # Most objects keep their thread. A copy of each would double a large design.
        return plan

    def walk(v):
        if isinstance(v, dict):
            return {
                k: color if k == "color_id" and x is not None else walk(x)
                for k, x in v.items()
            }
        if isinstance(v, (list, tuple)):
            return type(v)(walk(x) for x in v)
        return v

    return dict(plan, color=color, layers=walk(plan["layers"]))


def offer(graph, document, profiles=("brother-pr1050x-j5",), **settings):
    """The change as a proposal, with its price, or None."""
    for profile in profiles:
        found = visits(graph, document, profile, **settings)
        if not found:
            continue
        edits, _, _, facts = found
        n = facts["added_stops"]
        return dict(
            key="extra_visits",
            separate=True,
            title=f"Sew with {n} more color stop{'s' if n != 1 else ''} for {profile}",
            reason=(
                "Two parts of one thread lie too far apart for this machine setting. "
                "The thread is sewn in several visits. " + facts["operator"]
            ),
            visible_change="none in the picture, but the machine stops more often",
            edits=edits,
            details=[
                dict(facts, objects=e["objects"], edits=[k])
                for k, e in enumerate(edits)
            ],
        )
    return None
