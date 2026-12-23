"""Whole-design development sensitivity runs, without approvals or deliverable DSTs."""

import json
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from qualify_controllers import PROFILES, Profile, check, compile_planned, prepare
from stitchai_api.config import Design
from stitchai_api.pipeline import process
from stitchai_engine.stai import parse

from services.local.standalone import limits


def run(output, *, route_trial=False):
    rows = []
    for case in json.loads(Path("datasets/dst1321/development.json").read_bytes()):
        if case["id"] not in ("buta", "vine"):
            continue
        data = Path(case["file"]).read_bytes()
        if sha256(data).hexdigest() != case["sha256"]:
            raise ValueError("source changed")
        # The buta detail spans one of 82 source pixels. Test two even
        # grid steps per pixel (0.6 and 0.8 mm) in addition to nominal sizes.
        extra = (49.2, 65.6) if case["id"] == "buta" else ()
        for width in (case["config"]["width_mm"], 42, 56, *extra):
            cfg = Design(**(case["config"] | {"width_mm": width}))
            report, files = process(data, cfg, limits(), recovery=True, export=False)
            doc = parse(files["design.stai"])
            original = doc["validation"].get("command_counts", {}).get("TRIM")
            if route_trial and doc["status"] == "supported" and original:
                from stitchai_engine.adaptive_fill import order, rank
                from stitchai_engine.object_planner import build

                alt = build(
                    dict(
                        doc,
                        settings=dict(
                            doc["settings"], search="contour-7", trim_weight=50.0
                        ),
                    ),
                    doc["plans"],
                )
                if (
                    alt["status"] == "supported"
                    and not alt["excluded"]
                    and not alt["validation"]["errors"]
                    and order(alt) == order(doc)
                    and rank(alt) < rank(doc)
                ):
                    doc = alt
            row = {
                "id": case["id"],
                "input_sha256": case["sha256"],
                "width_mm": width,
                "quality": report["quality"],
                "settings": cfg.model_dump(),
                "regions": [
                    {
                        "region": p["region"],
                        "status": p["status"],
                        "strategy": p["strategy"],
                        "issues": p["issues"],
                    }
                    for p in doc["plans"]
                ],
            }
            if route_trial:
                row["baseline_cuts"] = original
                row["search"] = doc["settings"]["search"]
            row["diagnostics"] = {}
            row["trims"] = doc["validation"].get("command_counts", {}).get("TRIM")
            row["native_stitches"] = report["stitches"]
            if doc["status"] == "supported":
                profile = Profile(width=cfg.hoop_width, height=cfg.hoop_height)
                with TemporaryDirectory() as folder:
                    root = Path(folder)
                    (root / "vectors.json").write_bytes(files["vectors.json"])
                    for key in ("strict", *PROFILES):
                        try:
                            if key == "strict":
                                test = doc
                                stream = compile_planned(doc, profile)
                            else:
                                test, _, stream = prepare(
                                    doc, key, profile, allow_replan=True
                                )
                            row["diagnostics"][key] = check(
                                stream[0], test, stream[2], root, profile
                            )[0]
                            if key != "strict":
                                row["diagnostics"][key].update(
                                    coverage=stream[-1]["coverage"],
                                    cuts=stream[-1]["cut_starts"],
                                )
                        except ValueError as exc:
                            row["diagnostics"][key] = {"blocked": str(exc)}
            print(case["id"], width, report["quality"], row["diagnostics"], flush=True)
            rows.append(row)
    with output.open("x") as f:
        json.dump(rows, f, indent=2)


if __name__ == "__main__":
    run(Path(sys.argv[1]), route_trial="--adaptive" in sys.argv[2:])
