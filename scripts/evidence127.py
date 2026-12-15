"""Join existing independent reports without another evaluation of the held-out set."""

import hashlib
import json
from statistics import median
from evaluate121 import save
from evaluate127 import ROOT as out, cohort


def read(name):
    return json.loads((out / (name + ".json")).read_bytes())


def collect():
    pairs = read("rejection_matrix_144")
    assert len(pairs) == 144
    summary = read("benchmark_summary")
    for row in pairs:
        key = row["case"]
        before = read("baseline/" + key + "/case")
        after = read(key + "/case")
        assert before["config"] == after["config"]
        assert (
            next((out / key).glob("source.*")).read_bytes()
            == next((out / "baseline" / key).glob("source.*")).read_bytes()
        )
        if before["dst"]:
            old = (out / "baseline" / key / "design.dst").read_bytes()
            assert (
                old
                == (out / key / "design.dst").read_bytes()
                == (out.parent / "phase12.6" / key / "design.dst").read_bytes()
            )
    assert summary["preserved_bytes"] == 67
    rows = read("counter_integrity")
    audits = [x for x in rows if "checked_stitches" in x]
    assert len(audits) == sum(
        (p.parent / "design.dst").exists() for p in out.glob("*/*/case.json")
    )
    summary["all_cohorts_audit"] = dict(
        files=len(audits),
        stitches=sum(x["checked_stitches"] for x in audits),
        attached_jumps=sum(x["attached_jump_records"] for x in audits),
        void_hits=sum(x["void_hits"] for x in audits),
    )
    summary["observed_126"] = read("held_out")["summary"]
    summary["fresh_locked"] = read("fresh_locked")["summary"]
    save(out / "benchmark_summary.json", summary)
    grid = [
        x
        for x in pairs
        if any(
            str(x[k]["first"]).startswith("quantized") or x[k]["grid"] is False
            for k in ("before", "after")
        )
    ]
    save(
        out / "grid_planning_report.json",
        dict(
            scope="First compiler failure and separate bounded diagnostic for grid placement independent of trim acceptance. No global impossibility claim.",
            cases=grid,
        ),
    )
    save(out / "trim_feasibility_report.json", read("trim_feasibility_certificates"))

    def details(rows):
        return [
            {
                k: r.get(k)
                for k in (
                    "id",
                    "config",
                    "quality",
                    "machine",
                    "dst",
                    "reason",
                    "trim_commands",
                    "coverage",
                    "max_grid_error_mm",
                )
            }
            for r in rows
        ]

    manifest = cohort()
    held = read("fresh_locked")["cases"]
    assert [v["id"] for v in manifest] == [v["id"] for v in held]
    report = read("independent_evaluation")
    report.update(
        scope="Top-level cases and summary refer to previously seen DejaVu only. Held-out inputs were frozen separately.",
        observed_baseline=details(read("baseline/independent_evaluation")["cases"]),
        liberation=details(read("new_locked_evaluation")["cases"]),
        observed_126=read("held_out"),
        fresh_locked=read("fresh_locked"),
        observed_126_baseline=read("baseline/held_out"),
    )
    save(out / "independent_evaluation.json", report)
    names = {x["id"] for x in manifest if x["category"] == "lettering"}
    save(
        out / "lettering_report.json",
        dict(
            block=read("curved_lettering_report")["observed"],
            liberation_before=details(read("baseline/new_locked_evaluation")["cases"]),
            liberation_after=report["liberation"],
            open_sans_fresh=details([x for x in held if x["id"] in names]),
        ),
    )
    profiles = {}
    for stage in ("before", "after"):
        a = read(stage + "-profile")
        profiles[stage] = dict(
            cases=a,
            cumulative_stages_ms={
                s: sum(x["stages"].get(s, 0) for x in a.values())
                for s in a["single"]["stages"]
            },
            sequence_calls=sum(
                x["functions"]["sequencing.py:sequence"]["calls"] for x in a.values()
            ),
        )
    save(
        out / "pipeline_performance.json",
        dict(
            method="cProfile on ten fixed observed cases. Inclusive calls overlap. Native canonicalization appears in validating_geometry. These concurrent runs do not measure throughput.",
            **profiles,
        ),
    )

    def measurements(prefix, n):
        return [
            read("render/" + prefix + str(i + 1) + "-browser_benchmark")["results"][-1]
            for i in range(n)
        ]

    results = {}
    for kind in ("old", "new"):
        series = measurements(kind, 2)
        other = measurements("quarter-" + kind, 2)
        results[kind] = dict(
            cold_ms=median(x["full_redraw_ms"] for x in series),
            quarter_ms=median(x["back_seek_ms"] for x in other),
            half_ms=median(x["back_seek_ms"] for x in series),
            trials=series,
            quarter=other,
        )
    pixels = read("render/pixel_regression")
    assert (
        pixels["identical"]
        and sum(len(j["prefixes"]) for k in pixels["cases"] for j in k["results"])
        == 105
    )
    save(
        out / "simulator_benchmark.json",
        dict(
            method="100k, two alternating AB/BA pairs plus two quarter-seek pairs. Unchanged four checkpoints. Independent pixel comparison of 105 prefixes.",
            old="four checkpoints retained",
            new="four checkpoints retained",
            data=results,
            profile=read("render/profile-browser_benchmark"),
            pixels=pixels,
        ),
    )
    for f in (out / "sewout").rglob("checksums.json"):
        for name, digest in json.loads(f.read_bytes()).items():
            assert hashlib.sha256((f.parent / name).read_bytes()).hexdigest() == digest
    print(summary["all_cohorts_audit"])


if __name__ == "__main__":
    collect()
