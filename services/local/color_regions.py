"""Four-connected color components and eight-connected negative space."""

import numpy as np


def components(plane, diagonal=False):
    """Union matching horizontal runs with those on the preceding row."""
    if plane.ndim != 2 or plane.size > 1024**2 or plane.size == 0:
        raise ValueError("Expected a nonempty label plane up to one megapixel")
    tags = np.empty(plane.shape, dtype=np.int32)
    parent = []

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for y, row in enumerate(plane):
        bounds = [0, *np.flatnonzero(row[1:] != row[:-1]) + 1, len(row)]
        for a, b in zip(bounds, bounds[1:]):
            key = len(parent)
            parent.append(key)
            tags[y, a:b] = key
            if y:
                for x in range(
                    max(0, a - int(diagonal)), min(len(row), b + int(diagonal))
                ):
                    if plane[y - 1, x] == row[a]:
                        parent[root(int(tags[y - 1, x]))] = root(key)
    lookup = np.array([root(k) for k in range(len(parent))], dtype=np.int32)
    return lookup[tags]


def tidy(labels, minimum):
    """Optional review edit. Keep large elements and all internal negative space."""
    if not 2 <= minimum <= 512:
        raise ValueError("Choose a review threshold from 2 to 512 pixels")
    ids = components(labels > 0)
    areas = np.bincount(ids.ravel())
    areas[np.unique(ids[labels == 0])] = 0
    if not areas.max():
        raise ValueError("No visible motif")
    clean = np.where(ids == areas.argmax(), labels, 0).astype(np.uint8)
    ids = components(clean)
    areas = np.bincount(ids.ravel())
    small = (areas[ids] < minimum) & (clean > 0)
    # Simultaneous merge by shared boundary with larger adjacent color regions.
    # Transparent pixels are never filled. Keep islands lacking a larger neighbor.
    edges = []
    for axis in (0, 1):
        ix = np.swapaxes(ids, 0, axis)
        colors = np.swapaxes(clean, 0, axis)
        mask = np.swapaxes(small, 0, axis)
        for step in (1, -1):
            src, dst = (
                (slice(None, -1), slice(1, None))
                if step == 1
                else (slice(1, None), slice(None, -1))
            )
            adjacent = mask[src] & ~mask[dst] & (colors[dst] != 0)
            edges.extend(zip(ix[src][adjacent], colors[dst][adjacent]))
    if edges:
        pairs, counts = np.unique(np.asarray(edges), axis=0, return_counts=True)
        winner = np.zeros(len(areas), dtype=np.uint8)
        for k in np.argsort(counts, kind="stable"):
            region, color = pairs[k]
            winner[region] = color
        chosen = winner[ids]
        clean[chosen > 0] = chosen[chosen > 0]
    return clean
