# Evaluation protocol for object digitizing

The rules for one independent evaluation of the object path. They were used once, on 2026-12-24. The result is at the end. The exact limits are in `docs/schemas/object-evaluation-protocol.json`. A test keeps them equal to the limits in the code.

## Three separate sets

| Set | Purpose | May be used for tuning |
|---|---|---|
| Development | Disclosed designs and the project's own ornaments | Yes |
| Reference experiments | The three pictures supplied by the owner | Yes. Never counted as independent |
| Independent | The locked cohort named in `REAL_WORLD_DST_BENCHMARK.md` | No, until its one run. Since 2026-12-24 it counts as development |

Results of the three sets never share a total.

## Before the run

1. The owner names the cohort and allows one run.
2. Commit all changes and run `python scripts/object_protocol.py freeze RECORD.json`. The record holds the commit, the hash of these rules, the hash of the code and the library versions.
3. The owner writes a permission file. It names the frozen commit and the hash of the manifest, and nothing else is accepted:

```json
{"owner": "...", "date": "...", "commit": "...", "manifest_sha256": "...", "allow": "one run"}
```

4. Run the set once. The command checks the freeze and the permission first, then writes down every input hash, and only then opens the first case:

```powershell
python scripts/object_evaluate.py run RECORD.json PERMISSION.json MANIFEST.json OUTPUT
```

`object_protocol.py` never opens a picture or a manifest. `python scripts/object_evaluate.py rehearse OUTPUT` goes through the same steps with the disclosed designs. It is how the procedure was tested.

## During the run

* Every case runs once, in the given order, at the given width, in a process of its own. The conversion has 180 seconds.
* The design mode is maximum fidelity. Nobody accepts an omission, a proposed change or another size.
* A failure does not stop the run. Refusals, timeouts and crashes stay in the total.

## What is reported

Each case lists its outcome with reasons, objects, openings, missing share, line and edge deviation, stitch types, density, cuts, moves, stitch lengths, all four machine files with the exact refusal, time, memory and hashes. Modeled coverage is one of these measures. It is not called accuracy.

The wrong-color share is given three times: with the allowance for blended pixels, without it, and the part that lies right beside another thread. None of the definitions changes after the freeze.

Native designs, strict files and experimental files are three separate counts.

No digital result describes physical quality. That needs a sewn sample with an operator record.

After one run the cases are observed. A later run on them is development.

## The run of 2026-12-24

The owner allowed it. Frozen commit `305694c`, manifest hash `5b21544e…5316`, five designs, each run once. The engine was not changed for it or after it.

| Design | Kind | Width | Outcome | Missing | Edge, 95% within | Stitches | Cuts | Strict file | J5, J8, J4 |
|---|---|---:|---|---:|---:|---:|---:|---|---|
| slant | simple | 18 mm | supported | 0.006% | 0.19 mm | 132 | 0 | yes | all |
| elbow | medium | 23 mm | supported | 0.032% | 0.05 mm | 251 | 0 | yes | all |
| clasp | medium | 26 mm | supported | 0.008% | 0.26 mm | 419 | 2 | no, needs cuts | all |
| range | complex | 24 mm | supported | 0.000% | 0.27 mm | 481 | 2 | no, needs cuts | all |
| lantern | complex | 28 mm | supported | 0.022% | 0.14 mm | 489 | 2 | no, needs cuts | all |

Five of five native designs, two strict files, five files for each experimental profile, and no decoded stitch outside its shape. The largest wrong-color share is 0.23%, and it is the same without the allowance for blended pixels. The one opening stayed open. Each conversion took less than one second.

Looking at the pictures shows what the numbers do not fail:

* Rows of fill end in steps where they meet a slanted edge. See slant and range.
* Thin light lines show between some rows of clasp.
* lantern has small notches in the ring and at one end of the roof. elbow has a notch at its corner in the artwork, and it is sewn slightly rounded.

**What this does not show.** Five designs are too few for a rate. They are small, clean drawings of at most three parts by the author of the project, at 256 pixels. They say nothing about photographs, lettering, detailed artwork or customer files. The project's kind "complex" means several parts here, not the detail of the references. Nothing was sewn. A claim about customer artwork needs a new, larger set from other people that nobody has looked at.
