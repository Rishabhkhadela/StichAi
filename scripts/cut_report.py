"""Which cuts of a finished design cannot be avoided, and which might be.

    python scripts/cut_report.py DESIGN.stai...

One JSON line for each design. The bound holds for the shapes, threads and thread order
of that file, and for one rule: no connecting thread may be seen. A way between two parts
of one color stays hidden only below thread of that color, or below thread that is sewn
later. Parts that no such area joins need a cut between them, however clever the route.

    cuts         cuts in the file
    unavoidable  cuts that every order and route needs under this rule
    colors       how many of them are needed anyway because the thread changes
    apart        how many separate two parts of one color that lie apart on bare cloth
                 or on earlier thread
    avoidable    the rest. An upper limit: a way also has to meet stitch length, density
                 and layer order, which the bound does not look at
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from stitchai_engine import stai
from stitchai_engine.imaging import closing, components, erode

THREAD = 0.4
# Counted on a grid. Every rounding goes in favor of a way, so the bound stays a bound.
CELL = 0.05


def visits(doc):
    """Stitches of every object visit: (color, points), in the order of sewing."""
    here, last, out = None, None, []
    for c in doc["commands"]:
        p = c["point"]
        if c["op"] == "STITCH" and here is not None and p:
            if last != (c["color"], c["region"]):
                last = c["color"], c["region"]
                out.append((c["color"], [here]))
            out[-1][1].append(tuple(p))
        if p:
            here = tuple(p)
    return out


def report(doc):
    seq = visits(doc)
    cuts = sum(c["op"] == "TRIM" for c in doc["commands"])
    if not seq:
        return dict(cuts=cuts, unavoidable=0, colors=0, apart=0, avoidable=cuts)
    every = np.array([p for _, points in seq for p in points])
    low = every.min(axis=0) - 1
    wide, high = (np.ceil((every.max(axis=0) + 1 - low) / CELL)).astype(int)
    blocks = []
    for color, points in seq:
        if not blocks or blocks[-1][0] != color:
            blocks.append((color, []))
        cells = (np.array(points) - low) / CELL
        blocks[-1][1].append([tuple(p) for p in cells])
    later, parts = np.zeros((high, wide), dtype=bool), 0
    for _, lines in reversed(blocks):
        image = Image.new("1", (int(wide), int(high)))
        pen = ImageDraw.Draw(image)
        for line in lines:
            pen.line(line, fill=1, width=round(THREAD / CELL) + 1)
        # Closing fills the gaps between neighboring rows, which do not show the cloth.
        later |= closing(np.asarray(image), round(0.15 / CELL))
        # A hidden thread keeps nearly its whole width under the cover.
        labels, _ = components(erode(later, round(THREAD / 2 / CELL) - 1), limit=10**7)
        parts += _groups(lines, labels)
    least = min(max(parts - 1, 0), cuts)
    colors = min(len(blocks) - 1, least)
    return dict(
        cuts=cuts,
        unavoidable=least,
        colors=colors,
        apart=least - colors,
        avoidable=cuts - least,
    )


def _groups(lines, labels):
    """How many groups of visits remain when visits in one covered area are one."""
    parent = list(range(int(labels.max()) + 1 + len(lines)))
    first = len(parent) - len(lines)

    def top(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for n, line in enumerate(lines):
        x, y = np.array(line).round().astype(int).T
        near = [labels[y + j, x + i] for i in (-2, 0, 2) for j in (-2, 0, 2)]
        for label in np.unique(near):
            if label:
                parent[top(int(label))] = top(first + n)
    return len({top(first + n) for n in range(len(lines))})


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for name in sys.argv[1:]:
        doc = stai.parse(Path(name).read_bytes())
        print(json.dumps(dict(design=name, **report(doc))), flush=True)
