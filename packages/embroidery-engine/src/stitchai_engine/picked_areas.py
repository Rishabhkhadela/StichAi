"""Areas that a person marked in the picture as artwork or as bare cloth.

An area is a dict with `kind`, "artwork" or "cloth", and `points`, the corners of a closed
outline in pixels of the original picture. It overrules what the reading would decide on
its own. The comparison with the picture uses the same areas, because they are a decision
about the picture and not a result of the reading. A later area lies on top of an earlier
one, so that a correction can be corrected.
"""

import math

import numpy as np
from PIL import Image, ImageDraw

KINDS = ("artwork", "cloth")
MOST, CORNERS = 64, 400


def checked(areas):
    """The areas as plain tuples, or a clear refusal."""
    out = []
    if len(areas) > MOST:
        raise ValueError(f"at most {MOST} marked areas are allowed")
    for a in areas:
        if not isinstance(a, dict) or set(a) != {"kind", "points"}:
            raise ValueError("a marked area needs a kind and points")
        if a["kind"] not in KINDS:
            raise ValueError("a marked area is artwork or cloth")
        points = a["points"]
        if not 3 <= len(points) <= CORNERS:
            raise ValueError(f"a marked area has 3 to {CORNERS} corners")
        for q in points:
            if len(q) != 2 or any(
                type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1e5
                for v in q
            ):
                raise ValueError("a corner of a marked area is no pixel position")
        corners = [[round(float(v), 2) for v in q] for q in points]
        out.append(dict(kind=a["kind"], points=corners))
    return tuple(out)


def masks(areas, size, scale=1.0, corner=(0, 0)):
    """(artwork, cloth) as boolean pictures of `size`, or None without areas.

    `corner` is where the picture starts in the original, and `scale` its reduction.
    """
    if not areas:
        return None
    out = Image.new("L", size, 0)
    pen = ImageDraw.Draw(out)
    for a in areas:
        ring = [
            ((x - corner[0]) * scale - 0.5, (y - corner[1]) * scale - 0.5)
            for x, y in a["points"]
        ]
        pen.polygon(ring, fill=1 + KINDS.index(a["kind"]))
    seen = np.asarray(out)
    return seen == 1, seen == 2
