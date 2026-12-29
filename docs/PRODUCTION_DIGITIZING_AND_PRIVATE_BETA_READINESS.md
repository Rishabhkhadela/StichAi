# Production digitizing and private beta readiness

2026-12-29. Work under the directive "Production-Grade Digitizing, Perceptual Fidelity and Private Beta Readiness", from commit `a99ea02`. **Nothing was sewn or deployed, no change of artwork was approved, and no artwork was published.** The owner approved the push to `main` on 2026-12-29, after this work was finished. The branch `feat/object-graph-digitizing` appeared on GitHub on 2026-12-28 at 15:23, up to `1aea083`. That push was not made by this work; it looks like VS Code's publish button.

These are development results on 30 known pictures at 100 mm. They say nothing about new artwork.

## The result in short

| Goal | Result | |
|---|---|---|
| Native designs, 30 of 30 | 30 | reached |
| Experimental DST without an answer, as drawn, at least 22 | 22 | reached |
| The same after a person confirms pale parts, at least 29 | 29 | reached |
| All documented visual faults flagged | 8 of 8 | reached |
| Openings kept, judged by two AI readers, at least 95 % | 616 of 645 (95.5 %) | reached |
| Openings judged by a person | 0 of 112 places | waits for a person |
| Better coverage of silver | unchanged, 2.3 % without thread | **missed** |
| Fewer cuts, Production | 16,711 → 13,929 (17 % fewer) | reached in part |
| 30 % fewer on the six most fragmented designs | 8,524 → 6,858 (20 % fewer) | **missed** |
| Median conversion under 60 s | 62 s | **missed** |
| Every complete job, new reading, at most 180 s | 29 of 30. Over it: r07 191 s | **missed** |
| At most 768 MB | highest 798 MB (peacock, Production) | **missed** |
| Changed versions much faster | median 45 s with a kept reading, 88 s for a first job | reached |
| Invalid movements, shape or hoop violations in 79 Production files | 0 | reached |

The evaluation counts a design as "file without an answer" when everything that thread can sew at this size is sewn, and names the tiny marks that were left out. The Studio is stricter: as long as one mark is left out, there is no machine file until a person has accepted it. So "22 without an answer" is a figure of the engine, not of the customer's first click. Production drops loose specks only as an offer that the person confirms.

For the new Production versions: 16 give files directly, 13 after a person's yes, 1 none (silver). Every design offers the same machine settings as in the last round. In these versions 621 of 645 openings are kept, judged by the two AI readers.

## Faults found by the final run

The run through the real customer job found three faults. All are fixed. The first two were in the new cut-saving step and have tests that fail on the old code.

1. **Peacock's Production version stopped with an error.** A line ended outside every filled area. The cut is kept there now.
2. **Nine Production versions looked complete, but no machine file could be written.** A hidden way took a few tiny parts just below the 95 % coverage that every machine file must have. The limit was not changed. The engine now applies the same rule when it chooses a way, and keeps the cut.

3. **The visual check was slow on large designs.** Reference B at 212.5 mm took 170 s instead of 112 s. On the same design the check now takes 16 s of processor time instead of more than 36 s, and all its values for 60 stored designs are the same.

The first attempt of the Production versions is kept in `evidence/complex/production_study/before_repair`.

## What the eye sees

The older measures ask whether cloth is covered and whether a thread is wrong. They passed r02 although its star had lost most of its colors. A second, separate check, `perceptual-1`, now compares the picture with the **finished stitches**, at several scales and without any AI. It looks for lost colors, merged colors, wrong patches, lost lines, lost small accents, lost shading and lost contrast. It never changes a design and never approves one. A doubtful design says so in the Studio, with the places marked and picture, objects and stitches side by side.

* All eight known visual faults are flagged: r02, towel, peacock, r10, spray, cipher, r08 and coral.
* 15 of the 30 designs are doubtful. 15 are not. These are the known pictures, so this does not show how well the check works on new artwork.
* The check separates detail that is too small for thread from detail that was large enough and still got lost.
* The approved reference B is doubtful too (likeness 0.745). It stays as approved.

**Closer shades.** Most lost colors come from joining similar shades into one thread. The Studio now offers a second reading that keeps light and dark shades apart. It is a visible change with more thread stops, so it is a new version that a person has to approve.

Doubtful as drawn: cipher, columbine, coral, crown, knotwork, mandala, patchwork, peacock, r01, r02, r08, r10, silver, spray, towel. **In 4 more designs Production loses visible color** (r03, r04, r07, r09), because it offers to join threads that look alike. In r09 the blue crown turns mauve, and in r07 blue-gray leaves turn almost black. The Studio warns, and the person decides. Where color matters, the version as drawn or Professional is the better choice.

| Closer shades, not approved | Look | Doubtful | Threads | Cuts | Job |
|---|---|---|---|---|---|
| cipher | 0.82 → 0.89 | yes → yes | 1 → 2 | 145 → 391 | 50 s, 339 MB |
| coral | 0.92 → 0.94 | yes → no | 3 → 5 | 1,996 → 1,977 | 90 s, 485 MB |
| peacock | 0.86 → 0.88 | yes → no | 7 → 10 | 609 → 627 | 164 s, 792 MB |
| r02 | 0.76 → 0.85 | yes → yes | 8 → 10 | 1,244 → 1,386 | 121 s, 457 MB |
| r08 | 0.81 → 0.92 | yes → no | 1 → 3 | 189 → 588 | 88 s, 549 MB |
| r10 | 0.90 → 0.90 | yes → yes | 6 → 6 | 497 → 572 | 121 s, 537 MB |
| spray | 0.81 → 0.91 | yes → yes | 7 → 9 | 450 → 576 | 91 s, 467 MB |
| towel | 0.86 → 0.84 | yes → yes | 8 → 12 | 665 → 1,151 | 113 s, 500 MB |

Patchwork with closer shades was refused: it goes over the resource limit, and the limit was not raised.

## Fewer cuts

"Production" may now hide a thread way below thread that is sewn later, instead of cutting. A way is used only if later stitches of a similar or darker color really cover it. Bare cloth and protected openings are never crossed. After that, the finished stitches are painted again, and a way that would show goes back to a cut.

**30 % fewer cuts is impossible for some designs.** Coral consists of 1,998 parts, and 1,718 of them are separate dots on bare cloth. At least 1,848 cuts are needed without visible thread between them. Lower limits for the others: r09 591, patchwork 860, r02 793, crown 624, r07 303, knotwork 511.

The minutes are planning figures, not machine measurements: 800 stitches a minute, 7 s for a cut, 9 s for a thread change, 600 jumps a minute.

| Most fragmented | As drawn | Production, last round | Production now | Fewer | Lower limit |
|---|---|---|---|---|---|
| coral | 1,996 | 1,998 | 1,960 | 2 % | 1,848 |
| patchwork | 1,842 | 1,859 | 1,579 | 15 % | 860 |
| r09 | 1,387 | 1,374 | 927 | 33 % | 591 |
| r02 | 1,244 | 1,178 | 915 | 22 % | 793 |
| crown | 1,214 | 1,213 | 846 | 30 % | 624 |
| r07 | 928 | 902 | 631 | 30 % | 303 |

| 30 designs together | As drawn | Production now |
|---|---|---|
| Cuts | 16,869 | 13,929 |
| Estimated sewing minutes | 2,941 | 2,592 |
| Stitches | 740,647 | 743,132 |
| Jumps | 16,899 | 13,959 |
| Needle-up way, m | 89 | 78 |
| Thread way, m | 1,175 | 1,165 |
| Thread changes | 130 | 102 |

## Kept readings

Reading a picture is the slow part of a job, and every changed version used to read it again. Now a finished reading is kept.

| Question | Answer |
|---|---|
| When is it found again? | Only for the same owner, picture, settings, schema, engine code and library versions. All of it is hashed, and the entry repeats it in full |
| After an edit? | The reading holds the state before any edit. Edits, thread order, machine files and previews are made anew each time |
| Between customers? | Each workspace has its own folder. A reading of another workspace is never found (tested) |
| Damaged or half-written? | It counts as missing. Entries appear complete or not at all |
| How long and how much? | Hosted 1 day, on one computer 7 days, 512 MB. Both can be set for the hosted service |
| Same result? | Six of six designs gave the same native file with a new and with a kept reading. A test compares runs without the memory, with an empty one and with a filled one |

A new engine version makes all old readings invalid. The first job after an update is therefore slow again.

## Time and memory

One job at a time on the development computer, with other programs open. Waiting in the queue is not included. "First job" reads the picture anew. "Changed version" is Production with a kept reading. The engine changed slightly after some of these runs, and 14 Production versions were made again; their times with a kept reading are from the run before. The times were taken before the visual check was made faster, so they are a little too high. The median conversion in the first table is the time until the stitches are ready, without the checks, the export and the previews that follow.

| Design | First job | Changed version | Most memory |
|---|---|---|---|
| bluebell | 37 s | 27 s | 351 MB |
| boteh | 73 s | 36 s | 520 MB |
| celtic | 39 s | 18 s | 476 MB |
| cipher | 51 s | 22 s | 321 MB |
| columbine | 88 s | 46 s | 562 MB |
| coral | 113 s | 85 s | 425 MB |
| cranes | 74 s | 44 s | 413 MB |
| crown | 132 s | 89 s | 706 MB |
| elephant | 145 s | 35 s | 662 MB |
| initial-f | 61 s | 36 s | 553 MB |
| initial-y | 74 s | 37 s | 567 MB |
| knotwork | 75 s | 40 s | 497 MB |
| mandala | 70 s | 38 s | 443 MB |
| patchwork | 163 s | 86 s | 721 MB |
| peacock | 160 s | 99 s | 798 MB |
| pencil | 71 s | 34 s | 411 MB |
| r01 | 73 s | 32 s | 455 MB |
| r02 | 105 s | 65 s | 427 MB |
| r03 | 91 s | 59 s | 459 MB |
| r04 | 81 s | 76 s | 486 MB |
| r05 | 108 s | 78 s | 738 MB |
| r06 | 67 s | 33 s | 375 MB |
| r07 | 191 s | 100 s | 728 MB |
| r08 | 88 s | 105 s | 535 MB |
| r09 | 177 s | 177 s | 687 MB |
| r10 | 136 s | 70 s | 581 MB |
| silver | 139 s | 40 s | 533 MB |
| spray | 76 s | 36 s | 444 MB |
| towel | 100 s | 67 s | 478 MB |
| tulip | 124 s | 72 s | 704 MB |

## Every design

| Design | Cuts as drawn | Production, last round | Production now | Minutes as drawn → now | Look as drawn → Production | Files of the Production version |
|---|---|---|---|---|---|---|
| bluebell | 104 | 100 | 85 | 24 → 21 | 0.92 → 0.92 | J5 Melco J8 |
| boteh | 175 | 169 | 169 | 36 → 36 | 0.95 → 0.94 | J5 Melco J8 |
| celtic | 51 | 51 | 51 | 33 → 33 | 1.00 → 1.00 | J5 Melco J8 |
| cipher | 145 | 125 | 125 | 35 → 33 | 0.82 ! → 0.80 ! | J5 Melco J8, after a yes |
| columbine | 431 | 404 | 311 | 89 → 74 | 0.95 ! → 0.94 ! | Melco J8, after a yes |
| coral | 1,996 | 1,998 | 1,960 | 266 → 261 | 0.92 ! → 0.91 ! | J5 Melco J8, after a yes |
| cranes | 127 | 128 | 128 | 39 → 38 | 0.94 → 0.93 | J5 Melco J8 |
| crown | 1,214 | 1,213 | 846 | 188 → 145 | 0.93 ! → 0.92 ! | J5 Melco J8 |
| elephant | 539 | 451 | 316 | 86 → 60 | 0.95 → 0.94 | J5 Melco J8, after a yes |
| initial-f | 118 | 118 | 83 | 48 → 44 | 0.99 → 0.99 | Melco J8 |
| initial-y | 287 | 303 | 295 | 68 → 68 | 0.95 → 0.95 | Melco J8 |
| knotwork | 649 | 654 | 609 | 109 → 104 | 0.97 ! → 0.97 ! | J5 Melco J8 |
| mandala | 40 | 53 | 53 | 15 → 16 | 0.89 ! → 0.89 | J5 Melco J8 |
| patchwork | 1,842 | 1,859 | 1,579 | 278 → 248 | 0.88 ! → 0.89 ! | J5 Melco J8, after a yes |
| peacock | 609 | 580 | 323 | 124 → 91 | 0.86 ! → 0.86 ! | J5 Melco J8 |
| pencil | 151 | 150 | 150 | 30 → 30 | 0.84 → 0.83 | J5 Melco J8, after a yes |
| r01 | 669 | 795 | 786 | 91 → 105 | 0.92 ! → 0.88 ! | J5 Melco J8, after a yes |
| r02 | 1,244 | 1,178 | 915 | 196 → 157 | 0.76 ! → 0.75 ! | J5 Melco J8 |
| r03 | 589 | 572 | 450 | 91 → 74 | 0.93 → 0.91 ! | Melco J8, after a yes |
| r04 | 112 | 115 | 94 | 31 → 28 | 0.94 → 0.90 ! | J5 Melco J8, after a yes |
| r05 | 369 | 357 | 256 | 88 → 74 | 0.98 → 0.98 | Melco J8 |
| r06 | 13 | 13 | 13 | 16 → 16 | 0.99 → 0.99 | J5 Melco J8 |
| r07 | 928 | 902 | 631 | 185 → 150 | 0.94 → 0.92 ! | J5 Melco J8, after a yes |
| r08 | 189 | 187 | 187 | 58 → 57 | 0.81 ! → 0.79 ! | J5 Melco J8 |
| r09 | 1,387 | 1,374 | 927 | 217 → 164 | 0.93 → 0.92 ! | J5 Melco J8, after a yes |
| r10 | 497 | 494 | 433 | 90 → 82 | 0.90 ! → 0.88 ! | J5 Melco J8 |
| silver | 477 | 508 | 508 | 82 → 86 | 0.92 ! → 0.92 ! | – |
| spray | 450 | 428 | 361 | 79 → 68 | 0.81 ! → 0.81 ! | Melco J8, after a yes |
| towel | 665 | 655 | 540 | 120 → 105 | 0.86 ! → 0.84 ! | J5 Melco J8 |
| tulip | 802 | 777 | 745 | 132 → 125 | 0.92 → 0.91 | Melco, after a yes |

"!" means doubtful, please compare. All files are experimental. Strict DST stays blocked for all 30, because every design needs cuts.

## Corrections in the Studio

The web Studio has a desk for corrections: draw a missing line, extend a line, join two ends, move an outline, protect an opening, add an area, name a disputed place as artwork or cloth, bring back a lost color, choose thread and stitches. It has zoom, undo and redo. Saving makes a new version with **new stitches and all checks**. The old version stays as it was.

A browser test does this with real services: it draws a line, takes back a point, undoes and redoes, protects an opening, saves, and compares both versions. In the new version the line is sewn and the opening is free. Pictures: `evidence/complex/production_study/studio`, `corrections-drawn.png`, `corrections-sewn.png` and `corrections-before.png`.

The Studio for one computer has only a part of these tools.

## Sizes

The size table now has four classes: supported, estimated and to be checked, not supported, and possible only after an approved simplification. An estimate is never shown as a test. Compared with 150 real runs, all 5 refused sizes were announced. One size was announced as refused but works (coral at 125 mm, 1,814 parts). Peacock at 200 mm needs 783 MB, and the estimate did not see that. A setting for the smallest part to be sewn is still missing in the Studio.

## Reference B

Candidate 2, with three connected pieces of line, is the recommendation. **The approved version is unchanged and still the valid one.** Candidate 2 has 9,709 stitches (9,659 now) and 62 cuts (59 now), the same thread order, and files for the J8 and the Melco setting. J5 stays blocked, as for the approved version. Close-ups of both crossings: `evidence/complex/production_private/reference_b`. Private, not for publishing.

## Openings

Two AI readers judged the openings, not a person. A package for a person is ready in `evidence/complex/production_private/opening_review_package`: 112 places with 336 pictures. The person first judges the picture alone and only then sees the stitches and the AI answers. Results of people and of AI are kept apart and never mixed.

## Security

[SECURITY_REVIEW.md](SECURITY_REVIEW.md) has the details.

* **Pillow 13.0.0** has one open warning (GHSA-rr9w-vmjp-9cg9, CVE-2026-137940). No fixed version was named. StitchAI does not use the faulty function, and a test keeps it so. With the owner's approval of 2026-12-29 GitHub's package check skips this one advisory, and no other. See SECURITY_REVIEW.md.
* **Secret scan:** 737 findings outside the reviewed list were checked. None is a real credential. They are checksums, revisions, names and test addresses. On 2026-12-29 the tool itself ran too. It found 117 places outside the list, all of them public checksums or made-up test values, and they were added to the list.

## Private hosting

| Part | Tested here | Still open |
|---|---|---|
| PostgreSQL 17, all migrations up, down and up | yes, throwaway databases | the hosted database, TLS |
| Backup and restore of database and files, machine file equal afterwards | yes | a real bucket, a real recovery window |
| Redis, workers, fair order, cancel, retry | yes | several containers |
| Separation of customers, expired sign-ins, private downloads | yes, with a test issuer | a real Supabase project |
| Memory and processor limits | planning only | hard limits on Linux |
| Containers | **no**, Docker is not installed here | build and start |
| HTTPS and the private entrance | **no** | certificate, gateway |

**Nothing was deployed.** The steps are in [PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md](PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md).

## AI, first samples and new artwork

* **AI:** the engine needs none. `notebooks/FOREGROUND_T4.ipynb` has not run on a T4. Steps: [FOREGROUND_T4_KAGGLE.md](FOREGROUND_T4_KAGGLE.md).
* **Sewing: blocked.** The first five single-color packets are ready in this order: Counter, Leaf, Capital lettering, Disc, Panel. They need a qualified operator, see [SEWOUT_RECORDS.md](SEWOUT_RECORDS.md). The Brother and Melco profiles stay experimental and apart.
* **New independent artwork:** not opened. [UNSEEN_ARTWORK_PROTOCOL.md](UNSEEN_ARTWORK_PROTOCOL.md) waits for the owner.

## Regressions

The last repairs touch only the hidden ways of Production and the speed of the visual check. After them, the historical files, the earlier designs, the references, the software tests, the hosted tests and the browser tests ran once more in full, and 14 Production versions were made again. The 30 designs as drawn and the Studio tests ran before these repairs.

| Check | Result |
|---|---|
| Historical files | 142 of 142 byte-identical |
| 26 earlier object designs | Stitches and machine files identical. New are only the picture of the visual check, its entries in `review.json` and the notes of the checks. Before and after the last repair, every file is the same |
| References A, B and C, also A at 193 mm and B at 212.5 mm | The same: stitches and machine files identical |
| 30 complex designs as drawn, and 28 of 28 Professional versions | The same stitches as in the last round |
| Software tests | 1,333 passed, none failed. 70 were skipped, nearly all of them need the hosted services |
| Hosted tests with real workers | 98 passed, on private PostgreSQL and Redis |
| Studio tests | 105 passed, type check, lint and build clean. The web code did not change after that run |
| Browser tests | 4 passed, one of them new, for the corrections. The last run used a copy with other port numbers, because another program held port 8000 |

## What stays open

1. **A first sewn sample** by a qualified operator. Everything above is digital.
2. **Time:** r07 needs 191 s for a first job. The service would stop it after 180 s. Two later tries, while other programs kept the computer busy, took 239 s and 275 s. The processor time of the calmest run was 159 s, so a quiet computer may finish in time, but this was not shown. Patchwork in Production takes 183 s when its picture has to be read anew, for example after an update, and 86 s otherwise.
3. **Memory:** peacock needs 798 MB, a little over 768 MB.
4. **Silver** still leaves 2.3 % of the drawn area without thread, and gives no file before a person has answered its places.
5. **Seven pale designs** wait for a person's confirmation: tulip, cipher, elephant, pencil, spray, r01, r04. They were not confirmed automatically.
6. **Answers of the owner:** reference B, the opening package, the closer shades, the unseen artwork, the T4 notebook.
7. **A private Linux host** with containers, Supabase and HTTPS. None of that could be tried here.
8. **GitHub's checks** were red for `1aea083`. The local restore test failed there, because GitHub's computers now bring the tools of PostgreSQL 18 while the server is version 16. The same fault was shown here with the tools of 17 and a server of 14 (`unrecognized configuration parameter "transaction_timeout"`). The check now uses the tools of the server's own version, and the deployment checklist says the same for real backups.

## Commits

All of them go to `main` with the push the owner approved on 2026-12-29.

* `561b533` Read a pale field without a drawing as artwork, not as an empty card
* `5cefec7` Check what the eye sees, hide thread ways, keep readings, draw corrections
* `5bc3238` Offer the closer reading, keep readings per workspace, explain refused edits
* `a5ed0f1` Studio: compare picture, objects and stitches, and correct the artwork by hand
* `634a24b` Prepare the openings for a person: first look, then stitches and AI answers
* `d23f48b` Studio: answer places that look alike together and see each one enlarged
* `f4d556d` Read, check and search large designs faster and in less memory, with equal results
* `572d49a` Prove backup, restore and migrations locally, and review the security findings
* `69dca26` Browser test: draw a missing line and an opening, and sew both
* `bb0278c` Document the local restore test and the kept readings
* `1732977` Task list: visual check, correction tools and size limits are done
* `1aea083` Keep the cut when a line ends outside every covering shape
* `3d1f1e1` Refuse a hidden way that would leave a tiny object below the machine file's coverage
* `49e994c` Make the visual check fast on large designs, with equal results
* `a735229` Visual check: keep the quick way exact for any lightness
* `1e0486c` Report: production digitizing and private beta readiness
* `6730c4e` Report: say what is on GitHub

## Where everything is

| What | Where |
|---|---|
| Picture and versions side by side | `evidence/complex/production/index.html` |
| Every job with times, cuts, look and native file | `evidence/complex/production` |
| Correction desk, browser pictures | `evidence/complex/production_study/studio` |
| Opening package and reference B, private | `evidence/complex/production_private` |
| Source, commits and evidence as archives | `delivery` |
