"""Open-route two-opt over reversible horizontal rows in a single top layer."""

import numpy as np
import shapely as sh


def alternatives(nodes, variants, cfg):
    count = len(nodes)
    if (
        not 2 <= count <= (360 if cfg.search == "contour-7" else 180)
        or cfg.trim_before
        or cfg.reinforce
        or cfg.direct
        or cfg.trim_policy != "conservative"
    ):
        return
    first = next(iter(nodes.values()))
    if not all(
        n.strategy == "tatami"
        and n.reversible
        and n.travel_guard is first.travel_guard
        and n.guard is n.travel_guard
        for n in nodes.values()
    ):
        return
    keys = list(nodes)
    index = {k: i * 2 for i, k in enumerate(keys)}
    pts = np.asarray([p for n in nodes.values() for p in (n.points[0], n.points[-1])])
    distances = np.hypot(*(pts[:, None, :] - pts[None, :, :]).transpose(2, 0, 1))
    # One extra cut dominates any saving on legal transfers. Limit visibility
    # work to short edges. All actual transitions are subsequently replayed.
    cost = 10000 + np.minimum(distances, 40)
    a, b = np.nonzero(np.triu((distances <= cfg.threshold) & (distances > 0), 1))
    ok = sh.covers(
        first.travel_guard, sh.linestrings(np.stack([pts[a], pts[b]], axis=1))
    )
    a, b = a[ok], b[ok]
    cost[a, b] = cost[b, a] = distances[a, b]
    extended = cfg.search in ("contour-5", "contour-6", "contour-7")
    if cfg.search == "contour-5":
        # Visibility at both scales is a ranking hint only. All candidates
        # still undergo replay and the exact machine compiler.
        from .machine_export import grid

        rounded = np.array([[grid(x) / 10, grid(y) / 10] for x, y in pts])
        safe = sh.covers(
            first.travel_guard,
            sh.linestrings(np.stack([rounded[a], rounded[b]], axis=1)),
        )
        cost[a[~safe], b[~safe]] = cost[b[~safe], a[~safe]] = (
            10000 + distances[a[~safe], b[~safe]]
        )
    cost[distances == 0] = 0
    cost = np.pad(cost, ((0, 1), (0, 1)))
    i, j = np.triu_indices(count + 1, 1)

    def improve(seq):
        moves = 0
        for _ in range(120 if cfg.search == "contour-7" else 36):
            start = np.r_[seq, -1]
            end = np.r_[-1, seq ^ 1]
            old = cost[end, start]
            if old.max() < 10000:
                break
            # Only consider moves touching a cut. Reversing an interior
            # chain preserves every undirected transfer inside that chain.
            mask = (old[i] >= 10000) | (old[j] >= 10000)
            l, r = i[mask], j[mask]
            change = cost[end[l], end[r]] + cost[start[l], start[r]] - old[l] - old[r]
            best = change.argmin()
            if change[best] >= -1e-7:
                if extended and moves < 3 and relocate(seq, cost):
                    moves += 1
                    continue
                break
            part = slice(l[best], r[best])
            seq[part] = seq[part][::-1] ^ 1
        return tuple(int(x) for x in seq)

    candidates = set()
    for v in variants[:12]:
        order = v["order"]
        candidates.add(improve(np.array([index[k] + int(rev) for k, rev in order])))

    if extended:
        for seed in reseed(cost, count):
            candidates.add(improve(seed))

    def score(seq):
        return (sum(cost[x ^ 1, y] for x, y in zip(seq, seq[1:])), seq)

    for seq in sorted(candidates, key=score)[:3]:
        yield [(keys[k // 2], bool(k % 2)) for k in seq]


def reseed(cost, count):
    """Start at constrained row ends. Each interval is consumed once in either orientation."""
    choices = cost[:-1, :-1]
    degree = (choices < 10000).sum(axis=1)
    starts = sorted(range(2 * count), key=lambda k: (degree[k], k))
    for first in dict.fromkeys(starts[:4] + [0, 1, 2 * count - 2, 2 * count - 1]):
        active = np.zeros(2 * count)
        order = [first]
        for _ in range(1, count):
            last = order[-1]
            active[last] = active[last ^ 1] = np.inf
            nxt = (choices[last ^ 1] + active).argmin()
            order.append(int(nxt))
        yield np.array(order)


def relocate(seq, cost):
    """A three-edge move after two-opt stalls. Move an intact block past its neighbor.

    Breaks a,b,c become start(b), start(a), start(c) at the new junctions.
    Interior transfers are unchanged. The virtual endpoints have zero cost.
    """
    n = len(seq)
    i, j = np.triu_indices(n + 1, 1)
    starts = np.r_[seq, -1]
    ends = np.r_[-1, seq ^ 1]
    old = cost[ends, starts]
    best = -1e-7
    move = None
    for gap in np.flatnonzero(old >= 10000)[:4]:
        # Two additional boundaries. Sorting the three positions handles
        # moving either neighbor, including prefix and suffix rotations.
        keep = (i != gap) & (j != gap)
        a = np.minimum(i[keep], gap)
        c = np.maximum(j[keep], gap)
        b = i[keep] + j[keep] + gap - a - c
        if not len(a):
            continue
        delta = (
            cost[ends[a], starts[b]]
            + cost[ends[c], starts[a]]
            + cost[ends[b], starts[c]]
            - old[a]
            - old[b]
            - old[c]
        )
        k = delta.argmin()
        if delta[k] < best:
            best = delta[k]
            move = a[k], b[k], c[k]
    if move is None:
        return False
    a, b, c = move
    seq[a:c] = np.r_[seq[b:c], seq[a:b]]
    return True


def regional_orders(nodes, variants, cfg):
    """Optimize contiguous reversible fill blocks without changing region visits."""
    from itertools import groupby

    for variant in variants[:2]:
        trial = []
        for _, group in groupby(
            variant["order"], key=lambda pair: nodes[pair[0]].region
        ):
            block = list(group)
            local = {key: nodes[key] for key, _ in block}
            candidate = next(alternatives(local, [{"order": block}], cfg), None)
            if not candidate:
                trial.extend(block)
                continue
            # The local graph has no boundary costs. Pick its orientation
            # relative to the actual preceding exit, then replay the full route.
            if trial:
                k, rev = trial[-1]
                if isinstance(rev, bool):
                    import math

                    point = nodes[k].points[0 if rev else -1]
                    backward = [(key, not flip) for key, flip in reversed(candidate)]

                    def gap(order, point=point):
                        first, flip = order[0]
                        return math.dist(point, nodes[first].points[-1 if flip else 0])

                    candidate = min((candidate, backward), key=gap)
            trial.extend(candidate)
        if trial != variant["order"]:
            yield trial


def short_transfers(nodes, variants, cfg):
    """Try monotone component visits inside each existing thread block.

    Reversal is whole-chain only. Distance is a ranking hint, never a
    replacement for replay or the controller's count and movement checks.
    """
    from itertools import groupby
    from math import dist

    if not all(n.strategy == "tatami" and n.reversible for n in nodes.values()):
        return
    if cfg.trim_before or cfg.reinforce or cfg.direct:
        return
    for v in variants:
        order = v["order"]
        groups = [
            list(group) for _, group in groupby(order, key=lambda k: nodes[k[0]].region)
        ]
        if len(groups) > 16 or len(set(nodes[g[0][0]].region for g in groups)) != len(
            groups
        ):
            continue

        def center(group):
            a, b, c, d = nodes[group[0][0]].guard.bounds
            return ((a + c) / 2, (b + d) / 2)

        centers = list(map(center, groups))
        axis = max(
            (0, 1),
            key=lambda i: max(p[i] for p in centers) - min(p[i] for p in centers),
        )
        for reverse in [False, True]:
            sorted_blocks = []
            desc = reverse
            for _, block in groupby(groups, key=lambda g: nodes[g[0][0]].color):
                sorted_blocks.extend(
                    sorted(block, key=lambda g: center(g)[axis], reverse=desc)
                )
                desc = not desc
            states = [(0.0, (0.0, 0.0), [])]
            for group in sorted_blocks:
                options = []
                for chain in (group, [(k, not rev) for k, rev in reversed(group)]):
                    k, rev = chain[0]
                    entry = nodes[k].points[-1 if rev else 0]
                    k, rev = chain[-1]
                    end = nodes[k].points[0 if rev else -1]

                    def score(state, entry=entry):
                        value, start, _ = state
                        gap = max(abs(a - b) for a, b in zip(entry, start))
                        return value + dist(start, entry) + 1000 * (gap > 24.2)

                    best = min(states, key=score)
                    options.append((score(best), end, best[2] + chain))
                states = options
            yield min(states, key=lambda x: x[0])[2]
