"""Run detect-secrets on the index with no secret text in the output."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument(
    "--initialize",
    action="store_true",
    help="Review and approve synthetic findings before committing the generated fingerprint list",
)
args = parser.parse_args()
baseline = Path("infrastructure/secret-fingerprints.json")
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(
        ["git", "checkout-index", "--all", "--prefix=" + tmp + "/"], check=True
    )
    data = json.loads(
        subprocess.check_output(
            [
                "detect-secrets",
                "scan",
                "--all-files",
                "--exclude-files",
                "secret-fingerprints.json$",
            ],
            cwd=tmp,
        )
    )
hits = {
    file: sorted({v["hashed_secret"] for v in values})
    for file, values in data["results"].items()
}
if args.initialize:
    baseline.write_text(json.dumps(hits, indent=2, sort_keys=True) + "\n")
else:
    known = json.loads(baseline.read_text())
    new = [k for k, v in hits.items() if set(v) - set(known.get(k, []))]
    print(
        json.dumps(
            {
                "scanned": "git index",
                "flagged_files": sorted(hits),
                "unreviewed_files": new,
            }
        )
    )
    if new:
        raise SystemExit(1)
