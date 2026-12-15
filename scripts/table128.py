import csv, json
from pathlib import Path

o = Path("outputs/phase12.8")
r = json.loads((o / "rejection_matrix_144.json").read_text())
with (o / "fixed_144.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    columns = [
        "quality",
        "verified_native",
        "eligible",
        "first",
        "cuts",
        "grid",
        "hoop",
        "region_count",
        "threads",
        "stitches",
        "ms",
    ]
    w.writerow(
        ["Case", "Outcome", "Source SHA256", "Source colors", "Settings"]
        + [phase + " " + k for phase in ["Before", "After"] for k in columns]
        + ["Other recorded blockers", "Suggested review", "After DST SHA256"]
    )
    for item in r:
        b, a = item["before"], item["after"]
        status = (
            "Preserved"
            if b["eligible"]
            else "New export"
            if a["eligible"]
            else "Blocked"
        )
        w.writerow(
            [
                item["case"],
                status,
                item["source"]["sha256"],
                item["source"]["visible_source_colors"],
                json.dumps(a["settings"], ensure_ascii=False),
            ]
            + [s.get(k) for s in [b, a] for k in columns]
            + [
                " | ".join(str(k) for k in a["blockers"] if k != a["first"]),
                " ".join(a["remedies"]),
                a.get("dst_sha256"),
            ]
        )
with (o / "fixed_144.csv").open(encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
    assert len(rows) == 144 and sum(x["Outcome"] == "Preserved" for x in rows) == 77
    assert not any(v[:1] in ("=", "+", "-", "@") for x in rows for v in x.values() if v)
