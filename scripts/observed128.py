"""Run the 216 observed cases into an unused directory from a single checkout."""

import argparse
from pathlib import Path
from evaluate127 import SOURCE, LOCK, cohort
from evaluate121 import aggregate, save
from observed127 import run
import evaluate122 as runner
from report127 import analyze

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    run(out)
    runner.out = out
    rows = [runner.assess(r, SOURCE, "previous") for r in cohort()]
    save(
        out / "previous.json", dict(manifest=LOCK, summary=aggregate(rows), cases=rows)
    )
    analyze(out, out)
