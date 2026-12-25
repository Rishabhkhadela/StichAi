# Protocol for the complex artwork challenge

These rules were written before anyone opened the ten reserved designs. They apply to the open development set and to the one run of the reserved set.

## The two sets

| Set | Designs | Who has seen it | May be used for tuning |
|---|---:|---|---|
| Development, `datasets/complex_artwork/development.json` | 20 | Everybody | Yes |
| Reserved, `.private/complex_reserved/manifest.json` | 10 | Only the separate selecting agent | No, until its one run |

All pictures come from one pool of public domain and CC0 collections. A hash of the picture's key split the pool into two halves before any picture was converted. The development set was chosen from the open half. The sources, licenses and hashes of the 20 are in `datasets/complex_artwork/RIGHTS.md`.

A separate agent chose the ten from the closed half. It could not see the engine or its results. Its order was to choose artwork that a customer could bring, spread over at least eight of the requested kinds, with at least two clean graphics and at least three photographs or scans of real objects. It reported only the number of cases, the number of kinds and the hash of the list.

SHA-256 of the reserved list: `6717cd686589fa49388892ab68d697494d07b34e5618c32d471f5d14011872bb`

**One disclosed slip.** On 2026-12-24 a command by the developing agent printed the names of the five top fields of the reserved list: `schema`, `set`, `selected_by`, `date`, `cases`. No case, title, category or picture was shown. The same structure is in the instructions that the selecting agent received, so nothing new was learned.

The five designs of `datasets/dst1321/independent.json` are not used here. Their one run is over, and they count as development.

## Settings

| Setting | Value |
|---|---|
| Sizes | 100 mm wide first, then 50, 150 and 200 mm |
| Mode | Maximum fidelity. All settings at their defaults |
| Second mode | Optimized at 100 mm. Its proposals are reported apart and count as not approved |
| Crowded pictures | When the engine refuses a picture with too many shapes, it names a smallest area. The design is run again with that area, at most four times, and reported apart as *simplified* |
| Time | 180 seconds for a conversion. A longer one counts as over the limit, also when it finishes. The process is stopped after 900 seconds, including measuring and drawing |
| Timing | The 100 mm runs go one after the other, with nothing else running |
| Size of a design file | A native file holds at most 32 MB. A design whose file would be larger counts as failed, with the size as its reason |
| Failures | A refusal, a crash and a stopped process are results. They stay in every total |
| Attempts | One for each design, size and mode |

Nobody accepts an omission, a proposal or another size during a run.

## What counts as what

| Word | Meaning |
|---|---|
| Technical conversion | The process ended with a stitch plan within the time limit |
| Complete native design | Every object that is large enough to sew has a stitch path, and no path misses its target |
| Supported | Complete, no open question, and all five limits below are kept |
| Strict DST | An ordinary file without experimental cut markers |
| Experimental DST | A file for a named machine profile. No such profile has been confirmed on a machine |
| Marks left out | A file without the marks that are smaller than one stitch, or without pale parts. It is a proposal and needs the owner's approval |
| Physical quality | Unverified for every design |

## Limits and measures

The limits are those of `docs/schemas/object-evaluation-protocol.json`. They did not change for this challenge.

| Measure | Limit | Source |
|---|---:|---|
| Missing thread, share of the drawn area | 2% | `source-pixels-4` |
| Thread on bare ground | 2% | `source-pixels-4` |
| Wrong color, with the allowance for blended pixels | 2% | `source-pixels-4` |
| Difference between a thread and its color in the picture | 15 in CIELAB | `source-pixels-4` |
| Coverage of each object | 95% | object digitizer |

The other measures come from `source-fidelity-1`: center line and boundary deviation, stitch direction, overlap, stitch lengths and openings. A decorative opening is an enclosed area of at least 1 mm² in the color of the ground, with room for a circle of 0.8 mm. It counts as kept when thread covers less than half of it. Cuts, jumps, needle-up travel and the most landings in a cell of 0.5 mm are counted from the commands.

**A stricter look at color, without a limit.** `source-pixels-4` calls a color wrong from a CIELAB distance of 30 on. Olive leaves sewn in gold thread pass that test. The reports therefore also give the *color shift*: the share of the evenly colored area whose thread is more than 20 away from the picture. It decides nothing, and it does not replace the fixed measure.

**Pale parts.** `source-pixels-4` only counts what differs from the ground by at least 45 of 255 in one color channel. White petals on pale green paper stay below that, so they can be missing without any trace in the numbers. The engine does not sew them, because a stain on old paper differs from the ground just as much. It names them: parts between drawn shapes that are more than 9 away from the ground in CIELAB. The reports give their share of the picture. From 0.3% on, a file does not count as made with every mark, and it needs approval.

Every DST is decoded by two independent readers. The previews show the stitches decoded from the bytes of the file, not the plan. The background of a picture is read as cloth and gets no thread, so a design is only right on cloth of about that color. `complex_report.py --cloth` names the color and draws every decoded file on it.

### What was corrected in the comparison, before the freeze

`source-pixels-4` compares with the color of the ground. On tinted, uneven or dark ground it first took paper texture and drifting light for artwork. The corrected version follows the hue of the ground and its most common tone. It gives the same values as before on all 34 pictures that the project already had. Four of the new pictures changed: tulip, spray, knotwork and patchwork.

### What changed after the reserved run

Everything above describes `source-pixels-4`. The results in REAL_WORLD_COMPLEX_ARTWORK_CHALLENGE.md and RESERVED_ARTWORK_RESULTS.md were measured with it, and they stay as they are.

The reserved run showed that this measure misses parts that are as bright as the ground but clearly of another hue, such as the green leaves of r04. Since 2026-12-25 the measure is `source-pixels-5`. It is stricter in two ways and keeps every limit:

* An area also counts as drawn when its hue differs from the ground by more than 14 in CIELAB.
* The edge of a photo counts neither as cloth nor as artwork. A cloth color that a person named is used here too.

ARTWORK_REPAIR_RESULTS.md measures the old and the new designs with the new measure, so that both can be compared.

### What the measures do not show

* When one picture pixel is wider than the 0.25 mm tolerance, thread at the edge of a shape can count as thread on bare ground although the shape is right. The report names this cause as *insufficient source resolution*. The design still counts as held.
* A line may have gaps of up to about 0.5 mm without counting as missing. The review pictures show them.
* Pencil lines with very low contrast do not count as drawn. When they are sewn, they appear as thread on bare ground.
* Cloth texture in a photograph can count as missing thread.
* Modeled coverage is not a judgment about a sewn piece.

## The one run of the reserved set

1. Commit everything. Run `python scripts/object_protocol.py freeze RECORD.json`. The record holds the commit, the hash of the code and the versions of the libraries.
2. The owner writes a permission file for this commit and this list:

```json
{"owner": "...", "date": "...", "commit": "...", "manifest_sha256": "6717cd68…72bb", "allow": "one run"}
```

3. Run the set once. The command checks the freeze and the permission before it opens the list:

```powershell
python scripts/complex_challenge.py reserved RECORD.json PERMISSION.json .private/complex_reserved/manifest.json OUTPUT
python scripts/complex_summary.py OUTPUT
```

4. Report all ten, including refusals, timeouts and crashes. No change of the engine, a limit or a measure comes between two designs.

After this run the ten count as development. A claim about new artwork then needs a new set.

**The run took place on 2026-12-25** at commit `118c265`. The computer ran short of memory, so it was done in parts, and four runs were started a second time with the owner's permission. The results, the interruptions and the numbers with first starts only are in [RESERVED_ARTWORK_RESULTS.md](RESERVED_ARTWORK_RESULTS.md). The rules above were not changed.
