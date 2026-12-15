"""Measure lossless raster ownership and adjacency. Review only, no reduced production caps."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from stitchai_engine.palette_review import analyze


def scan(image):
    # Preserve separate channels, including the RGB of transparent pixels.
    rgba = np.asarray(image.convert("RGBA"))
    h, w = rgba.shape[:2]
    if h * w > 65536:
        raise ValueError("bounded review only")
    colors, index = np.unique(rgba.reshape(-1, 4), axis=0, return_inverse=True)
    labels = index.reshape(h, w).astype("<u2")
    spans = []
    edges = Counter()
    for y, line in enumerate(labels):
        splits = np.r_[0, np.flatnonzero(line[1:] != line[:-1]) + 1, w]
        for a, b in zip(splits, splits[1:]):
            spans.append((b - a, line[a]))
        for a, b in zip(line[:-1], line[1:]):
            if a != b:
                edges[min(a, b), max(a, b)] += 1
        if y:
            for a, b in zip(labels[y - 1], line):
                if a != b:
                    edges[min(a, b), max(a, b)] += 1
    # Pixel count bounds do not imply short scanlines. Use a uint32 length.
    packed = np.array(spans, dtype=[("length", "<u4"), ("label", "<u2")])
    restored = np.repeat(packed["label"], packed["length"]).reshape(h, w)
    assert np.array_equal(colors[restored], rgba)
    return dict(
        raw_rgba=rgba.nbytes,
        palette_rgba_bytes=colors.nbytes,
        index_bytes=labels.nbytes,
        run_bytes=packed.nbytes,
        scan_runs=len(spans),
        shared_edge_pairs=len(edges),
        interface_pixels=sum(edges.values()),
        roundtrip_rgba=True,
    )


def study(root):
    items = []
    for row in json.loads((root / "before/matrix.json").read_bytes()):
        if not row["resource"]:
            continue
        case = row["case"]
        src = next((root / "before" / case).glob("source.*"))
        with Image.open(src) as image:
            original = scan(image)
            proposals = analyze(image.convert("RGBA"), 8)
        for item in proposals:
            item["compact"] = scan(item.pop("preview"))
        items.append(
            dict(
                case=case,
                source=hashlib.sha256(src.read_bytes()).hexdigest(),
                original=original,
                alternatives=proposals,
                production="RESOURCE_LIMIT_EXCEEDED",
                reason="Storage roundtrip does not reduce geometric components. No automatic palette change.",
            )
        )
    assert len(items) == 6
    (root / "segmentation_report.json").write_text(json.dumps(items, indent=2))


if __name__ == "__main__":
    study(Path("outputs/phase12.8"))
