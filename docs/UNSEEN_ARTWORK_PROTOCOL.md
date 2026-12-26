# Protocol for unseen customer artwork

Written on 2026-12-25 and extended on 2026-12-26, before any such picture exists here. The 30 pictures of the complex artwork challenge have all been seen during development. They say nothing about new artwork, and neither does any later figure about them. The next claim needs a new set under these rules.

## Who does what

| Person | Does | Does not |
|---|---|---|
| Collector, named by the owner, outside the development of the engine | Chooses the pictures, confirms the rights, seals the set, keeps the files | Show pictures, names or impressions to a developer or to an AI assistant that works on the engine |
| Developer | Freezes the engine, runs the set once, reports everything | Ask what is in the set. Open, convert or preview a picture before the run |
| Two readers, not involved in the engine | Label points as artwork, cloth, surroundings or unclear | See a result before their labels are final |
| Owner | Gives the permission for one run in writing | |

## The set

* About 30 pictures, 28 to 32, at least three of each kind: clean vector artwork, high-resolution flat illustration, hand-drawn sketch, traditional decorative embroidery artwork, ornamental lettering, photograph of existing embroidery, low-resolution or noisy artwork.
* Real customer requests or artwork of the same sort, chosen for what customers send, not for what might work.
* The pictures as they arrive. No cropping, no enlargement, no cleaning.
* Confirmed rights for each picture, with a name and a date.
* None of the pictures, nor a version of one, was used here before. The script finds only exact copies of artwork that the repository names. Anything else is up to the collector.
* At least eight of each level. The collector judges by eye, before any conversion. In doubt the higher level counts:

| Level | What the picture shows |
|---|---|
| `simple` | At most 4 colors and about 15 separate parts, no shading |
| `medium` | Everything between the other two |
| `complex` | More than about 10 colors or 100 parts, or shading, cloth texture or overlapping parts over most of it |

* A width in mm that a customer would really want, 30 to 400. At least five are wanted at most 75 mm wide, such as on a cap or a chest, and at least five more than 125 mm wide, such as on a bag, a cushion or a back.

The numbers in the table are a rule for sorting. They do not say what the engine can do.

The collector sorts the pictures into folders by kind. The folders are named `vector`, `flat`, `sketch`, `traditional`, `lettering`, `photograph` and `low`. RIGHTS.json has one entry for every picture:

```json
{"vector/rose.png": {"confirmed_by": "...", "date": "2027-01-15", "level": "medium", "wanted_mm": 80}}
```

`ready` tells the collector what is missing. `seal` works only when nothing is missing:

```powershell
python scripts/unseen_set.py ready PICTURES RIGHTS.json
python scripts/unseen_set.py seal PICTURES RIGHTS.json MANIFEST.json
```

Only the printed SHA-256 of the manifest goes to the developers. What `ready` prints names files, so it stays with the collector. `check` shows later that nothing changed.

## The run

1. Development stops. Everything is committed, and all tests pass.
2. `python scripts/object_protocol.py freeze RECORD.json` records the commit, the hash of the code and the library versions. It refuses while a tracked file has open changes. So the commit also fixes this page, every setting, the limits and the scripts that measure and count.
3. The owner writes the permission for this commit and this manifest:

```json
{"owner": "...", "date": "...", "commit": "...", "manifest_sha256": "...", "allow": "one run"}
```

4. The set runs once, at 50, 100, 150 and 200 mm, with nothing else running on the computer:

```powershell
python scripts/complex_challenge.py reserved RECORD.json PERMISSION.json MANIFEST.json OUTPUT
python scripts/complex_summary.py OUTPUT
python scripts/unseen_set.py groups MANIFEST.json OUTPUT
```

5. A run that the computer itself cuts off, for example by a shortage of memory, may start again only with the owner's word. The report names each such start.

Nothing in the engine, its limits or its measures changes between two pictures. Without the written permission the run does not start, and nobody opens the set before it.

## What is measured

* `source-pixels-5` and `source-semantic-1`, exactly as they are at the freeze. Both are reported, and a design that needs a confirmation counts as **not** exported.
* What counts as artwork is also checked against the labels of the two readers, with `foreground_study.py points` and `score`. The points are drawn after the run. The readers see numbered points in the original picture and nothing else.
* Results for each kind of artwork stand on their own, and so do those for each level and size. An average over all kinds hides the weak ones. With three to ten pictures in a group, one picture moves a share by 10 to 33 points, so the report gives counts and no percentages for groups.
* Every picture runs at all four sizes. The size nearest to the wanted one is its main size, and the groups count that one. A good result at another size does not repair it. A wish above 200 mm is judged at 200 mm, and the report says so.
* Refusals, crashes, timeouts and blocked files count in every denominator.

The targets are those of the development set: 95 % complete native designs, 90 % with an experimental file, at least 98 % of the drawn area with thread, at most 2 % in a wrong color, 95 % of the openings kept, 180 s at most. They are not adjusted afterwards.

## Afterwards

The report appears before any repair begins. From then on the set counts as development, and the next claim needs another one. A good result here is a digital result. Only sewn samples can show the quality on cloth.
