# Generic profile capabilities

generic-dst-1 is a versioned engineering policy. machine_profile.json stores the actual hoop, origins, margin, tolerances, movement and record limits. Generic defaults are 100 by 100 mm centered travel, 0.1 mm coordinates, ±121 units per axis, 0.1–12.1 mm needle length, 200,000 records maximum and stationary color change. Source limits can be tighter. See DST_FORMAT_SPECIFICATION.md and the independent decode evidence. There are no physically verified models.

Studio exposes only strict-dst. Required trims and STOP prevent ordinary export. The command-line three-jump convention requires explicit selection. It emits JUMP deltas (2,−2), (−4,4), (2,−2) in grid units. Independent parsing confirms no penetration or net motion. Actual cutting is unverified. Do not infer firmware behavior from the tag. Diagnostic omission is never a machine export.

# Experimental controller profiles

Three profiles turn a required cut into a run of jumps. They stay experimental until an operator confirms them on the machine. Production exports never use them.

| Profile | Setting on the machine | What the maker documents | Source |
|---|---|---|---|
| J5, Brother PR1050X | Jumpstitch trimming on, DST jump count 5 | A run with exactly this number is a cut. The count can be 1 to 8. | Brother PR1050X manual, and FAQ faqh00000101_002 |
| J8, Brother PR1050X | The same, count 8 | The same | The same |
| J4, Melco SUMMIT | Convert Jumps to Trim on, Count to Convert 4, Optimize Ties off | A run that "meets or exceeds" the number is a cut | SUMMIT User Manual, PDF pages 143 and 144 |

## What changed for Melco

Earlier files treated a longer run as undocumented for all three profiles. The SUMMIT manual says otherwise, so three expectations changed for J4 only:

1. The jumps of a long move may follow the cut code in the same run. The code still returns to the last needle point before the needle travels, and it still has at least two jumps of its own.
2. A long move after a color change would read as a second cut. It now comes before the change, so code and move are one run: cut, move, change the thread. Needle points, threads and their order stay the same.
3. A run may be longer than the count, but never shorter.

Brother documents nothing about longer runs. They stay forbidden there.

## What a count can carry

A cut code needs two jumps of its own. The rest of the count can move the needle, 12.1 mm each and per axis.

| Profile | Longest move after a cut, per axis | Longest move after a color change, per axis |
|---|---:|---:|
| J5 | 36.3 mm | 48.4 mm |
| J8 | 72.6 mm | 84.7 mm |
| J4 | no limit | no limit |

When two parts of one thread lie further apart than that, no sewing order helps while each thread is sewn in one block. Studio says so in the machine list. The first stitch may also not lie too far from the middle of the hoop, because the way there could read as a cut. Such a file is refused.

## How this is tested

`tests/test_controller_expectations.py` reads the finished bytes with a reader of its own and plays them on a model of each controller. It covers:

| Subject | Check |
|---|---|
| Exact jump count | Every Brother cut has exactly 5 or 8 jumps. One more is refused, one less is no cut. |
| Shortest run | A Melco cut has at least 4 jumps. All other runs stay below the count. |
| Required cuts | One cut per cut in the design, at the last needle point before it, and none elsewhere. |
| Color changes | The order of the thread chart, always after a cut, always standing still. |
| Long moves | Gaps from 6 to 130 mm: one cut and the right place, or no file. The limits in the table above are exact. |
| Hoop | Header sizes equal the decoded sizes. A hoop smaller by 0.4 mm is refused. |
| Turned by 90 degrees | Same cuts, threads and counts, with width and height swapped. |
| Oversized artwork | Named as too large. Nothing is scaled down. |
| Decoded movement | Needle points within 0.071 mm of the design, and no visible stitch outside its shape. |

These tests show that the files follow the documents. They do not show what a machine does. For that, sew the packets of `scripts/object_sewout.py`.
