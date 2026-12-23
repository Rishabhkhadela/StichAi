"""Needle points that lie almost on top of each other."""

import math

import numpy as np


def near_duplicates(points, radius):
    """How many points land close to an earlier, slightly different point.

    A lower bound: each cell of the size of `radius` remembers its first point only.
    """
    if len(points) < 2:
        return 0
    p = np.asarray(points, dtype=float)
    cell = np.floor(p / radius).astype(np.int64)
    code = cell[:, 0] * 2**31 + cell[:, 1]
    cells, first, owner = np.unique(code, return_index=True, return_inverse=True)
    # Only points with a neighbor can count. Most designs have none on the stitch grid.
    busy = np.zeros(len(cells), dtype=bool)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i or j:
                busy |= np.isin(cells + i * 2**31 + j, cells, assume_unique=True)
    busy[owner[(p != p[first][owner]).any(axis=1)]] = True
    known, near = {}, 0
    for n in np.flatnonzero(busy[owner]).tolist():
        spot = tuple(p[n].tolist())
        a, b = cell[n].tolist()
        near += any(
            0 < math.dist(spot, q) <= radius
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
            if (q := known.get((a + i, b + j))) is not None
        )
        known.setdefault((a, b), spot)
    return near
