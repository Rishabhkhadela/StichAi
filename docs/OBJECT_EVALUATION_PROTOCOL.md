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
