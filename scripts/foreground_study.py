"""What is artwork and what is cloth: the engine beside optional AI models.

    foreground_study.py propose PICTURES MODELS OUT       AI masks (needs onnxruntime)
    foreground_study.py engine PICTURES GRAPHS NAME OUT   masks of finished conversions
    foreground_study.py points PICTURES OUT NAME...       points to label, as sheets
    foreground_study.py score OUT LABELS.json... --names a,b
    foreground_study.py areas PICTURES OUT MODEL ENGINE FOLDER
                                 where a model and the engine disagree, for Studio

PICTURES is a manifest with `id`, `file` and `crop` for every case. The AI models are
no part of the product. They run on this computer, and no picture leaves it. A mask is a
PNG of the cropped picture, at most `SIDE` pixels wide or high: white is artwork.

The labels come from people or from readers who see only the picture with numbered
points, never a mask or a result. Half of the points lie anywhere, the others where the
methods disagree. Every point counts by the share of the picture that it stands for.

The files of `areas` can be loaded in both Studios under "Load proposed areas". A person
checks them there. Nothing in the engine reads a mask.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SIDE = 1000
MEAN, STD = np.array([0.485, 0.456, 0.406]), np.array([0.229, 0.224, 0.225])
KINDS = ("artwork", "cloth", "surroundings", "unclear")
# Points anywhere and points where the methods disagree, for each picture.
ANYWHERE, DISPUTED = 20, 20
# Limits of the Studio, and the smallest area worth a question, in mm² at 100 mm.
AREAS, CORNERS, WORTH = 64, 390, 3.0


def cases(manifest):
    return json.loads(Path(manifest).read_text("utf-8"))["cases"]


def picture(case):
    im = Image.open(case["file"]).convert("RGB").crop(case["crop"])
    im.thumbnail((SIDE, SIDE), Image.LANCZOS)
    return im


def tensor(im, side=1024):
    a = np.asarray(im.resize((side, side), Image.BILINEAR), dtype=np.float32) / 255
    return ((a - MEAN) / STD).astype(np.float32).transpose(2, 0, 1)[None]


def save(mask, im, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    full = Image.fromarray(np.asarray(mask, dtype=np.float32), "F")
    full = np.asarray(full.resize(im.size, Image.BILINEAR)) > 0.5
    Image.fromarray(full.astype(np.uint8) * 255).save(path)
    return float(full.mean())


def silhouette(session, im):
    """One mask of what stands in front, as a background remover sees it."""
    out = session.run(None, {"input_image": tensor(im)})[0][0, 0]
    return 1 / (1 + np.exp(-out))


def segments(encoder, decoder, im, grid=20, sure=0.8, most=0.4):
    """Everything that a promptable model finds from a grid of points.

    The model names no foreground. A part that covers much of the picture, or that runs
    along much of its border, is taken as ground.
    """
    names = [v.name for v in encoder.get_outputs()]
    seen = encoder.run(None, {"pixel_values": tensor(im)})
    found = np.zeros((256, 256), dtype=np.float32)
    spots = (np.arange(grid) + 0.5) * 1024 / grid
    points = [(x, y) for y in spots for x in spots]
    for k in range(0, len(points), 8):
        some = np.array(points[k : k + 8], dtype=np.float32)
        n = len(some)
        # The model takes one prompt for each copy of the picture.
        feed = {v: np.repeat(a, n, axis=0) for v, a in zip(names, seen)}
        feed.update(
            input_points=some[:, None, None],
            input_labels=np.ones((n, 1, 1), dtype=np.int64),
            input_boxes=np.zeros((n, 0, 4), dtype=np.float32),
        )
        scores, masks = decoder.run(None, feed)[:2]
        for score, options in zip(scores[:, 0], masks[:, 0]):
            for good, m in zip(score, options):
                part = m > 0
                rim = np.concatenate([part[0], part[-1], part[:, 0], part[:, -1]])
                if good >= sure and part.mean() < most and rim.mean() < 0.25:
                    found = np.maximum(found, part)
    return found


def propose(manifest, models, out):
    """AI masks of every picture that has none yet. One model is loaded at a time."""
    import gc

    import onnxruntime
    import psutil

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2
    # The reserve of the runtime grows to several gigabytes. This is a little slower.
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False

    # A graphics card is used if there is one. It is not needed.
    here = onnxruntime.get_available_providers()
    devices = [n for n in ("CUDA", "CPU") if n + "ExecutionProvider" in here]
    devices = [n + "ExecutionProvider" for n in devices]

    def load(name):
        at = str(Path(models, name))
        return onnxruntime.InferenceSession(at, options, providers=devices)

    def promptable():
        parts = "vision_encoder", "prompt_encoder_mask_decoder"
        see, tell = (load(f"sam2/{n}.onnx") for n in parts)
        return lambda im: segments(see, tell, im)

    def remover():
        cut = load("birefnet/model.onnx")
        return lambda im: silhouette(cut, im)

    at = Path(out, "ai_runtime.json")
    facts = json.loads(at.read_text("utf-8")) if at.exists() else {}
    for name, prepare in (("birefnet", remover), ("sam2", promptable)):
        mine = facts.setdefault(name, dict(pictures={}))
        todo = [
            c for c in cases(manifest) if not Path(out, name, c["id"] + ".png").exists()
        ]
        if not todo:
            continue
        start = time.perf_counter()
        work = prepare()
        mine["load_seconds"] = round(time.perf_counter() - start, 1)
        for case in todo:
            im, start = picture(case), time.perf_counter()
            share = save(work(im), im, Path(out, name, case["id"] + ".png"))
            took = round(time.perf_counter() - start, 1)
            row = dict(seconds=took, artwork_share=round(share, 4))
            mine["pictures"][case["id"]] = row
            memory = psutil.Process().memory_info()
            mine["peak_memory_mb"] = memory.peak_pagefile // 2**20
            print(case["id"], name, row, mine["peak_memory_mb"], "MB", flush=True)
            at.write_text(json.dumps(facts, indent=1), "utf-8")
        del work
        gc.collect()


def engine(manifest, graphs, name, out):
    """Masks of everything a conversion took for artwork, the listed marks included."""
    from stitchai_engine import source_audit
    from stitchai_engine.object_graph import ObjectGraph

    for case in cases(manifest):
        at = Path(graphs.replace("{id}", case["id"]))
        if not at.exists():
            print(case["id"], name, "no result", flush=True)
            continue
        graph = ObjectGraph.from_dict(json.loads(at.read_text("utf-8")))
        v = source_audit.scene(
            Path(case["file"]).read_bytes(), graph, dict(commands=())
        )
        mask = np.zeros(v.size[::-1], dtype=bool)
        for o in graph.active:
            if o.polygon is not None and o.kind != "line_drawing":
                source_audit._paint(mask, o.polygon, v)
            lines = Image.new("1", v.size)
            pen = ImageDraw.Draw(lines)
            for s in o.strokes:
                wide = max(1, round(float(np.median(s.widths)) / v.unit))
                pen.line([v.pixel(*p) for p in s.points], fill=1, width=wide)
            mask |= np.asarray(lines)
        im = picture(case)
        # The scene works on the same crop, only at another scale.
        share = save(mask, im, Path(out, name, case["id"] + ".png"))
        print(case["id"], name, round(share, 4), flush=True)


def points(manifest, out, names):
    """Draw numbered points, and a sheet with a close view of each one."""
    out = Path(out)
    rows = {}
    for case in cases(manifest):
        im, rng = picture(case), np.random.default_rng(int(case["sha256"][:8], 16))
        w, h = im.size
        split = disputed(out, names, case["id"])
        spots = []
        across = max(1, round((ANYWHERE * w / h) ** 0.5))
        down = -(-ANYWHERE // across)
        cells = [(i, j) for j in range(down) for i in range(across)]
        for i, j in [cells[k] for k in rng.permutation(len(cells))[:ANYWHERE]]:
            x, y = (i + rng.random()) * w / across, (j + rng.random()) * h / down
            spots.append((int(min(x, w - 1)), int(min(y, h - 1))))
        ys, xs = np.nonzero(split)
        for k in rng.permutation(len(ys)):
            if len(spots) >= ANYWHERE + DISPUTED:
                break
            spot = int(xs[k]), int(ys[k])
            # Points right beside each other would say the same thing twice.
            if all(np.hypot(spot[0] - a, spot[1] - b) > 12 for a, b in spots):
                spots.append(spot)
        spots = [spots[k] for k in rng.permutation(len(spots))]
        rows[case["id"]] = dict(points=spots, disputed_share=float(split.mean()))
        sheets(im, spots, out / "sheets", case["id"])
    text = json.dumps(dict(names=list(names), pictures=rows), indent=1)
    (out / "points.json").write_text(text, "utf-8")


def disputed(out, names, key):
    masks = [m for m in (read(out, n, key) for n in names) if m is not None]
    return np.any([m != masks[0] for m in masks[1:]], axis=0)


def read(out, name, key):
    """A mask, or None if the method had no result for this picture."""
    if not Path(out, name, key + ".png").exists():
        return None
    return np.asarray(Image.open(Path(out, name, key + ".png"))) > 127


def sheets(im, spots, folder, key, across=5, down=4, look=250):
    folder.mkdir(parents=True, exist_ok=True)
    whole = im.copy()
    pen = ImageDraw.Draw(whole)
    for k, (x, y) in enumerate(spots, 1):
        ring(pen, x, y, 7)
        pen.text((x + 9, y - 5), str(k), fill=(255, 0, 0), stroke_width=2)
        pen.text((x + 9, y - 5), str(k), fill=(255, 255, 255))
    whole.save(folder / f"{key}_overview.png")
    for page in range(0, len(spots), across * down):
        sheet = Image.new("RGB", (across * look, down * (look + 16)), "white")
        pen = ImageDraw.Draw(sheet)
        for n, (x, y) in enumerate(spots[page : page + across * down]):
            left, top = n % across * look, n // across * (look + 16)
            r = 31
            near = im.crop((x - r, y - r, x + r + 1, y + r + 1))
            near = near.resize((look - 6, look - 6), Image.NEAREST)
            sheet.paste(near, (left, top + 16))
            c = (r + 0.5) * (look - 6) / (2 * r + 1)
            ring(pen, left + c, top + 16 + c, 9)
            pen.text((left + 4, top + 3), f"point {page + n + 1}", fill=(0, 0, 0))
        sheet.save(folder / f"{key}_{page // (across * down) + 1}.png")


def ring(pen, x, y, r):
    pen.ellipse([x - r - 1, y - r - 1, x + r + 1, y + r + 1], outline=(255, 255, 255))
    pen.ellipse([x - r, y - r, x + r, y + r], outline=(255, 0, 0))


def score(out, files, names):
    """Precision and recall of every method on the points that the readers agree on."""
    out = Path(out)
    drawn = json.loads((out / "points.json").read_text("utf-8"))
    rows = drawn["pictures"]
    read_by = [json.loads(Path(f).read_text("utf-8")) for f in files]
    result = dict(names=names, pictures={}, agreement={})
    same = every = 0
    for key, row in rows.items():
        truth = []
        for k in range(len(row["points"])):
            said = {r[key][str(k + 1)] for r in read_by}
            if said - set(KINDS):
                raise SystemExit(f"{key} point {k + 1}: unknown label {said}")
            every += 1
            same += len(said) == 1
            one = said.pop() if len(said) == 1 else "unclear"
            truth.append(one)
        masks = {n: read(out, n, key) for n in names}
        # A point stands for its share of the picture, as it was when it was drawn.
        split = disputed(out, drawn["names"], key)
        inside = np.array([split[y, x] for x, y in row["points"]])
        known = np.array([t != "unclear" for t in truth])
        is_art = np.array([t == "artwork" for t in truth])
        weight = np.zeros(len(truth))
        for part, share in ((inside, split.mean()), (~inside, 1 - split.mean())):
            if (part & known).any():
                weight[part & known] = share / (part & known).sum()
        entry = dict(
            disputed_share=round(float(split.mean()), 4),
            points={k: truth.count(k) for k in KINDS},
            methods={},
        )
        for n, m in masks.items():
            if m is None:
                continue
            says = np.array([m[y, x] for x, y in row["points"]])
            hit = float(weight[says & is_art].sum())
            made, real = float(weight[says].sum()), float(weight[is_art].sum())
            entry["methods"][n] = dict(
                precision=round(hit / made, 3) if made else None,
                recall=round(hit / real, 3) if real else None,
                iou=round(hit / max(1e-9, made + real - hit), 3),
                right=round(float(weight[says == is_art].sum() / weight.sum()), 3),
                points_right=int((says == is_art)[known].sum()),
                points_known=int(known.sum()),
            )
        result["pictures"][key] = entry
    result["agreement"] = dict(points=every, same_label=same)
    # Only pictures for which every method has a result can be compared.
    common = [
        p["methods"]
        for p in result["pictures"].values()
        if len(p["methods"]) == len(names)
    ]
    result["compared_pictures"] = len(common)
    result["mean"] = {
        n: {
            k: round(float(np.mean([m[n][k] or 0.0 for m in common])), 3)
            for k in ("precision", "recall", "iou", "right")
        }
        for n in names
    }
    (out / "score.json").write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps(result["mean"], indent=1), result["agreement"])


def whole(shape):
    """Parts without holes. An opening is cut through its middle."""
    from shapely.geometry import Polygon, box

    out = []
    for part in getattr(shape, "geoms", [shape]):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        if not part.interiors:
            out.append(part)
            continue
        x = max((Polygon(r) for r in part.interiors), key=lambda g: g.area).centroid.x
        x0, y0, x1, y1 = part.bounds
        for side in (box(x0 - 1, y0 - 1, x, y1 + 1), box(x, y0 - 1, x1 + 1, y1 + 1)):
            out += whole(part.intersection(side))
    return out


def outlines(mask, least):
    """The larger parts of a mask as closed outlines with few corners, in pixels."""
    from shapely.geometry import Polygon
    from stitchai_engine import imaging

    labels, counts = imaging.components(mask, limit=400000)
    out = []
    for i in np.flatnonzero(counts[1:] >= least) + 1:
        rings = imaging.contours((labels == i).astype(np.float32), 0.5)
        rings = [Polygon(r).buffer(0) for r in rings if len(r) > 3]
        rings = sorted((g for g in rings if not g.is_empty), key=lambda g: -g.area)
        shape = rings[0]
        for hole in rings[1:]:
            if hole.area > least / 3:
                shape = shape.difference(hole)
        for part in whole(shape):
            step = 0.5
            while len(part.exterior.coords) > CORNERS:
                simple = part.simplify(step)
                part = max(getattr(simple, "geoms", [simple]), key=lambda g: g.area)
                step *= 1.5
            if part.area >= least:
                out.append(part)
    return out


def areas(manifest, out, model, name, folder):
    """Areas a person may accept or refuse, where a model contradicts the engine."""
    from stitchai_engine import imaging

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for case in cases(manifest):
        seen, ours = read(out, model, case["id"]), read(out, name, case["id"])
        if seen is None or ours is None:
            continue
        x0, y0, x1, _ = case["crop"]
        scale, mm = (x1 - x0) / seen.shape[1], 100 / seen.shape[1]
        found = []
        for kind, part in (("cloth", ~seen & ours), ("artwork", seen & ~ours)):
            part = imaging.opening(part, max(1.0, 0.4 / mm))
            for g in outlines(part, WORTH / mm**2):
                ring = [
                    [round(x0 + x * scale, 1), round(y0 + y * scale, 1)]
                    for x, y in g.exterior.coords[:-1]
                ]
                found.append((g.area, dict(kind=kind, points=ring)))
        # The largest first, so that a small one inside it lies on top.
        found = [a for _, a in sorted(found, key=lambda v: -v[0])[:AREAS]]
        with Image.open(case["file"]) as im:
            size = list(im.size)
        text = json.dumps(dict(proposed_by=model, size_px=size, areas=found))
        (folder / (case["id"] + ".json")).write_text(text, "utf-8")
        print(case["id"], len(found), "areas", flush=True)


def main(args):
    if len(args) == 4 and args[0] == "propose":
        propose(*args[1:])
    elif len(args) == 5 and args[0] == "engine":
        engine(*args[1:])
    elif len(args) >= 5 and args[0] == "points":
        points(args[1], args[2], args[3:])
    elif len(args) >= 5 and args[0] == "score" and args[-2] == "--names":
        score(args[1], args[2:-2], args[-1].split(","))
    elif len(args) == 6 and args[0] == "areas":
        areas(*args[1:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
