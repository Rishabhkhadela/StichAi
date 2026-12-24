"""Run the frozen evaluation once, over every case of one set.

python scripts/object_evaluate.py rehearse OUTPUT [AT_ONCE]
python scripts/object_evaluate.py run RECORD.json PERMISSION.json MANIFEST.json OUTPUT

``rehearse`` goes through the same steps with the disclosed designs. Their results are
development results.

``run`` is for a set that nobody has looked at. It starts only when nothing changed
since RECORD was frozen, and when PERMISSION, written by the owner, names this set and
this commit:

    {"owner": "...", "date": "...", "commit": "<frozen commit>",
     "manifest_sha256": "<hash of the manifest>", "allow": "one run"}

Every case gets a process of its own, one after the other in the given order, with the
settings of the protocol. A refusal, a crash or a timeout is a result and stays in the
total. The output folder must be new, so a set cannot quietly be run twice.
"""

import json
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import object_protocol as protocol

RULES = json.loads(protocol.PROTOCOL.read_text(encoding="utf-8"))
DISCLOSED = RULES["sets"]["development"]["manifests"]
SECONDS = RULES["settings"]["seconds_per_case"]
# Pictures and measures follow the conversion. They have no limit of their own.
MEASURING = 240
KINDS = ("strict", "brother-pr1050x-j5", "brother-pr1050x-j8", "melco-summit-j4")


def cases_of(manifest):
    rows = json.loads(Path(manifest).read_text(encoding="utf-8"))
    return rows["cases"] if isinstance(rows, dict) else rows


def write(path, value):
    path.write_text(json.dumps(value, indent=1), encoding="utf-8", newline="\n")


def permitted(record, permission, manifest):
    """Raise unless the owner allowed this set for exactly the frozen state."""
    saved = json.loads(Path(record).read_text(encoding="utf-8"))
    changed = [k for k, v in protocol.state().items() if saved.get(k) != v]
    if changed or protocol.git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("the freeze has ended: " + ", ".join(changed or ["files"]))
    given = json.loads(Path(permission).read_text(encoding="utf-8"))
    wanted = dict(
        commit=saved["commit"],
        manifest_sha256=protocol.digest(Path(manifest).read_bytes()),
        allow="one run",
    )
    wrong = [k for k, v in wanted.items() if given.get(k) != v]
    if wrong or not (given.get("owner") and given.get("date")):
        raise SystemExit(
            "the permission does not cover: " + ", ".join(wrong or ["owner"])
        )
    return dict(record=saved, permission=given)


def one(manifest, key, out):
    """The child process: one case, exactly as the benchmark script runs it."""
    from object_benchmark import run

    if not (out.parent / "started.json").is_file():
        raise SystemExit("started only by an evaluation")
    run(next(c for c in cases_of(manifest) if c["id"] == key), out)


def outcome(manifest, case, out):
    start = time.perf_counter()
    folder = out / case["id"]
    row = dict(id=case["id"], input_sha256=case["sha256"])
    call = [sys.executable, __file__, "case", str(manifest), case["id"], str(folder)]
    try:
        done = subprocess.run(
            call, capture_output=True, text=True, timeout=SECONDS + MEASURING
        )
    except subprocess.TimeoutExpired:
        return dict(row, outcome="timeout", seconds=round(time.perf_counter() - start))
    file = folder / "result.json"
    if done.returncode or not file.is_file():
        last = (done.stderr.strip().splitlines() or ["no message"])[-1]
        # A clear refusal by the engine is not a crash of the program.
        clear = last.split(":")[0].endswith(("ValueError", "GraphError"))
        kind = "refused" if clear else "crash"
        return dict(row, outcome=kind, exit_code=done.returncode, reason=last[:300])
    r = json.loads(file.read_text(encoding="utf-8"))
    files = r.get("export") or {}
    row.update(
        outcome="timeout" if r["seconds"] > SECONDS else r["quality"].lower(),
        reasons=r["reasons"],
        size_mm=r["size_mm"],
        objects=r["objects"],
        techniques=r["techniques"],
        marks_lost=r["lost_marks"],
        openings=r["fidelity"]["openings"],
        missing_share=r["audit"]["missing_share"],
        extra_share=r["audit"]["extra_share"],
        wrong_color_share=r["audit"]["wrong_color_share"],
        wrong_color_share_with_edges=r["audit"]["wrong_color_share_with_edges"],
        wrong_color_share_at_borders=r["audit"]["wrong_color_share_at_borders"],
        centerline=r["fidelity"]["centerline"],
        boundary=r["fidelity"]["boundary"],
        stitch_mm=r["fidelity"].get("stitch_mm"),
        travel=r["travel"],
        density=r["density"],
        files={
            k: files[k].get("blocked") or "made" if k in files else "not tried"
            for k in KINDS
        },
        decoded_outside=sum(f.get("decoded_outside", 0) for f in files.values()),
        native_sha256=r["native_sha256"],
        file_sha256={k: f["sha256"] for k, f in files.items() if "sha256" in f},
        seconds=r["seconds"],
        peak_memory_mb=r["peak_memory_mb"],
    )
    return row


def summary(rows):
    """Counts over all cases. Strict, experimental and native never share a number."""
    made = Counter(
        k for r in rows for k, v in r.get("files", {}).items() if v == "made"
    )
    return dict(
        cases=len(rows),
        outcomes=dict(Counter(r["outcome"] for r in rows)),
        native_supported=sum(r["outcome"] == "supported" for r in rows),
        strict_files=made["strict"],
        experimental_files={k: made[k] for k in KINDS[1:]},
        decoded_stitches_outside=sum(r.get("decoded_outside", 0) for r in rows),
        slowest_seconds=max((r.get("seconds", 0) for r in rows), default=0),
        largest_memory_mb=max((r.get("peak_memory_mb", 0) for r in rows), default=0),
        physical="UNVERIFIED",
    )


def evaluate(manifest, out, basis, at_once=1):
    manifest, rows = Path(manifest), cases_of(manifest)
    out.mkdir(parents=True)
    write(
        out / "started.json",
        dict(
            basis,
            manifest=manifest.as_posix(),
            manifest_sha256=protocol.digest(manifest.read_bytes()),
            settings=RULES["settings"],
            inputs={c["id"]: c["sha256"] for c in rows},
        ),
    )
    done = []
    with ThreadPoolExecutor(at_once) as pool:
        for row in pool.map(lambda c: outcome(manifest, c, out), rows):
            done.append(row)
            print(row["id"], row["outcome"], row.get("files", row.get("reason")))
            # Kept after every case, so a break of the run stays visible.
            write(out / "cases.json", done)
    write(out / "summary.json", summary(done))
    print(json.dumps(summary(done)))


def main(action, *args):
    if action == "case":
        one(args[0], args[1], Path(args[2]))
    elif action == "rehearse" and len(args) in (1, 2):
        at_once = int(args[1]) if len(args) == 2 else 1
        for manifest in DISCLOSED:
            name = Path(manifest).parent.name + "-" + Path(manifest).stem
            evaluate(
                protocol.ROOT / manifest,
                Path(args[0]) / name,
                dict(set="development", note="Used for tuning. Not independent."),
                at_once,
            )
    elif action == "run" and len(args) == 4:
        record, permission, manifest, out = args
        basis = permitted(record, permission, manifest)
        evaluate(manifest, Path(out), dict(set="independent", **basis))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(*(sys.argv[1:] or [""]))
