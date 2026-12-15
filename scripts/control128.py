"""Run with python scripts/control128.py <clean 7b34b67 tree> <evidence dir containing before>."""

import os, sys, json, platform, subprocess, hashlib, statistics, time, threading, cProfile, pstats
from pathlib import Path

CASES = [
    "regression/single",
    "new_development/glyph-H",
    "independent/Leaf",
    "regression/Mountain",
]


def run(case, directory, trace):
    import psutil
    from stitchai_api.config import Settings, Design
    from stitchai_api.pipeline import process

    p = directory / "before" / case
    art = next(p.glob("source.*")).read_bytes()
    config = json.loads((p / "case.json").read_bytes())["config"]
    s = Settings(env="test", provider="local")
    proc = psutil.Process()
    rows = []
    for state in ["profile"] if trace else ["cold", "warm"]:
        done = threading.Event()
        samples = [proc.memory_info().rss]

        def probe():
            while not done.wait(0.01):
                samples.append(proc.memory_info().rss)

        thread = threading.Thread(target=probe, daemon=True)
        thread.start()
        pr = cProfile.Profile()
        try:
            if trace:
                pr.enable()
            a = time.perf_counter()
            cpu = time.process_time()
            report, files = process(art, Design(**config), s, lambda stage: None)
            elapsed = (time.perf_counter() - a) * 1000
            cpu = (time.process_time() - cpu) * 1000
            if trace:
                pr.disable()
        finally:
            done.set()
            thread.join()
        timing = report["stage_ms"]
        digest = lambda b: hashlib.sha256(b).hexdigest()
        row = dict(
            case=case,
            state=state,
            config=config,
            sha256=digest(art),
            machine=report["machine"],
            dst=digest(files["design.dst"]) if "design.dst" in files else None,
            stages_ms=timing,
            wall_ms=elapsed,
            cpu_ms=cpu,
            peak_rss_mb=max(samples) / 1e6,
            sequencing_ms=timing["sequencing"],
            conversion_ms=sum(
                timing[x]
                for x in [
                    "segmenting",
                    "vectorizing",
                    "selecting_strategies",
                    "generating_stitches_underlay_compensation",
                    "sequencing",
                ]
            ),
            validation_ms=timing["validating_geometry"] + timing["validating_export"],
            render_ms=timing["rendering"],
        )
        if trace:
            stats = pstats.Stats(pr).stats
            row["counts"] = {}
            for (path, lineno, name), (_, calls, selft, total, _) in stats.items():
                mod = Path(path).name
                if (
                    (
                        mod
                        in (
                            "sequencing.py",
                            "sequencing_validation.py",
                            "row_planning.py",
                            "bridges.py",
                            "chain_search.py",
                            "grid_planning.py",
                        )
                        and not name.startswith("<")
                    )
                    or (
                        mod in ("dst_reader.py", "stai.py")
                        and name in ("verify", "decode", "make_document")
                    )
                    or mod == "predicates.py"
                ):
                    row["counts"][mod + ":" + name] = dict(
                        calls=calls, ms_inclusive=total * 1000, ms_self=selft * 1000
                    )
        rows.append(row)
        del files
    print(json.dumps(rows))


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        run(sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]))
    else:
        before, out = map(lambda p: Path(p).resolve(), sys.argv[1:])
        rows = []
        traces = []
        for i in range(4):
            for case in CASES:
                for version in (
                    ["baseline", "candidate"]
                    if i % 2 == 0
                    else ["candidate", "baseline"]
                ):
                    root = before if version == "baseline" else Path.cwd()
                    env = dict(
                        os.environ,
                        OPENBLAS_NUM_THREADS="1",
                        PYTHONHASHSEED="0",
                        PYTHONPATH=os.pathsep.join(
                            str(root / x)
                            for x in (
                                "packages/embroidery-engine/src",
                                "packages/shared-schemas/src",
                                "services/api",
                            )
                        ),
                    )
                    result = json.loads(
                        subprocess.check_output(
                            [
                                sys.executable,
                                str(Path(__file__).resolve()),
                                "worker",
                                case,
                                str(out),
                                str(int(i == 3)),
                            ],
                            cwd=root,
                            env=env,
                        )
                    )
                    for row in result:
                        row.update(pair=i + 1, version=version)
                        (traces if i == 3 else rows).append(row)
                    print(
                        i, version, case, round(result[0]["sequencing_ms"]), flush=True
                    )
        keys = [
            "wall_ms",
            "cpu_ms",
            "peak_rss_mb",
            "sequencing_ms",
            "validation_ms",
            "conversion_ms",
            "render_ms",
        ]
        median = lambda seq: {
            key: statistics.median(r[key] for r in seq) for key in keys
        }
        summary = {}
        for state in ("cold", "warm", "all"):
            group = [r for r in rows if state == "all" or r["state"] == state]
            summary[state] = {
                v: median([r for r in group if r["version"] == v])
                for v in ["baseline", "candidate"]
            }
            summary[state]["p95_wall_ms"] = (
                {
                    v: statistics.quantiles(
                        [r["wall_ms"] for r in group if r["version"] == v],
                        n=100,
                        method="inclusive",
                    )[94]
                    for v in ["baseline", "candidate"]
                }
                if state == "all"
                else None
            )
        for a, b in zip(rows[::4], rows[2::4], strict=True):
            assert a["config"] == b["config"] and a["sha256"] == b["sha256"]
        (out / "controlled_performance_report.json").write_text(
            json.dumps(
                dict(
                    runtime=sys.version,
                    platform=platform.platform(),
                    summary=summary,
                    rows=rows,
                    method="One process per artwork and arm, cold after imports then warm in same process. AB BA AB. Separate profiling pass. RSS sampled 10ms. Mixed cases, p95 only for pooled 24 observations per arm.",
                ),
                indent=2,
            )
        )
        (out / "sequencing_profile.json").write_text(json.dumps(traces, indent=2))
