"""A private offline package in which a person judges the openings of the artworks.

    python scripts/opening_review_package.py build OUT DESIGNS MANIFEST...
    python scripts/opening_review_package.py apply ANSWERS.json

`build` writes one page with its pictures. For every spot the page shows the original
and an enlarged region first. The stitches and the answers of the AI readers appear only
after the person has answered, and the first answer is kept. `apply` writes the answers
of a person into `opening_review.json`. It changes no answer of an AI reader.

The pictures may be private. The package belongs in a private folder, never in Git.
"""

import argparse
import hashlib
import html
import json
import random
import sys
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import opening_review  # noqa: E402

# Width in millimeters of the enlarged region.
REGION = 14.0
ANSWERS = ("genuine", "worn", "pale", "background", "unsure")


def fingerprint(review):
    """Names the spots of a package, so that answers never reach other spots."""
    spots = [[r["number"], r["case"], r["at_mm"], r["area_mm2"]] for r in review]
    return hashlib.sha256(json.dumps(spots).encode()).hexdigest()


def order(review, seed=7):
    """Design by design, each in a random order that tells nothing about the result."""
    dice, cases = random.Random(seed), {}
    for row in review:
        cases.setdefault(row["case"], []).append(row)
    names = sorted(cases)
    dice.shuffle(names)
    for name in names:
        dice.shuffle(cases[name])
    return [row for name in names for row in cases[name]]


def outlines(v, spots, back, start):
    """The edge of every spot as pixels of the compared picture."""
    from stitchai_engine import imaging

    labels, counts = imaging.components(
        ~v.ink & ~v.outside, diagonal=False, limit=10**6
    )
    flat, n = labels.ravel(), len(counts)
    ys, xs = np.divmod(np.arange(labels.size), labels.shape[1])
    middle = np.column_stack(
        [np.bincount(flat, weights=q, minlength=n) for q in (xs, ys)]
    ) / np.maximum(counts, 1).reshape(-1, 1)
    out = {}
    for row in spots:
        at = back @ (np.array(row["at_mm"]) - start)
        off = np.hypot(*(middle + 0.5 - at).T) * v.unit
        size = counts * v.unit**2 / row["area_mm2"]
        off = np.where((size > 0.9) & (size < 1.1), off, np.inf)
        off[0] = np.inf
        if off.min() > opening_review.SAME:
            raise ValueError(f"spot {row['number']} is not in this picture")
        mine = labels == int(off.argmin())
        out[row["number"]] = imaging.dilate(mine, 1.5) & ~mine
    return out


def pictures(v, graph, spots, folder):
    """Original, enlarged region and stitches of every spot, in one common frame."""
    from stitchai_engine import perceptual

    start = np.array(v.place(0, 0), dtype=float)
    right = np.array(v.place(1, 0), dtype=float) - start
    down = np.array(v.place(0, 1), dtype=float) - start
    back = np.linalg.inv(np.column_stack([right, down]))
    whole = Image.fromarray(np.asarray(v.rgb, dtype=np.uint8), "RGB")
    sewn = perceptual.drawn(v, graph, most=10**6)
    size = v.owner.shape[1], v.owner.shape[0]
    half = REGION / 2 / v.unit
    edges = outlines(v, spots, back, start)
    for row in spots:
        x, y = back @ (np.array(row["at_mm"]) - start)
        box = [round(q) for q in (x - half, y - half, x + half, y + half)]
        name = f"{row['number']:03d}"
        small = whole.copy()
        small.thumbnail((520, 520), Image.Resampling.LANCZOS)
        f = small.width / size[0]
        ImageDraw.Draw(small).rectangle(
            [q * f for q in box], outline="#e11d48", width=3
        )
        small.save(folder / f"{name}-original.webp", quality=88)
        for kind, im in (
            ("region", whole.resize(size, Image.Resampling.LANCZOS)),
            ("stitches", sewn.resize(size, Image.Resampling.NEAREST)),
        ):
            im = im.crop(box).resize((560, 560), Image.Resampling.BICUBIC)
            edge = Image.fromarray(edges[row["number"]]).crop(box).resize((560, 560))
            im.paste("#e11d48", mask=edge.convert("L"))
            im.save(folder / f"{name}-{kind}.webp", quality=90)


def build(out, designs, manifests):
    from stitchai_engine import stai
    from stitchai_engine.object_graph import ObjectGraph
    from stitchai_engine.source_audit import scene

    review = opening_review.load()
    rows = order(review["openings"])
    files = {
        c["id"]: c["file"]
        for m in manifests
        for c in json.loads(Path(m).read_text(encoding="utf8"))["cases"]
    }
    folder = Path(out)
    (folder / "pictures").mkdir(parents=True, exist_ok=True)
    for case in dict.fromkeys(r["case"] for r in rows):
        made = Path(designs) / f"{case}-{review['width_mm']:g}"
        graph = ObjectGraph.from_dict(
            json.loads((made / "object_graph.json").read_text(encoding="utf8"))
        )
        document = stai.parse((made / "design.stai").read_bytes())
        v = scene(Path(files[case]).read_bytes(), graph, document)
        spots = [r for r in rows if r["case"] == case]
        pictures(v, graph, spots, folder / "pictures")
        print(case, len(spots), flush=True)
    (folder / "review.html").write_text(page(review, rows), encoding="utf8")
    (folder / "READ_ME.txt").write_text(READ_ME, encoding="utf8")


def page(review, rows):
    keep = ("number", "case", "at_mm", "area_mm2", "room_mm", "reader_a", "reader_b")
    data = dict(
        version=review["version"],
        fingerprint=fingerprint(review["openings"]),
        causes={**review["causes"], "unsure": "I cannot tell from the picture"},
        spots=[{k: r.get(k) for k in keep} for r in rows],
    )
    text = json.dumps(data).replace("<", "\\u003c")
    return PAGE.replace("@DATA@", text).replace("@TITLE@", html.escape("Openings"))


def apply(answers, file=opening_review.FILE, day=None):
    """Write the answers of a person. Returns how many spots have one now."""
    review = opening_review.load(file)
    if answers.get("fingerprint") != fingerprint(review["openings"]):
        raise ValueError("these answers belong to other spots")
    by = {r["number"]: r for r in review["openings"]}
    name = str(answers.get("reviewer") or "").strip()
    if not name:
        raise ValueError("the answers do not name a reviewer")
    for given in answers["answers"]:
        row, what = by[given["number"]], given["answer"]
        if what not in ANSWERS or given["first_answer"] not in ANSWERS:
            raise ValueError("unknown answer")
        # Somebody who cannot tell has not decided. The spot stays as it was.
        row["person"] = None if what == "unsure" else what
        row["person_note"] = dict(
            answer=what,
            first_answer=given["first_answer"],
            reason=str(given.get("reason") or "")[:500],
            reviewer=name[:80],
            recorded=str(day or date.today()),
        )
    Path(file).write_text(
        json.dumps(review, indent=1, ensure_ascii=False) + "\n", encoding="utf8"
    )
    return sum(bool(r["person"]) for r in review["openings"])


READ_ME = """Openings of the embroidery designs, for one person to judge

1. Open review.html in a browser. It works without a network.
2. Write your name. For every spot look at the picture and the enlarged region.
   Say what the marked spot is, and why. Only then the page shows the stitches
   and what two AI readers said. You may change your answer. The first one stays
   in the record.
3. Save the answers with the button at the end. You can stop at any time and load
   the saved file again later.
4. Give the file openings-answers.json back. It is entered with
   python scripts/opening_review_package.py apply openings-answers.json

The pictures are private. Do not pass this folder on or upload it.
"""

PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><title>@TITLE@</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:0;color:#172b32;background:#f6f8f8}
main{max-width:1240px;margin:auto;padding:18px}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}
figure{margin:0;flex:1 1 340px}figcaption{font-weight:650;margin-bottom:4px}
figure img{width:100%;max-width:560px;border:1px solid #ccd;border-radius:8px;background:#fff}
fieldset{border:1px solid #ccd;border-radius:8px;background:#fff;margin:14px 0;padding:12px}
label{display:block;margin:5px 0}textarea,input[type=text]{width:100%;font:inherit;padding:6px;box-sizing:border-box}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #9ab;background:#fff;cursor:pointer}
button.main{background:#006c5d;color:#fff}button:disabled{opacity:.5}
progress{width:100%}.ai{background:#fff1dd;padding:10px;border-radius:8px}
:focus-visible{outline:3px solid #17857f;outline-offset:2px}
</style>
<main>
<h1>Is this an opening of the drawing?</h1>
<p>The red square marks the place. Judge only the picture. The stitches and the
answers of two AI readers appear after your own answer.</p>
<label>Your name <input type="text" id="who" autocomplete="name"></label>
<p id="count"></p><progress id="bar"></progress>
<section aria-live="polite">
<h2 id="title"></h2>
<div class="row">
<figure><figcaption>Original</figcaption><img id="original" alt="Artwork with the marked place"></figure>
<figure><figcaption>Enlarged, 14 mm wide</figcaption><img id="region" alt="Enlarged region of the artwork"></figure>
</div>
<fieldset><legend>What is inside the red line of the enlarged region?</legend><div id="choices"></div>
<label>Reason <textarea id="reason" rows="2" maxlength="500"></textarea></label>
<button id="answer" class="main">Record my answer</button></fieldset>
<div id="after" hidden>
<div class="row"><figure><figcaption>Stitches of the current design</figcaption>
<img id="stitches" alt="Stitches at the same place"></figure><div class="ai" id="ai"></div></div>
<p>You may change your answer above. Your first answer stays in the record.</p></div>
</section>
<p class="row"><button id="back">Back</button><button id="next">Next</button>
<button id="open">Next one without an answer</button></p>
<p class="row"><button id="save" class="main">Save the answers as a file</button>
<label>Continue with a saved file <input type="file" id="load" accept=".json"></label></p>
<p id="note" role="status"></p>
</main>
<script>
const data=@DATA@,$=i=>document.getElementById(i),key="openings-"+data.fingerprint.slice(0,16);
let at=0,state={reviewer:"",answers:{}};
try{state=JSON.parse(localStorage.getItem(key))||state}catch(e){}
const keep=()=>{try{localStorage.setItem(key,JSON.stringify(state))}catch(e){}};
function show(){
  const s=data.spots[at],a=state.answers[s.number],f="pictures/"+String(s.number).padStart(3,"0");
  $("title").textContent="Spot "+(at+1)+" of "+data.spots.length+" · design "+s.case+" · "+s.area_mm2+" mm²";
  $("original").src=f+"-original.webp";$("region").src=f+"-region.webp";
  $("choices").replaceChildren(...Object.entries(data.causes).map(([k,t])=>{
    const l=document.createElement("label"),i=document.createElement("input");
    i.type="radio";i.name="what";i.value=k;i.checked=!!a&&a.answer===k;
    l.append(i," "+t[0].toUpperCase()+t.slice(1));return l}));
  $("reason").value=a?a.reason:"";$("after").hidden=!a;
  $("answer").textContent=a?"Change my answer":"Record my answer";
  if(a){$("stitches").src=f+"-stitches.webp";
    $("ai").textContent="AI reader A: "+data.causes[s.reader_a]+". AI reader B: "+data.causes[s.reader_b]+"."}
  else{$("stitches").removeAttribute("src");$("ai").textContent=""}
  const n=Object.keys(state.answers).length;
  $("count").textContent=n+" of "+data.spots.length+" spots answered";$("bar").max=data.spots.length;$("bar").value=n;
  $("back").disabled=!at;$("next").disabled=at===data.spots.length-1;$("save").disabled=!n}
$("answer").onclick=()=>{
  const c=document.querySelector("input[name=what]:checked"),s=data.spots[at],old=state.answers[s.number];
  if(!c){$("note").textContent="Please choose one answer first.";return}
  state.answers[s.number]={answer:c.value,first_answer:old?old.first_answer:c.value,reason:$("reason").value};
  $("note").textContent="Recorded.";keep();show()};
const go=n=>{at=n;$("note").textContent="";show();scrollTo(0,0)};
$("back").onclick=()=>go(at-1);$("next").onclick=()=>go(at+1);
$("open").onclick=()=>{const n=data.spots.findIndex(s=>!state.answers[s.number]);
  n<0?$("note").textContent="Every spot has an answer.":go(n)};
$("who").value=state.reviewer;$("who").oninput=e=>{state.reviewer=e.target.value;keep()};
$("save").onclick=()=>{
  if(!state.reviewer.trim()){$("note").textContent="Please write your name first.";$("who").focus();return}
  const answers=Object.entries(state.answers).map(([n,a])=>({number:+n,...a})),
    file=new Blob([JSON.stringify({version:data.version,fingerprint:data.fingerprint,reviewer:state.reviewer,answers},null,1)],{type:"application/json"}),
    a=document.createElement("a");a.href=URL.createObjectURL(file);a.download="openings-answers.json";a.click();
  $("note").textContent="Saved "+answers.length+" answers as openings-answers.json."};
$("load").onchange=async e=>{
  try{const f=JSON.parse(await e.target.files[0].text());
    if(f.fingerprint!==data.fingerprint)throw 0;
    state={reviewer:f.reviewer,answers:Object.fromEntries(f.answers.map(({number,...a})=>[number,a]))};
    $("who").value=state.reviewer;keep();show();$("note").textContent="Loaded "+f.answers.length+" answers."}
  catch(x){$("note").textContent="This file does not belong to these spots."}};
show();
</script></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="what", required=True)
    one = sub.add_parser("build")
    one.add_argument("out")
    one.add_argument("designs")
    one.add_argument("manifests", nargs="+")
    two = sub.add_parser("apply")
    two.add_argument("answers")
    a = parser.parse_args()
    if a.what == "build":
        build(a.out, a.designs, a.manifests)
    else:
        given = json.loads(Path(a.answers).read_text(encoding="utf8"))
        print(apply(given), "spots have an answer of a person")
