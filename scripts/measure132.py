"""Advisory full-resolution pixel measurements. No engine planning or approval."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/local"))
from color_regions import components


def spans(mask):
    ids = components(mask)
    areas = np.bincount(ids.ravel())
    selected = np.unique(ids[mask != 0])
    return selected, areas


def counters(mask):
    ids = components(mask, diagonal=True)
    border = np.unique(np.concatenate((ids[0], ids[-1], ids[:, 0], ids[:, -1])))
    enclosed = np.setdiff1d(np.unique(ids[~mask]), border)
    return len(enclosed), int(np.isin(ids, enclosed).sum())


def measurements(im, swatches, width):
    arr = np.asarray(im.convert("RGBA"))
    rgb = arr[:, :, :3].astype(np.int32)
    visible = arr[:, :, 3] >= 128
    palette = np.asarray(swatches)
    dist = np.stack(
        [((rgb - color) ** 2).sum(axis=-1) for color in palette.astype(np.int32)],
        axis=-1,
    )
    labels = dist.argmin(axis=-1).astype(np.uint8)
    labels[~visible] = 0
    nearest = np.sqrt(np.partition(dist, 1, axis=-1)[:, :, :2])
    ink = labels != 0
    ids, sizes = spans(labels)
    union, areas = spans(ink)
    holes, pixels = counters(ink)
    horizontal = vertical = small = steps = edges = 0
    for axis in (0, 1):
        x = np.swapaxes(labels, 0, axis)
        start = np.ones_like(x, dtype=bool)
        start[1:] = x[1:] != x[:-1]
        end = np.ones_like(x, dtype=bool)
        end[:-1] = start[1:]
        lengths = np.flatnonzero(end.T.ravel()) - np.flatnonzero(start.T.ravel()) + 1
        colors = x.T[start.T]
        fine = int(lengths[(colors > 0) & (lengths * width / im.width < 1)].sum())
        if axis:
            horizontal = fine
        else:
            vertical = fine
        v = np.swapaxes(visible, 0, axis)
        ok = v[1:] & v[:-1]
        change = np.max(np.abs(np.diff(np.swapaxes(rgb, 0, axis), axis=0)), axis=2)
        small += int((ok & (change > 0) & (change <= 12)).sum())
        steps += int(ok.sum())
        edges += int((x[1:] != x[:-1]).sum())
    return dict(
        size=im.size,
        mm=[width, round(width * im.height / im.width, 4)],
        opaque_pixels=int(visible.sum()),
        unique_visible_rgb=int(len(np.unique(rgb[visible], axis=0))),
        near_white_visible=int(((rgb.min(axis=-1) >= 245) & visible).sum()),
        nearest_swatch_pixels=np.bincount(
            labels.ravel(), minlength=len(swatches)
        ).tolist(),
        ambiguous_visible_pixels=int(
            ((nearest[:, :, 1] - nearest[:, :, 0] < 12) & visible).sum()
        ),
        substrate_or_transparent_pixels=int((~ink).sum()),
        ink_pixels=int(ink.sum()),
        four_connected_color_regions=len(ids),
        four_connected_foreground_components=len(union),
        largest_foreground_pixels=int(areas[union].max(initial=0)),
        color_regions_under_16_pixels=int((sizes[ids] < 16).sum()),
        enclosed_background_count=holes,
        enclosed_background_pixels=pixels,
        horizontal_sub_mm_fraction=round(horizontal / max(1, int(ink.sum())), 5),
        vertical_sub_mm_fraction=round(vertical / max(1, int(ink.sum())), 5),
        gradual_rgb_step_fraction=round(small / max(steps, 1), 5),
        label_edge_pairs=edges,
    )


def main(folder):
    manifest = json.loads((folder / "review.json").read_bytes())
    swatches = manifest["versions"][-1]["edit"]["swatches"]
    result = dict(
        swatches=swatches,
        method="Nearest Euclidean RGB. First swatch and transparent pixels treated as substrate. Ambiguous means nearest distances differ by less than 12. Gradient proxy counts max channel steps 1 to 12 on opaque neighbors. Narrow proxy counts foreground pixels in same-class axis runs under 1 mm. Eight-connected enclosed substrate is distinct from Studio per-region counters. No stitch eligibility is implied.",
        versions={},
    )
    for item in manifest["versions"]:
        file = folder / (item["name"] + ".png")
        if hashlib.sha256(file.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("Unexpected artwork hash")
        with Image.open(file) as im:
            m = measurements(im, swatches, manifest["width_mm"])
        result["versions"][item["name"]] = m
        print(
            item["name"],
            m["four_connected_color_regions"],
            m["enclosed_background_count"],
            flush=True,
        )
    (folder / "measurements.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
