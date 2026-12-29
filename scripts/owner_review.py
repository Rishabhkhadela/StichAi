"""One private offline page for every visual decision that waits for the owner.

    python scripts/owner_review.py build OUT JOBS REFERENCE_B OPENINGS PLAN.json MANIFEST...
    python scripts/owner_review.py check OUT owner-decisions.json

`build` reads finished jobs and draws the pictures from their stitches. Nothing is
chosen beforehand: a question without an answer stays open. `check` compares a saved
file of answers with the page it came from and lists what was decided. It changes no
design. A decision only counts for exactly the stitches that were shown, so every
question carries the checksums of its designs.

The openings keep their own package, because there a person has to judge the picture
before seeing any stitches. This page only leads to it and never shows an answer of an
AI reader. The pictures are private. The page belongs in a private folder, never in Git.
"""

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "owner-review-1"
UNDECIDED = "undecided"
CHOICES = dict(
    reference=("approved", "candidate-1", "candidate-2"),
    shades=("accept", "reject"),
    pale=("artwork", "cloth"),
    silver=("leave", "answer-drawn", "answer-professional"),
)


def fingerprint(questions):
    """Names the questions with the exact designs that they are about."""
    known = [[q["id"], q["kind"], q["designs"]] for q in questions]
    return hashlib.sha256(json.dumps(known, sort_keys=True).encode()).hexdigest()


def check(page, given):
    """{question: answer} of a saved file, or ValueError. Open questions stay out."""
    if given.get("version") != VERSION or given.get("fingerprint") != page["key"]:
        raise ValueError("these answers belong to other designs")
    if not str(given.get("reviewer") or "").strip():
        raise ValueError("the answers do not name a person")
    asked = {q["id"]: q for q in page["questions"]}
    out = {}
    for name, answer in given["answers"].items():
        if name not in asked:
            raise ValueError("unknown question")
        what = answer["answer"]
        if what == UNDECIDED:
            continue
        if what not in CHOICES[asked[name]["kind"]]:
            raise ValueError("unknown answer")
        out[name] = dict(answer=what, note=str(answer.get("note") or "")[:1000])
    return out


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _small(image, to, most=1100):
    from PIL import Image

    im = image.convert("RGBA")
    paper = Image.new("RGBA", im.size, "white")
    paper.alpha_composite(im)
    paper = paper.convert("RGB")
    paper.thumbnail((most, most), Image.Resampling.LANCZOS)
    paper.save(to, quality=86)
    return to.name


def _marked(image, review, places, to):
    """The picture with a number on every place that is asked about."""
    from PIL import ImageDraw, ImageFont

    at, im = review["picture"], image.convert("RGB")
    k = max(1.0, 1600 / max(im.size))
    im = im.resize([round(k * n) for n in im.size])
    f = k * image.width / at["size_px"][0]
    draw, font = ImageDraw.Draw(im), ImageFont.load_default(size=26)

    def px(p):
        x = at["center_px"][0] + p[0] / at["mm_per_pixel"]
        return x * f, (at["center_px"][1] - p[1] / at["mm_per_pixel"]) * f

    for place in places:
        if place.get("outline"):
            ring = [px(p) for p in place["outline"]]
            draw.line([*ring, ring[0]], fill="#e11d48", width=4)
    for n, place in enumerate(places, 1):
        if place.get("outline"):
            x, y = px(place["at_mm"])
            draw.text(
                (x, y),
                str(n),
                fill="#e11d48",
                font=font,
                anchor="mm",
                stroke_width=4,
                stroke_fill="white",
            )
    return _small(im, to, 1600)


def _figures(folder):
    row = json.loads((folder.parent / f"{folder.name}.json").read_text("utf8"))
    look = json.loads((folder / "review.json").read_text("utf8"))["look"]
    graph = json.loads((folder / "object_graph.json").read_text("utf8"))
    return dict(
        threads=len({o["color"] for o in graph["objects"] if o["kind"] != "mark"}),
        cuts=row["sewing"]["cuts"],
        minutes=round(row["sewing"]["estimated_minutes"]),
        likeness=round(look["likeness"], 2),
        doubtful=look["doubtful"],
    )


def build(out, jobs, reference, openings, plan, manifests):
    from PIL import Image

    out, jobs, reference = Path(out), Path(jobs), Path(reference)
    plan = json.loads(Path(plan).read_text("utf8"))
    cases = {
        c["id"]: c
        for m in manifests
        for c in json.loads(Path(m).read_text("utf8"))["cases"]
    }
    shots = out / "pictures"
    shots.mkdir(parents=True, exist_ok=True)
    questions = []

    def picture(name):
        c = cases[name]
        im = Image.open(ROOT / c["file"])
        return im.crop(tuple(c["crop"])) if c.get("crop") else im

    def shot(name, mode):
        to = shots / f"{name}-{mode}.webp"
        im = picture(name) if mode == "picture" else None
        return "pictures/" + _small(
            im or Image.open(jobs / name / mode / "look.png"), to
        )

    def design(name, mode):
        return _sha(jobs / name / mode / "design.stai")

    r = plan["reference"]
    pictures = []
    for title, file in r["pictures"]:
        to = shots / f"reference-{len(pictures)}.webp"
        pictures.append([title, "pictures/" + _small(Image.open(reference / file), to)])
    questions.append(
        dict(
            id="reference-b",
            kind="reference",
            title="Reference B: which version is valid?",
            text=r["text"],
            pictures=pictures,
            rows=r["rows"],
            designs=[_sha(reference / f) for f in r["designs"]],
        )
    )
    for name in plan["shades"]:
        now, new = (jobs / name / m for m in ("drawn", plan["shades"][name]["mode"]))
        questions.append(
            dict(
                id=f"shades-{name}",
                kind="shades",
                title=f"{name}: keep light and dark shades apart?",
                text=plan["shades"][name]["text"],
                pictures=[
                    ["Picture", shot(name, "picture")],
                    ["Stitches now", shot(name, "drawn")],
                    ["Stitches with closer shades", shot(name, new.name)],
                ],
                figures=[["Now", _figures(now)], ["Closer shades", _figures(new)]],
                designs=[design(name, "drawn"), design(name, new.name)],
            )
        )
    for name in plan["pale"]:
        review = json.loads((jobs / name / "drawn/review.json").read_text("utf8"))
        places = [p for p in review["places"] if not p["decision"]]
        marked = _marked(picture(name), review, places, shots / f"{name}-marked.webp")
        for n, p in enumerate(places, 1):
            many = p.get("places")
            questions.append(
                dict(
                    id=f"pale-{name}-{p['id']}",
                    kind="pale",
                    group=name,
                    title=f"{many} smaller places" if many else f"Place {n}",
                    text=f"{p['area_mm2']:g} mm², read as {p['read_as']}. {p['why']}",
                    rgb=p["rgb"],
                    cloth=p["cloth_rgb"],
                    designs=[design(name, "drawn")],
                )
            )
        plan["pale"][name]["pictures"] = [
            ["Picture with the places", "pictures/" + marked],
            ["Stitches now", shot(name, "drawn")],
        ]
    s = plan["silver"]
    questions.append(
        dict(
            id="silver",
            kind="silver",
            title="Silver: what about the parts without thread?",
            text=s["text"],
            pictures=[
                ["Picture", shot("silver", "picture")],
                ["Stitches now", shot("silver", "drawn")],
                *(
                    [
                        v,
                        "pictures/"
                        + _small(
                            Image.open(jobs / f / "look.png"),
                            shots / f"silver-{n}.webp",
                        ),
                    ]
                    for n, (v, f) in enumerate(s["pictures"])
                ),
            ],
            rows=s["rows"],
            designs=[
                design("silver", "drawn"),
                *(_sha(jobs / f / "design.stai") for _, f in s["pictures"]),
            ],
        )
    )
    target = out / "openings"
    if not target.exists():
        shutil.copytree(openings, target)
    facts = (target / "review.html").read_text("utf8").split("const data=", 1)[1]
    opened = json.JSONDecoder().raw_decode(facts)[0]
    page = dict(
        version=VERSION,
        key=fingerprint(questions),
        questions=questions,
        groups=plan["pale"],
        silver=s["options"],
        openings=dict(count=len(opened["spots"]), key=opened["fingerprint"]),
    )
    text = json.dumps(page).replace("<", "\\u003c")
    (out / "page.json").write_text(json.dumps(page, indent=1), encoding="utf8")
    (out / "index.html").write_text(PAGE.replace("@DATA@", text), encoding="utf8")
    return page


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Decisions for StitchAI</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;margin:0;color:#172b32;background:#f6f8f8}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ccd6d8;z-index:2}
header>div,main{max-width:1240px;margin:auto;padding:12px 18px}
header>div{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
nav{display:flex;gap:12px;flex-wrap:wrap}h1{font-size:19px;margin:0}h2{margin:34px 0 6px}
article{background:#fff;border:1px solid #ccd6d8;border-radius:10px;padding:14px;margin:14px 0}
article h3{margin:0 0 4px}.done{border-left:6px solid #006c5d}
.pics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:12px;margin:10px 0}
figure{margin:0}figcaption{font-weight:650}figure img{width:100%;max-height:520px;object-fit:contain;background:#fff;border:1px solid #dde}
.scroll{overflow-x:auto}table{border-collapse:collapse}td,th{padding:4px 14px 4px 0;text-align:left;border-bottom:1px solid #dde}
fieldset{border:0;padding:0;margin:8px 0;display:flex;gap:8px 18px;flex-wrap:wrap}legend{font-weight:650}
input[type=text],textarea{font:inherit;padding:6px;border:1px solid #9ab;border-radius:6px}textarea{width:100%}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid #6d868c;background:#fff;cursor:pointer}
button.main{background:#006c5d;color:#fff}.places{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(330px,100%),1fr));gap:10px}
.places article{margin:0;padding:10px}.tone{display:inline-block;width:44px;height:16px;border:1px solid #889;vertical-align:middle}
small{color:#46595f}:focus-visible{outline:3px solid #17857f;outline-offset:2px}
</style>
<header><div><h1>Decisions for StitchAI</h1>
<label>Your name <input type="text" id="who" autocomplete="name"></label>
<span id="count" role="status"></span>
<button id="save" class="main">Save my decisions</button>
<label>Load a saved file <input type="file" id="load" accept=".json"></label>
<span id="note" role="status"></span></div></header>
<main>
<p><b>Nothing is decided yet, and nothing is chosen for you.</b> Look at the pictures and answer
what you like. Open questions stay open. The page works without a network, and your answers stay in
this browser until you save them as a file. All stitch pictures are drawn from the real stitches.
No machine has sewn any of them. The pictures are private. Do not pass this folder on.</p>
<nav id="nav" aria-label="Parts"></nav><div id="all"></div></main>
<script>
const data=@DATA@,$=i=>document.getElementById(i),key="owner-"+data.key.slice(0,16);
let state={reviewer:"",answers:{}};
try{state=JSON.parse(localStorage.getItem(key))||state}catch(e){}
const keep=()=>{try{localStorage.setItem(key,JSON.stringify(state))}catch(e){}};
const el=(tag,text,to,set={})=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;Object.assign(e,set);if(to)to.append(e);return e};
const words={reference:[["approved","Keep the approved version"],["candidate-1","Use candidate 1, dots"],["candidate-2","Use candidate 2, lines"]],
 shades:[["accept","Accept closer shades"],["reject","Reject, keep as now"]],
 pale:[["artwork","Artwork, sew it"],["cloth","Cloth, leave it bare"]],silver:data.silver};
const redraw=[];
function count(){
  const n=data.questions.filter(q=>(state.answers[q.id]||{answer:"undecided"}).answer!=="undecided").length;
  $("count").textContent=n+" of "+data.questions.length+" answered";redraw.forEach(f=>f())}
function set(id,change){state.answers[id]={answer:"undecided",note:"",...state.answers[id],...change};keep();count()}
function choices(q,to){
  const f=el("fieldset",null,to);el("legend","Your decision",f);const all=[];
  for(const [v,t] of [...words[q.kind],["undecided","Not decided"]]){
    const l=el("label",null,f),i=el("input",null,l,{type:"radio",name:q.id,value:v});l.append(" "+t);
    i.onchange=()=>set(q.id,{answer:v});all.push(i)}
  redraw.push(()=>{const a=(state.answers[q.id]||{answer:"undecided"}).answer;
    all.forEach(i=>i.checked=i.value===a);to.classList.toggle("done",a!=="undecided")})}
function pictures(rows,to){const g=el("div",null,to,{className:"pics"});
  for(const [t,src] of rows){const f=el("figure",null,g);el("figcaption",t,f);
    const a=el("a",null,f,{href:src,target:"_blank"});el("img",null,a,{src,alt:t+". Opens larger",loading:"lazy"})}}
function table(head,rows,to){const w=el("div",null,to,{className:"scroll"}),t=el("table",null,w),h=el("tr",null,t);
  head.forEach(x=>el("th",x,h,{scope:"col"}));
  rows.forEach(r=>{const l=el("tr",null,t);r.forEach((x,i)=>el(i?"td":"th",x,l,i?{}:{scope:"row"}))})}
function card(q,to){const a=el("article",null,to);el("h3",q.title,a);if(q.text)el("p",q.text,a);
  if(q.pictures)pictures(q.pictures,a);if(q.rows)table(q.rows[0],q.rows.slice(1),a);
  if(q.figures)table(["","Threads","Cuts","About minutes","Likeness to the picture","Visual check"],
    q.figures.map(([n,f])=>[n,f.threads,f.cuts.toLocaleString("en"),f.minutes,f.likeness.toFixed(2),f.doubtful?"please compare":"no doubt"]),a);
  choices(q,a);const l=el("label","Note ",a),t=el("textarea",null,l,{rows:2,maxLength:1000});
  t.oninput=()=>set(q.id,{note:t.value});redraw.push(()=>{const v=(state.answers[q.id]||{}).note||"";if(t.value!==v)t.value=v})}
function part(id,title,text){const s=el("section",null,$("all"),{id});el("h2",title,s);if(text)el("p",text,s);
  el("a",title,$("nav"),{href:"#"+id});return s}
const of=k=>data.questions.filter(q=>q.kind===k);
of("reference").forEach(q=>card(q,part("b","Reference B")));
const o=part("openings","Openings","There are "+data.openings.count+" places where the drawing may have an opening. You judge the picture first. Only then that page shows the stitches and what two AI readers said. Your answers and theirs are kept apart, in a file of their own.");
el("a","Open the "+data.openings.count+" openings",o,{href:"openings/review.html",target:"_blank"});
const op=el("p",null,o);redraw.push(()=>{let n=0;try{n=Object.keys((JSON.parse(localStorage.getItem("openings-"+data.openings.key.slice(0,16)))||{answers:{}}).answers).length}catch(e){}
  op.textContent=n+" of "+data.openings.count+" answered in this browser. Save them there with the button at the end of that page."});
const pale=part("pale","Pale parts","The reading took these pale parts for artwork. A machine file is only made after a person has confirmed them. Say for each place whether it is drawn or bare cloth.");
for(const [name,g] of Object.entries(data.groups)){const s=el("article",null,pale);el("h3",name,s);el("p",g.text,s);pictures(g.pictures,s);
  const mine=data.questions.filter(q=>q.group===name),bar=el("p",null,s);
  for(const [v,t] of words.pale){const b=el("button","All open places here: "+t,bar);bar.append(" ");
    b.onclick=()=>{const left=mine.filter(q=>(state.answers[q.id]||{answer:"undecided"}).answer==="undecided");
      left.forEach(q=>state.answers[q.id]={note:"",...state.answers[q.id],answer:v});keep();count();$("note").textContent=left.length+" places of "+name+" answered."}}
  const d=el("details",null,s);el("summary",mine.length===1?"The one question":"Decide "+mine.length+" places one by one",d);
  const box=el("div",null,d,{className:"places"});
  for(const q of mine){const a=el("article",null,box);el("h3",q.title,a);const p=el("p",null,a);
    for(const [t,c] of [["Place ",q.rgb],[" Cloth ",q.cloth]]){p.append(t);el("span",null,p,{className:"tone"}).style.background="rgb("+c+")"}
    el("small",q.text,a);choices(q,a)}}
const sh=part("shades","Closer shades","The first reading joins light and dark shades of one color into one thread. The second one keeps them apart. It looks closer to the picture and needs more threads, cuts and time.");
of("shades").forEach(q=>card(q,sh));
of("silver").forEach(q=>card(q,part("silver","Silver")));
$("who").value=state.reviewer;$("who").oninput=e=>{state.reviewer=e.target.value;keep()};
$("save").onclick=()=>{
  if(!state.reviewer.trim()){$("note").textContent="Please write your name first.";$("who").focus();return}
  const file=new Blob([JSON.stringify({version:data.version,fingerprint:data.key,reviewer:state.reviewer,saved:new Date().toISOString(),answers:state.answers},null,1)],{type:"application/json"}),
    a=el("a",null,null,{href:URL.createObjectURL(file),download:"owner-decisions.json"});a.click();
  $("note").textContent="Saved as owner-decisions.json."};
$("load").onchange=async e=>{
  try{const f=JSON.parse(await e.target.files[0].text());
    if(f.version!==data.version||f.fingerprint!==data.key)throw 0;
    state={reviewer:f.reviewer,answers:f.answers};$("who").value=state.reviewer;keep();count();$("note").textContent="Loaded."}
  catch(x){$("note").textContent="This file does not belong to these designs."}};
addEventListener("focus",count);count();
</script></html>
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="what", required=True)
    one = sub.add_parser("build")
    for name in ("out", "jobs", "reference", "openings", "plan"):
        one.add_argument(name)
    one.add_argument("manifests", nargs="+")
    two = sub.add_parser("check")
    two.add_argument("out")
    two.add_argument("answers")
    a = parser.parse_args()
    if a.what == "build":
        made = build(a.out, a.jobs, a.reference, a.openings, a.plan, a.manifests)
        print(len(made["questions"]), "questions, none of them answered")
    else:
        page = json.loads((Path(a.out) / "page.json").read_text("utf8"))
        try:
            found = check(page, json.loads(Path(a.answers).read_text("utf8")))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            sys.exit(f"refused: {e}")
        for name, row in found.items():
            print(name, row["answer"], "|", row["note"])
        print(
            len(found), "of", len(page["questions"]), "decided. No design was changed."
        )
