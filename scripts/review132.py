"""Owner-run botanical review through an already running local Studio. No approvals."""

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local
import preliminary

# A hand-selected boundary around this specific bloom, in original image pixels.
BLOOM = [
    [185, 388],
    [193, 372],
    [212, 366],
    [235, 373],
    [213, 346],
    [230, 314],
    [261, 285],
    [276, 296],
    [281, 222],
    [306, 216],
    [340, 242],
    [329, 191],
    [349, 175],
    [374, 198],
    [408, 173],
    [444, 186],
    [461, 214],
    [465, 179],
    [514, 159],
    [539, 209],
    [544, 258],
    [568, 188],
    [590, 179],
    [614, 232],
    [609, 304],
    [644, 265],
    [669, 297],
    [646, 361],
    [581, 397],
    [558, 411],
    [621, 401],
    [672, 427],
    [666, 463],
    [634, 479],
    [566, 466],
    [591, 518],
    [559, 546],
    [538, 536],
    [488, 486],
    [512, 554],
    [475, 530],
    [455, 495],
    [407, 549],
    [383, 567],
    [362, 558],
    [389, 490],
    [295, 522],
    [258, 520],
    [258, 491],
    [301, 481],
    [258, 463],
    [222, 419],
    [194, 408],
]
SWATCHES = [
    [249, 249, 248],
    [46, 38, 39],
    [242, 155, 135],
    [247, 211, 136],
    [57, 135, 123],
    [131, 155, 70],
]
FINAL_SWATCHES = [
    [249, 249, 248],
    [53, 42, 42],
    [246, 174, 150],
    [248, 219, 158],
    [55, 133, 120],
    [143, 160, 76],
]
EDITS = [
    ("isolated", dict(operation="clean")),
    ("flat", dict(operation="separate", value=1, swatches=SWATCHES)),
    ("bloom", dict(operation="separate", value=2, swatches=SWATCHES, selection=BLOOM)),
    (
        "simplified",
        dict(operation="separate", value=3, swatches=SWATCHES, selection=BLOOM),
    ),
    (
        "candidate",
        dict(
            operation="separate",
            value=2,
            swatches=FINAL_SWATCHES,
            selection=BLOOM,
            minimum_patch=110,
        ),
    ),
]


FOUR_COLOR = dict(
    operation="separate",
    value=3,
    swatches=FINAL_SWATCHES[:4] + FINAL_SWATCHES[5:],
    selection=[[278, 505] if xy == [258, 520] else xy for xy in BLOOM],
    minimum_patch=220,
)


def review(archive, request, out, four_color=False):
    if archive.stat().st_size != 1118768:
        raise ValueError("Unexpected preliminary ZIP")
    raw = archive.read_bytes()
    original, meta = preliminary.unpack(raw)
    out.mkdir(parents=True, exist_ok=False)
    project = (
        "creative/"
        + request(
            "creative",
            dict(
                name="Wildflower four-color study"
                if four_color
                else "Wildflower review",
                description=meta["prompt"],
                preset="Floral design",
                width_mm=90,
            ),
        )["id"]
    )
    first = request(project + "/notebook", raw)["ids"][0]
    result = dict(project=project, width_mm=90, versions=[])
    edits = [("four-color", FOUR_COLOR)] if four_color else EDITS
    for label, edit in [("original", None), *edits]:
        key = (
            first
            if not edit
            else request(project + "/art/" + first + "/revise", edit)["id"]
        )
        route = project + "/art/" + key
        image = request(route, binary=True)
        row = request(project)["concepts"][0]
        sha = hashlib.sha256(image).hexdigest()
        if (
            row["id"] != key
            or sha != row["hash"]
            or (not edit and image != original)
            or (edit and row["parent"] != first)
        ):
            raise RuntimeError("Version mismatch")
        (out / (label + ".png")).write_bytes(image)
        result["versions"].append(
            dict(
                name=label,
                id=key,
                sha256=sha,
                edit=edit,
                assessment=request(route + "/assessment"),
            )
        )
        print(label, key, sha, flush=True)
    if (
        request(project + "/art/" + first, binary=True) != original
        or request(project)["decisions"][0]["action"] != "review"
    ):
        raise RuntimeError("Review integrity failure")
    (out / "review.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def connect(root):
    local.require_owner(root)
    port, token = local.session_state(root)
    client = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), local.LocalOnly()
    )

    def request(path, data=None, binary=False):
        is_zip = isinstance(data, bytes)
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/" + path,
            data if data is None or is_zip else json.dumps(data).encode(),
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/zip" if is_zip else "application/json",
            },
        )
        with client.open(req, timeout=120) as res:
            raw = res.read()
        return raw if binary else json.loads(raw)

    return request


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--four-color",
        action="store_true",
        help="Prepare the separate four-color study without approval.",
    )
    for arg in ("root", "archive", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    review(args.archive, connect(args.root.resolve()), args.out, args.four_color)
