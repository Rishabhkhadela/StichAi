"""Separate immutable diagnostic hypotheses. Measure against the unfiltered original."""

import hashlib, time, psutil
import json

import numpy as np
from evaluate121 import save
from evaluate127 import ROOT
from stitchai_engine.image import load_image
from stitchai_engine.palette_review import analyze, edge_proposal, consensus_proposal
from stitchai_engine.segmentation import rgb_to_lab


def measure(im):
    source = np.asarray(im.convert("RGBA"))
    active = source[:, :, 3] > 0
    out = []
    for name, fn in [
        ("original", lambda x: x),
        ("consensus-6", edge_proposal),
        ("median-neighbor", consensus_proposal),
    ]:
        start = time.perf_counter()
        image = fn(im)
        proposal_ms = (time.perf_counter() - start) * 1000
        start_row = len(out)
        for row in analyze(image, 8):
            preview = np.asarray(row.pop("preview"))
            assert np.array_equal(source[:, :, 3], preview[:, :, 3])
            delta = np.linalg.norm(
                rgb_to_lab(source[:, :, :3][active])
                - rgb_to_lab(preview[:, :, :3][active]),
                axis=1,
            )
            shared = 0
            for i in (0, 1):
                shared += int(
                    np.any(np.diff(preview[:, :, :3].astype(int), axis=i), axis=2).sum()
                )
            row.update(
                configuration=name,
                adjacent_color_changes_px=shared,
                source_mean=float(delta.mean()),
                source_p95=float(np.percentile(delta, 95)),
                source_max=float(delta.max()),
                override_applied=False,
                preview_sha256=hashlib.sha256(preview.tobytes()).hexdigest(),
            )
            row["input_relative_gate"] = row.pop("fidelity_gate")
            out.append(row)
        for item in out[start_row:]:
            item.update(
                proposal_ms=proposal_ms,
                study_ms=(time.perf_counter() - start) * 1000,
                rss_after_bytes=psutil.Process().memory_info().rss,
            )
    return out


if __name__ == "__main__":
    rows = []
    for case in json.loads((ROOT / "matrix.json").read_bytes()):
        if case["resource"] or case["case"] == "regression/jpeg":
            raw = next((ROOT / case["case"]).glob("source.*")).read_bytes()
            rows.append(
                dict(
                    case=case["case"],
                    source_sha256=hashlib.sha256(raw).hexdigest(),
                    alternatives=measure(load_image(raw).image),
                )
            )
    save(ROOT / "segmentation_report.json", rows)
