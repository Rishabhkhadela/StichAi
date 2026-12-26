# Records of the first sew-outs

**Physical qualification is BLOCKED.** Nothing has been sewn, and no real record exists. This page is about how the first results are written down, so that later claims rest on evidence.

`scripts/sewout_record.py` makes empty forms and checks filled-in ones. It reads the packets of `scripts/object_sewout.py` and never writes into them. A checksum of every file shows if a packet was changed, and then the script stops.

## Order

| Step | Sample | Question |
|---:|---|---|
| 1 | `counter` | Does the opening stay open? |
| 2 | `leaf` | Is a plain fill flat and closed? |
| 3 | `capital` | Do satin letters keep their width and corners? |
| 4 | `disc` | Does a round fill stay round and flat? |
| 5 | `panel` | Do straight edges and corners of a fill stay sharp? |

A step opens only when the one before it has a complete record without a fault. All other packets stay locked until the five are clean. After that the owner and the operator decide, not the script.

## Steps for the operator

Only a qualified operator sews, on scrap, and watches every stitch. PACKETS is the folder with `index.json`. RECORDS is a folder outside of it.

```powershell
python scripts/sewout_record.py state PACKETS RECORDS
python scripts/sewout_record.py blank PACKETS RECORDS counter
```

1. `blank` makes `RECORDS\counter-1` with `record.json` and `sheet.html`. Print the sheet. It fits one A4 page.
2. Fill in the first two parts **before** the first stitch: operator and qualification, machine, hoop, fabric, stabilizer, needle, thread, speed, and the limits for breaks, gaps, pull and registration. The project has no tested tolerances, so the limits are the operator's own.
3. Take the checksum from the file that goes to the machine, not from the sheet: `Get-FileHash design.dst`.
4. Sew. Take the sample out of the hoop, then measure the finished width and height, the widest gap, the largest shift of an edge and the largest misfit between parts.
5. Photograph front and back with a ruler, at least 800 pixels on the longer side. Put both files beside `record.json`, with their names and checksums in the record.
6. Copy the sheet into `record.json` and run `state` again.

A failed sewing stays as it is. The next try gets a new form, `counter-2`, and says what was done otherwise. Change one thing only.

## What the check refuses

* an empty field, or a word such as "unknown" or "n/a"
* a checksum that does not belong to the machine file of the packet
* a missing, unreadable or very small photograph, one with another checksum, one that was used before, or a picture out of the packet
* a finished size of less than half or more than twice the plan, which usually means cm instead of mm
* a sample that was sewn before the ones ahead of it were clean

## What counts as a fault

The operator writes `fault`, or names another fault, or one measure lies above the limit that was written down. Then every later step is locked.

## What it cannot do

It cannot know whether somebody really sewed, whether the limits were written down first, or whether a photograph shows this sample. The signed sheet and the cloth itself remain the evidence. Five clean samples say something about one machine with one material, not about other machines or designs.

The tests use invented records only. Each one is marked as `test_data`, and the script refuses it as evidence.
