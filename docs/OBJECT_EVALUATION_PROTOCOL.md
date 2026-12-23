# Evaluation protocol for object digitizing

The rules for one later, independent evaluation of the object path. They are prepared and have not been used. The exact limits are in `docs/schemas/object-evaluation-protocol.json`. A test keeps them equal to the limits in the code.

## Three separate sets

| Set | Purpose | May be used for tuning |
|---|---|---|
| Development | Disclosed designs and the project's own ornaments | Yes |
| Reference experiments | The three pictures supplied by the owner | Yes. Never counted as independent |
| Independent | The locked cohort named in `REAL_WORLD_DST_BENCHMARK.md` | No. Closed until the owner decides in writing |

Results of the three sets never share a total.

## Before the run

1. The owner names the cohort and allows one run.
2. Commit all changes and run `python scripts/object_protocol.py freeze RECORD.json`. The record holds the commit, the hash of these rules, the hash of the code and the library versions.
3. Run `python scripts/object_protocol.py check RECORD.json` right before the first case. Any change ends the freeze.

The script never opens a picture or a manifest.

## During the run

* Every case runs once, in the given order, at the given width, with 180 seconds.
* The design mode is maximum fidelity. Nobody accepts an omission, a proposed change or another size.
* A failure does not stop the run. Refusals, timeouts and crashes stay in the total.

## What is reported

Each case lists its outcome with reasons, objects, openings, missing and wrong-color share, line and edge deviation, stitch types, cuts, moves, stitch lengths, all four machine files with the exact refusal, time, memory and hashes. Modeled coverage is one of these measures. It is not called accuracy.

No digital result describes physical quality. That needs a sewn sample with an operator record.

After one run the cases are observed. A later run on them is development.
