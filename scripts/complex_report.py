"""Interactive visual comparison of a complex artwork run, as one local web page.

    complex_report.py RUN_FOLDER [--before SUMMARY.json] [--cloth] [--maps]

The page needs no server and loads nothing from the network. Pictures stay in the run
folder. Everything it shows is a simulation, not a photograph of embroidery.

The background of a picture is read as cloth and gets no thread. ``--cloth`` draws every
machine file once more on cloth of that color, because the design is only right on it.
``--maps`` adds what was read as artwork, and the directions of picture and thread.
"""

import argparse
import html
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from complex_challenge import LIMIT_S, NAMED, PALE, Frame, save, sewn_from_file
from PIL import Image
from stitchai_engine import source_audit, source_direction, stai
from stitchai_engine.object_graph import ObjectGraph
from stitchai_engine.source_audit import _tone

VIEWS = (
    ("original", "Original picture"),
    ("prepared", "Prepared artwork"),
    ("objects", "Detected objects"),
    ("families", "Stitch families"),
    ("stitches", "Stitch plan"),
    ("decoded", "Decoded DST"),
    ("decoded_cloth", "Decoded DST on the cloth color"),
    ("foreground", "Read as artwork. Pink: pale parts, white: cloth, dark: outside"),
    ("direction_picture", "Direction seen in the picture. Gray: none"),
    ("direction_thread", "Direction of the thread"),
)
OVERLAYS = (
    ("missing", "Missing thread", "#e0008c"),
    ("wrong", "Wrong color", "#ff7a00"),
    ("extra", "Thread on bare ground", "#1c5fd1"),
    ("unsupported", "Unsupported details", "#8a2be2"),
)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Complex artwork: visual comparison</title>
<style>
:root{--bg:#f7f5f0;--card:#fff;--ink:#23211c;--soft:#6b665b;--line:#ddd7ca;--on:#1f5f4a;
--good:#1f7a4d;--part:#a86400;--bad:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#1b1a17;--card:#262420;--ink:#f0ece2;
--soft:#aaa394;--line:#3d3a33;--on:#7fd1b2;--good:#7ed3a3;--part:#f0b35c;--bad:#ff8f86}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.45 system-ui,"Segoe UI",sans-serif}
header{padding:18px 22px 10px}h1{font-size:21px;margin:0 0 4px}p{margin:4px 0;color:var(--soft)}
main{display:grid;grid-template-columns:270px minmax(0,1fr);gap:16px;padding:0 22px 30px}
nav{max-height:86vh;overflow:auto;border:1px solid var(--line);border-radius:8px;
background:var(--card);position:sticky;top:10px}
nav button{display:grid;grid-template-columns:10px 1fr;gap:2px 9px;width:100%;border:0;
border-bottom:1px solid var(--line);background:none;color:inherit;text-align:left;
padding:8px 11px;font:inherit;cursor:pointer}
nav button[aria-current=true]{background:color-mix(in srgb,var(--on) 15%,transparent)}
nav i{width:10px;height:10px;border-radius:50%;margin-top:6px}
nav small{grid-column:2;color:var(--soft)}
.good{background:var(--good)}.part{background:var(--part)}.bad{background:var(--bad)}
.bar{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 9px}
.bar label{display:inline-flex;gap:5px;align-items:center}
.bar button,select{font:inherit;padding:4px 10px;border:1px solid var(--line);
border-radius:6px;background:var(--card);color:inherit;cursor:pointer}
.bar button[aria-pressed=true]{border-color:var(--on);outline:1px solid var(--on)}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.pane{position:relative;height:62vh;overflow:hidden;border:1px solid var(--line);
border-radius:8px;background:#e9e5da;cursor:grab;touch-action:none}
.pane img{position:absolute;left:0;top:0;transform-origin:0 0;max-width:none}
.pane b{position:absolute;left:8px;top:8px;background:#000a;color:#fff;font-weight:500;
padding:2px 8px;border-radius:5px;font-size:13px}
.key{width:12px;height:12px;border-radius:3px;display:inline-block}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;
padding:12px 16px;margin-top:14px;overflow-x:auto}h2{font-size:16px;margin:0 0 6px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:4px 14px 4px 0;
border-bottom:1px solid var(--line);vertical-align:top;font-weight:400}
th{color:var(--soft)}td{font-variant-numeric:tabular-nums}
@media (max-width:900px){main{grid-template-columns:1fr}nav{position:static;max-height:230px}
.pair{grid-template-columns:1fr}.pane{height:52vh}}
</style></head><body>
<header><h1>Complex artwork: visual comparison</h1>
<p>Simulated stitches, compared with the original pictures. No design was sewn on a machine.
Scroll to zoom and drag to move. Both views move together.</p></header>
<main><nav id="list" aria-label="Designs"></nav><div>
<div class="bar" id="sizes" role="group" aria-label="Size"></div>
<div class="bar"><label>Left <select id="a"></select></label>
<label>Right <select id="b"></select></label><span id="marks"></span>
<button id="fit" type="button">Fit</button></div>
<div class="pair"><div class="pane" id="pa"></div><div class="pane" id="pb"></div></div>
<div id="facts"></div></div></main>
<script>
const ROWS=__ROWS__,VIEWS=__VIEWS__,OVER=__OVER__;
const $=id=>document.getElementById(id),pct=v=>v==null?"–":(100*v).toFixed(1)+" %";
const ids=[...new Set(ROWS.map(r=>r.id))];let id=ids[0],run=null,drawn=null,z=1,x=0,y=0;
const esc=t=>String(t??"–").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const rank=r=>r.technical=="failed"?"bad":r.clean?"good":"part";
function list(){$("list").innerHTML="";for(const k of ids){const rs=ROWS.filter(r=>r.id==k);
const m=rs.find(r=>r.width_mm==100&&r.mode=="fidelity")||rs[0],b=document.createElement("button");
b.type="button";b.setAttribute("aria-current",k==id);
b.innerHTML=`<i class="${rank(m)}"></i><span>${esc(m.title)}</span><small>${esc(m.category)} · ${m.width_mm} mm: ${esc(m.state)}</small>`;
b.onclick=()=>{id=k;pick(null)};$("list").append(b)}}
function pick(r){const rs=ROWS.filter(r=>r.id==id);run=r||rs.find(r=>r.width_mm==100&&r.mode=="fidelity")||rs[0];
$("sizes").innerHTML="";for(const q of rs){const b=document.createElement("button");b.type="button";
b.textContent=q.width_mm+" mm"+(q.mode=="fidelity"?"":" "+q.mode);b.setAttribute("aria-pressed",q==run);
b.onclick=()=>pick(q);$("sizes").append(b)}list();panes();facts()}
function panes(){const keep=drawn==run;drawn=run;for(const [s,p] of [["a","pa"],["b","pb"]]){const v=$(s).value,has=run.views.includes(v);
$(p).innerHTML=`<b>${esc(VIEWS.find(w=>w[0]==v)[1])}${has?"":": not available"}</b>`;
if(has)add(p,v,keep);if(s=="b")for(const o of OVER)if($("o_"+o[0]).checked&&run.views.includes("overlay_"+o[0]))add(p,"overlay_"+o[0],keep)}keep?move():fit()}
function add(p,v,keep){const i=new Image();i.alt="";i.draggable=false;i.src=run.folder+"/"+run.files_of[v];i.onload=keep?move:fit;$(p).prepend(i);
if(v.startsWith("overlay"))$(p).querySelector("b").before(i)}
function fit(){const i=$("pa").querySelector("img")||$("pb").querySelector("img");if(!i||!i.naturalWidth)return;
const p=$("pa").getBoundingClientRect();z=Math.min(p.width/i.naturalWidth,p.height/i.naturalHeight);
x=(p.width-z*i.naturalWidth)/2;y=(p.height-z*i.naturalHeight)/2;move()}
function move(){for(const i of document.querySelectorAll(".pane img"))i.style.transform=`translate(${x}px,${y}px) scale(${z})`}
for(const k of ["pa","pb"]){const p=$(k);let last=null;
p.addEventListener("wheel",e=>{e.preventDefault();const r=p.getBoundingClientRect(),u=e.clientX-r.left,v=e.clientY-r.top,
f=Math.exp(-e.deltaY*0.0015),n=Math.min(24,Math.max(0.05,z*f));x=u-(u-x)*n/z;y=v-(v-y)*n/z;z=n;move()},{passive:false});
p.addEventListener("pointerdown",e=>{last=[e.clientX,e.clientY];p.setPointerCapture(e.pointerId)});
p.addEventListener("pointermove",e=>{if(!last)return;x+=e.clientX-last[0];y+=e.clientY-last[1];last=[e.clientX,e.clientY];move()});
p.addEventListener("pointerup",()=>last=null)}
function table(rows){return "<table>"+rows.map(r=>`<tr>${r.map((c,i)=>`<${i?"td":"th"}>${esc(c)}</${i?"td":"th"}>`).join("")}</tr>`).join("")+"</table>"}
function facts(){$("facts").innerHTML=run.facts.map(f=>`<section><h2>${esc(f[0])}</h2>${table(f[1])}</section>`).join("")}
for(const s of ["a","b"]){for(const v of VIEWS)$(s).add(new Option(v[1],v[0]));$(s).onchange=panes}
$("b").value="decoded";$("marks").innerHTML=OVER.map(o=>`<label><input type="checkbox" id="o_${o[0]}"><span class="key" style="background:${o[2]}"></span>${o[1]}</label>`).join(" ");
for(const o of OVER)$("o_"+o[0]).onchange=panes;$("fit").onclick=fit;addEventListener("resize",fit);
pick(null);if(!run.views.includes("decoded")){$("b").value="stitches";panes()}
</script></body></html>
"""


def share(v):
    return "not measured" if v is None else f"{v:.1%}"


def cloth_color(case, graph):
    """The background tone of the picture, which the design leaves open."""
    with Image.open(case["file"]) as im:
        x0, y0, x1, y1 = graph.source["crop_px"]
        # Like the engine: an open background is read as white.
        full = im.convert("RGBA")
        white = Image.new("RGBA", full.size, "white")
        full = Image.alpha_composite(white, full).convert("RGB")
    part = full.crop((int(x0), int(y0), int(x1), int(y1)))
    part.thumbnail((700, 700))
    named = graph.source.get("settings", {}).get("ground")
    tone = _tone(np.asarray(part, dtype=np.float32), named)
    return "#" + "".join(f"{round(float(c)):02x}" for c in tone)


def own_document(path, top):
    """The native design that a machine file was made from.

    A version without the tiny marks can have another thread order than the first one.
    """
    home = path.parent
    while home != top and not (home / "design.stai").is_file():
        home = home.parent
    return home / "design.stai"


def on_cloth(case, folder):
    """Draw the machine file of one run on cloth of the color that it needs."""
    source = folder / "object_graph.json"
    if not source.is_file():
        return
    graph = ObjectGraph.from_dict(json.loads(source.read_text(encoding="utf-8")))
    color = cloth_color(case, graph)
    (folder / "cloth.json").write_text(json.dumps(dict(color=color)), encoding="utf-8")
    for home in (folder, folder / "marks_left_out"):
        for path in sorted(home.glob("**/*.dst")):
            doc = stai.parse(own_document(path, folder).read_bytes())
            frame = Frame(graph, None)
            sheet, pen = frame.sheet(color)
            frame.legs(pen, sewn_from_file(path.read_bytes(), doc))
            return save(sheet, folder / "decoded_cloth")


def draw_maps(case, folder):
    """What was read as artwork, and the directions of picture and thread."""
    source = folder / "object_graph.json"
    if not source.is_file():
        return
    graph = ObjectGraph.from_dict(json.loads(source.read_text(encoding="utf-8")))
    document = stai.parse((folder / "design.stai").read_bytes())
    v = source_audit.scene(Path(case["file"]).read_bytes(), graph, document)
    size, m, k = Frame(graph, None).size, v.k // 2, v.k
    ink, outside = v.ink[m::k, m::k], v.outside[m::k, m::k]
    drawn = ink if v.drawn is None else v.drawn[m::k, m::k]
    sheet = 0.25 * v.rgb + 0.75 * 255
    sheet[ink | drawn] = v.rgb[ink | drawn]
    pale = drawn & ~ink
    sheet[pale] = 0.35 * v.rgb[pale] + 0.65 * np.array([224, 0, 140])
    sheet[outside] = 0.3 * v.rgb[outside]
    seen = source_direction.look(document, v)
    left, right, _ = source_direction.maps(seen)
    for name, a in (
        ("foreground", sheet),
        ("direction_picture", 255 * left),
        ("direction_thread", 255 * right),
    ):
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        save(im.resize(size, Image.Resampling.BOX), folder / name)


def waiting(row):
    """Files that exist only if a person confirms that the pale parts are artwork."""
    names = (row.get("if_confirmed") or {}).get("eligible")
    if not names:
        return []
    seen = row.get("semantic") or {}
    return [
        ["Files after a confirmation", ", ".join(names)],
        ["Pale parts to confirm", f"{seen.get('faint_mm2', 0)} mm²"],
        ["Without thread, pale parts included", share(seen.get("missing_share"))],
    ]


def facts(row, before, cloth=None):
    """Every measurement of one run as titled tables."""
    if row["technical"] == "failed":
        out = [
            (
                "Result",
                [
                    ["Conversion", "not completed"],
                    ["Stage", row.get("stage")],
                    ["Reason", row["causes"][0][1]],
                    ["Time", f"{row['seconds']} s"],
                ],
            )
        ]
    else:
        f, t, o = row["fidelity"], row["travel"], row["objects"]
        wide = row["decorative_openings"]
        out = [
            (
                "Result",
                [
                    ["Conversion", row["technical"]],
                    [
                        "Native design",
                        f"{row['native']}, {o['complete']} of {o['sewable']} objects",
                    ],
                    ["Strict DST", row["strict_dst"]],
                    ["Basis of the files", row.get("basis", "no file was made")],
                    *waiting(row),
                    ["Physical test", "none"],
                ],
            ),
            (
                "Open causes, the largest first",
                [[k, v] for k, v in row["causes"]] or [["none", ""]],
            ),
            (
                "Accuracy against the picture",
                [
                    ["Area without thread", share(f["missing_share"])],
                    ["Thread on bare ground", share(f["extra_share"])],
                    ["Wrong color, adjusted", share(f["wrong_color_share"])],
                    [
                        "Wrong color, unadjusted",
                        share(f["wrong_color_share_with_edges"]),
                    ],
                    [
                        "Other color in even areas, stricter look without a limit",
                        share(row.get("color_shift", {}).get("share")),
                    ],
                    [
                        "Parts too close to the ground color, share of the picture",
                        share(row.get("pale_parts_share")),
                    ],
                    [
                        "Openings kept, fixed measure",
                        f"{f['openings']['kept']} of {f['openings']['found']}",
                    ],
                    ["Decorative openings kept", f"{wide['kept']} of {wide['found']}"],
                    ["Marks not recognized", f["lost_marks"]],
                    ["Marks too small to sew", o["too_small"]],
                    ["Boundary deviation", f["boundary"]],
                    ["Centerline deviation", f["centerline"]],
                    ["Stitch direction", f["direction"]],
                ],
            ),
            (
                "Machine plan",
                [
                    ["Size and hoop", f"{row['size_mm']} mm in {row['hoop_mm']} mm"],
                    ["Threads", row["threads"]],
                    ["Cloth color this design needs", cloth or "not measured"],
                    ["Stitches", t["stitches"]],
                    ["Jumps", t["jumps"]],
                    ["Cuts", t["cuts"]],
                    ["Travel with the needle up", f"{t['jump_travel_mm']} mm"],
                    ["Longest move", f"{t['longest_move_mm']} mm"],
                    ["Color changes", t["color_changes"]],
                    ["Shortest and longest stitch", f["stitch_mm"]],
                    ["Overlap", f["overlap"]],
                    ["Most landings in 0.5 × 0.5 mm", row["peak_landings"]],
                    ["Time", f"{row['seconds']} s, processor {row['cpu_seconds']} s"],
                    ["Peak memory", f"{row['peak_memory_mb']} MB"],
                ],
            ),
        ]
        files = row.get("files") or {}
        if files:
            out.append(
                ("Machine compatibility", [machine(k, v) for k, v in files.items()])
            )
    if before:
        out.append(("Before this work, same picture and size", [["Result", before]]))
    return out


COMPLETE = "with every mark"


def state(row):
    """One line about a run that does not sound better than it is."""
    if row["technical"] == "failed":
        return "not converted"
    strict = row["strict_dst"] == "exported"
    if not strict and not row.get("experimental"):
        if (row.get("if_confirmed") or {}).get("eligible"):
            return "no machine file before a person confirms the pale parts"
        return "no machine file"
    kind = "strict file" if strict else "experimental files"
    if row["mode"] in ("fidelity", NAMED) and row["basis"] == "as drawn":
        return f"{kind} {COMPLETE}"
    small, gone = row["objects"]["too_small"], []
    if small:
        gone.append(f"{small} tiny marks")
    if row.get("pale_parts_share", 0) >= PALE:
        gone.append("pale parts")
    if row.get("photo_edge"):
        gone.append("the edge of the photo")
    if row["mode"] == "simplified":
        kind += " of a simplified picture"
    if row["mode"] == "optimized":
        kind += " after proposed changes"
    without = f" without {' and '.join(gone)}" if gone else ""
    return f"{kind}{without}, needs approval"


def machine(key, f):
    name = "strict DST" if key == "strict" else f"{key}, experimental"
    if "blocked" in f:
        return [name, "blocked: " + f["blocked"]]
    return [
        name,
        f"exported, {f['records']} records, stitches {f['shortest_stitch_mm']} to "
        f"{f['longest_stitch_mm']} mm, second reader {f['interop']}, "
        f"{f['invalid_movements'] + f['decoded_outside']} violations",
    ]


def text(v):
    if isinstance(v, dict):
        return ", ".join(f"{k.replace('_', ' ')} {text(w)}" for k, w in v.items())
    return v


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("run", type=Path)
    p.add_argument("--before", type=Path)
    p.add_argument("--cloth", action="store_true")
    p.add_argument("--maps", action="store_true")
    p.add_argument(
        "--manifest",
        nargs="+",
        type=Path,
        default=[Path("datasets/complex_artwork/development.json")],
    )
    a = p.parse_args()
    cases = [
        c
        for path in a.manifest
        for c in json.loads(path.read_text(encoding="utf-8"))["cases"]
    ]
    alone = a.run / "timing.json"
    alone = json.loads(alone.read_text(encoding="utf-8")) if alone.is_file() else {}
    known = {c["id"]: c for c in cases}
    place = {c["id"]: n for n, c in enumerate(cases)}
    before = json.loads(a.before.read_text(encoding="utf-8")) if a.before else {}
    found, rows = sorted(a.run.glob("*/row.json")), []
    for wanted, work in ((a.cloth, on_cloth), (a.maps, draw_maps)):
        if not wanted:
            continue
        todo = []
        for path in found:
            row = json.loads(path.read_text(encoding="utf-8"))
            todo.append((known[row["id"]], path.parent))
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(work, *zip(*todo, strict=True)))
    for path in found:
        row = json.loads(path.read_text(encoding="utf-8"))
        again = alone.get(path.parent.name)
        if again and again["native_sha256"] == row["native_sha256"]:
            # Measured with nothing else running, for exactly the same design.
            row.update(again)
            late = row["seconds"] > LIMIT_S
            row["technical"] = "over the time limit" if late else "complete"
        color = path.parent / "cloth.json"
        cloth = json.loads(color.read_text())["color"] if color.is_file() else None
        files = {
            f.stem: f.name
            for f in path.parent.iterdir()
            if f.suffix in (".webp", ".png", ".jpg")
        }
        tables = facts(row, before.get(f"{row['id']}-{row['width_mm']:g}"), cloth)
        rows.append(
            dict(
                id=row["id"],
                title=known[row["id"]]["title"],
                category=known[row["id"]]["category"],
                width_mm=row["width_mm"],
                mode=row.get("mode", "fidelity"),
                technical=row["technical"],
                clean=state(row).endswith(COMPLETE),
                state=state(row),
                folder=path.parent.name,
                views=sorted(files),
                files_of=files,
                facts=[[t, [[text(c) for c in r] for r in body]] for t, body in tables],
            )
        )
    rows.sort(key=lambda r: (place[r["id"]], r["mode"] != "fidelity", r["width_mm"]))
    page = PAGE
    for key, value in (("ROWS", rows), ("VIEWS", VIEWS), ("OVER", OVERLAYS)):
        data = json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
        page = page.replace(f"__{key}__", data)
    (a.run / "index.html").write_text(page, encoding="utf-8", newline="\n")
    print(html.unescape(f"{len(rows)} runs in {a.run / 'index.html'}"))


if __name__ == "__main__":
    main()
