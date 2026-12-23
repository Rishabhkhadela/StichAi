"""Print-ready operator records derived from independently checked DST bytes."""

import csv
import json
import sys
from collections import Counter
from hashlib import sha256
from html import escape
from itertools import pairwise
from pathlib import Path

from stitchai_engine.controller import PROFILES, interpret
from stitchai_engine.dst_reader import decode

HEAD = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>StitchAI | Operator record</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:980px;background:#eef2f4;font:15px/1.4 Arial;color:#16334a}
section{page-break-before:always;background:white;margin:25px auto;padding:32px}
section:first-of-type{page-break-before:auto}h1{font-size:24px;margin:5px 0}p{margin:6px 0}h2{color:#116456;font-size:16px}
svg{width:24%;height:125px;float:right;border:1px solid #adbbbb;margin-left:10px}
table{clear:both;width:100%;border-collapse:collapse;margin:8px 0}td,th{border:1px solid #b8c7d0;padding:4px;text-align:left}
th{background:#eaf3f5}nav{position:sticky;top:0;background:#15334b;padding:12px;color:white;z-index:2}
button{padding:8px 14px;margin-right:9px;border:0;background:white;color:#14385a;cursor:pointer}
strong{color:#983d22}code{font-size:11px;overflow-wrap:anywhere}td[contenteditable]{min-width:110px;background:#fffbec}
td[contenteditable]:focus{outline:2px solid teal}tr{break-inside:avoid}
@page{size:A4;margin:12mm}@media print{nav{display:none}body{background:white;font-size:9pt}section{margin:0;padding:0}
td,th{padding:2px}h1{font-size:14pt}h2{margin:7px 0;font-size:11pt}svg{height:90px}code{font-size:8pt}}
</style><body><nav><button onclick="print()">Print / PDF</button><button onclick="save()">Save filled HTML</button>
Type in tinted cells. Save locally before closing. No automatic submission.</nav>
<script>function save(){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['<!doctype html>'+document.documentElement.outerHTML],{type:'text/html'}));a.download='operator-record.html';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)}</script>"""
TAIL = """<script>document.querySelectorAll('td[contenteditable]').forEach(t=>t.setAttribute('contenteditable','plaintext-only'))</script></body></html>"""


def table(head, rows):
    s = "<table><tr>" + "".join("<th>" + escape(h) + "</th>" for h in head) + "</tr>"
    for row in rows:
        s += (
            "<tr>"
            + "".join(
                '<td contenteditable="plaintext-only"></td>'
                if v is None
                else "<td>" + escape(str(v)) + "</td>"
                for v in row
            )
            + "</tr>"
        )
    return s + "</table>"


def mm(pt):
    return ", ".join(f"{x / 10:.1f}" for x in pt)


def preview(rows, pts, chart):
    x, y = zip(*pts)
    svg = f'<svg viewBox="{min(x) - 8} {-max(y) - 8} {max(x) - min(x) + 16} {max(y) - min(y) + 16}" aria-label="Decoded stitches only">'
    idx = 0
    for (op, _, _), ((a, b), (c, d)) in zip(rows, pairwise(pts), strict=True):
        if op == "COLOR_CHANGE":
            idx += 1
        elif op == "STITCH":
            svg += f'<path d="M{a} {-b}L{c} {-d}" stroke="{escape(chart[idx]["hex"])}" stroke-width="1.45"/>'
    return svg + "</svg>"


def sheet(root, key, case, report):
    name = case["id"]
    if key == "strict":
        folder = root / "current" / name
        with (folder / "thread_chart.csv").open() as f:
            chart = list(csv.DictReader(f))
        count = None
        settings = "No logical trims. Disable automatic jump cuts for this comparison. Stop if the import adds any cut."
        title = "Strict default · supervised trial"
    else:
        folder = root / "qualified" / key / name
        chart = json.loads((folder / "thread_chart.json").read_bytes())
        count, settings = PROFILES[key]
        title = "EXPERIMENTAL · " + key
    (path,) = folder.glob("*.dst")
    data = path.read_bytes()
    digest = sha256(data).hexdigest()
    if (
        digest != report["sha256"]
        or report["interop"] != "matched"
        or any(report[k] for k in ("invalid", "hoop", "holes", "outside"))
    ):
        raise ValueError("unqualified stream")
    actual = decode(data)
    rows, pts = actual["rows"], actual["points"]
    ops = Counter(r[0] for r in rows)
    if ops != report["ops"] or len(chart) != ops["COLOR_CHANGE"] + 1:
        raise ValueError("record or thread mismatch")
    if count:
        cuts, changes, _ = interpret(rows, count)
        plan = json.loads((folder / "experimental.json").read_bytes())
        if (
            cuts != plan["cut_starts"]
            or changes != plan["color_records"]
            or len(cuts) != report["cut_count"]
        ):
            raise ValueError("cut interpretation mismatch")
    else:
        cuts = []
        changes = [i for i, r in enumerate(rows) if r[0] == "COLOR_CHANGE"]
    html = f"""<section>{preview(rows, pts, chart)}<strong>{escape(title)} · UNVERIFIED</strong>
<h1>{escape(name.title())} · {ops["STITCH"]} stitches / {ops["JUMP"]} jumps</h1>
<code>{digest}</code><p>Qualified operator only. Use scrap. Confirm exact file hash, trace hoop clearance and check all import events before sewing. Stop for any discrepancy.</p>
<p>{escape(settings)} Digital field 100 × 100 mm centered. No resizing, foundation or compensation. Check actual tie policy.</p>"""
    html += table(
        ["Setup", "Observed", "Setup", "Observed"],
        [
            (a, None, b, None)
            for a, b in [
                ("Operator / date", "Run ID"),
                ("Machine / controller", "Firmware / importer"),
                ("Actual trim settings", "Tie / optimization settings"),
                ("Hoop / usable mm", "Needle / speed"),
                ("Fabric / grain", "Stabilizer / backing"),
            ]
        ],
    )
    html += table(
        ["Sequence", "Intended", "Stitches", "Actual needle / spool / lot"],
        [(i + 1, c["hex"], c["stitches"], None) for i, c in enumerate(chart)],
    )
    html += "<h2>Event check · zero-based DST records · X, Y in mm, Y up</h2><p>Cut coordinates are the intended start of the jump run. Check the thread is cut there and verify the next entry. Log any extra events below.</p>"
    events = []
    for i in sorted(cuts + changes):
        if i in cuts:
            events.append(
                (f"Cut {i}–{i + count - 1}", mm(pts[i]), mm(pts[i + count]), None, None)
            )
        else:
            j = changes.index(i)
            events.append(
                (
                    f"Color {j + 1} → {j + 2} at {i}",
                    mm(pts[i]),
                    chart[j + 1]["hex"],
                    None,
                    None,
                )
            )
    html += table(
        ["Expected", "X, Y", "Run end / color", "Actual event / X, Y", "Match / notes"],
        events or [("No cuts or changes", "—", "—", None, None)],
    )
    html += table(
        ["Physical inspection", "Evidence / result"],
        [
            (s, None)
            for s in [
                "Unexpected cuts, jumps, stops or motion (record, position)",
                "Registration error mm, holes, gaps and overlap",
                "Front / back, ties, floats, breaks, density and puckering",
                "Photo IDs, disposition, operator signature and reviewer",
            ]
        ],
    )
    return (
        html
        + "<p>Record a failure for any unexplained cut, missed tie or unsafe move. A completed form grants no automatic profile promotion.</p></section>"
    )


def run(root, out):
    cases = json.loads((root / "qualified/qualification.json").read_bytes())["cases"]
    out.mkdir(parents=True, exist_ok=False)
    for key in ("strict", *PROFILES):
        pages = []
        for case in cases:
            if key == "strict" and "default" in case:
                pages.append(sheet(root, key, case, case["default"]))
            if (
                key != "strict"
                and "default" not in case
                and "sha256" in case["profiles"][key]
            ):
                pages.append(sheet(root, key, case, case["profiles"][key]))
        (out / (key + ".html")).write_text(
            HEAD + "".join(pages) + TAIL, encoding="utf8"
        )
        print(key, len(pages))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
