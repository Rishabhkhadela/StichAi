"""The small ZIP that an embroidery operator gets for the first five supervised samples.

    python scripts/operator_package.py PACKETS OUT.zip

PACKETS is a folder made by object_sewout.py. It is only read, and a changed packet stops
the script. The ZIP holds the five strict machine files, one picture each, their sizes,
their checksums, one page to print and empty records. No experimental file, no customer
artwork and no result goes in. The same packets always give the same bytes.
"""

import hashlib
import io
import json
import sys
import zipfile
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sewout_record as records  # noqa: E402

FIELDS = (
    "size",
    "stitches",
    "threads",
    "hoop",
    "cloth_to_start_with",
    "stabilizer_to_start_with",
    "underlay",
    "pull_compensation",
)

RULES = (
    "Only a trained operator sews these files, on scrap cloth, and watches every stitch.",
    "Sew in the order of the numbers. Stop at the first fault. Do not go on to the next"
    " number until the one before it is clean.",
    "Every file has one color and no cut inside. Turn automatic jump cuts off.",
    "Before you start, compare the size on the machine with the size here. If they differ,"
    " do not sew.",
    "Do not scale, turn or edit a file on the machine.",
    "Write machine, hoop, cloth, stabilizer, needle, thread, speed and your own limits"
    " into the record before the first stitch.",
    "Afterwards measure, and photograph front and back with a ruler, at least 800 pixels"
    " on the longer side.",
    "Write down what you see, also when it is bad. Leave a field empty rather than guess.",
)


def rows(packets):
    known = json.loads(Path(packets, "index.json").read_text("utf-8"))
    for n, sample in enumerate(records.ORDER, 1):
        found = records.packet(packets, sample)
        row = next(
            r for r in known if r["sample"] == sample and r["target"] == "strict"
        )
        if row["threads"] != 1 or row["expected_cuts"] or row["blocked"]:
            raise SystemExit(f"{sample} is no plain file of one color without cuts")
        yield n, sample, found, row


def page(items):
    cards = []
    for n, sample, found, row in items:
        lines = "".join(
            f"<tr><th>{escape(k.replace('_', ' ').capitalize())}</th>"
            f"<td>{escape(str(row[k]))}</td></tr>"
            for k in FIELDS
        )
        cards.append(
            f"<section><h2>{n}. {records.TITLES[sample]}</h2>"
            f"<p><b>{escape(row['question'])}</b></p>"
            f'<img src="{n}-{sample}.png" alt="Planned stitches of {sample}">'
            f"<table><tr><th>File</th><td>{n}-{sample}.dst</td></tr>{lines}"
            f"<tr><th>SHA-256</th><td><code>{found['sha256']}</code></td></tr></table>"
            "</section>"
        )
    rules = "".join(f"<li>{escape(r)}</li>" for r in RULES)
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width"><title>Five samples to sew'
        "</title><style>body{font:15px/1.45 system-ui,sans-serif;max-width:900px;"
        "margin:auto;padding:18px;color:#172b32}section{break-inside:avoid;border-top:"
        "1px solid #aab;padding:10px 0}img{width:240px;max-width:100%;float:right;"
        "margin-left:16px;border:1px solid #ccd}table{border-collapse:collapse}"
        "th{text-align:left;padding:3px 12px 3px 0;vertical-align:top}code{overflow-wrap:"
        "anywhere;font-size:12px}section::after{content:'';display:block;clear:both}"
        "</style><h1>Five samples to sew</h1><p>These files were checked by a program"
        " only. <b>Nobody has sewn them yet.</b> Your records are the first evidence.</p>"
        f"<ol>{rules}</ol>{''.join(cards)}<h2>Afterwards</h2><p>Fill in one file of the"
        " folder <code>records</code> per sample, put the photographs beside it, and send"
        " everything back. For a second try of the same sample, copy the empty record and"
        " write what you changed. Change one thing only.</p></html>\n"
    )


def blank(sample):
    """The empty record that sewout_record.py checks later."""
    out = dict(schema=records.SCHEMA, sample=sample, attempt=1)
    out |= {name: None for name, *_ in records.FIELDS}
    out |= {name: dict(file=None, sha256=None) for name, _ in records.PHOTOS}
    return json.dumps(out | dict(notes=""), indent=1) + "\n"


def files(packets):
    items = list(rows(packets))
    out = {"START_HERE.html": page(items).encode()}
    for n, sample, found, _ in items:
        out[f"{n}-{sample}.dst"] = (found["folder"] / "design.dst").read_bytes()
        out[f"{n}-{sample}.png"] = (found["folder"] / "sewn.png").read_bytes()
        out[f"records/{sample}-1/record.json"] = blank(sample).encode()
        sheet = records.form(sample, 1, found)
        out[f"records/{sample}-1/sheet.html"] = sheet.encode()
    sums = [f"{hashlib.sha256(v).hexdigest()}  {k}" for k, v in sorted(out.items())]
    out["SHA256SUMS.txt"] = ("\n".join(sums) + "\n").encode()
    return out


def pack(content):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(content.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(info, data)
    return raw.getvalue()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    made = pack(files(sys.argv[1]))
    Path(sys.argv[2]).write_bytes(made)
    print(sys.argv[2], len(made), "bytes", hashlib.sha256(made).hexdigest())
