"""Run the eight already observed cohorts using an empty evidence directory."""

import argparse
import subprocess
import sys
from pathlib import Path

import evaluate122 as runner
from evaluate121 import aggregate, save
from evaluate126 import SOURCE, LOCK, cohort


def run(out: Path):
    out.mkdir(parents=True, exist_ok=False)
    for group in (
        "development",
        "new_development",
        "independent",
        "regression",
        "former_locked",
        "pictographs",
        "locked",
    ):
        subprocess.run(
            [
                sys.executable,
                "scripts/evaluate125.py",
                "--out",
                str(out),
                "--split",
                group,
            ],
            check=True,
        )
    runner.out = out
    # Preserve the old directory name to make the evidence comparable.
    rows = [runner.assess(r, SOURCE, "unseen") for r in cohort()]
    save(
        out / "held_out.json", dict(manifest=LOCK, summary=aggregate(rows), cases=rows)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    run(parser.parse_args().destination)
