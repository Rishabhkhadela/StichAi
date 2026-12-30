# Final engineering freeze and qualification

2026-12-30. Work under the directive "Final Blocker Resolution and Engineering Freeze", from commit `0711c3c`. **Nothing was sewn, deployed or approved.** The commits up to `2e3d0f9` were pushed to `main` on 2026-12-30 with the owner's permission. See "After the push" for what GitHub found. StitchAI stays an **engineering candidate** until a sewn sample, an independent evaluation and a private host have qualified it.

## The freeze

| | |
|---|---|
| Frozen code | `663afab`. The commits after it change documents only |
| Engine settings | the defaults in that commit: 100 mm test width, coverage at least 95 % per region, at most 2 % of the drawing without thread, 2,000 shapes, 180 s, 768 MB |
| Measures | `source-pixels-5`, `source-semantic-1`, `perceptual-1`, openings `openings-reviewed-1`. None was changed in this round |
| Freeze record | made with `scripts/object_protocol.py freeze` on the final commit, kept in `delivery`. `check` tells later whether anything changed |
| Independent artwork | not opened, not named, not run. UNSEEN_ARTWORK_PROTOCOL.md holds. The run needs the owner's written permission |

## The result in short

| Goal | Result | |
|---|---|---|
| All 30 complex designs convert | 30 | reached |
| As drawn and Professional sew as before | 30 of 30 and 28 of 28 with identical stitches | reached |
| Experimental files | as before: 22 without an answer, 7 more after a person's yes. The stitches are the same, so the count was not made again | reached |
| Production never joins clearly different colors | done, with a test that fails on the old code | reached |
| At most 768 MB | highest value of all runs 728 MB. Peacock fell from 798 to 636 MB | reached |
| Median conversion under 60 s | 64 s on a day when the computer was a little slow. 62 s in the last round | **missed** |
| Every complete job within 180 s | first jobs: 29 of 30. r07 now needs 152 s. **Patchwork needs 188 s as drawn and 194 to 199 s in Production, peacock 188 to 194 s in Production, both with a fresh reading** | **missed** |
| Silver | passes after two answers of a person. No limit was changed and no file was forced | waits for the owner |
| Owner review page, operator package, private host package | made and tested as far as this computer allows | reached in part |
| A private host that works | none | waits for the owner |

## Time and memory

One job at a time on the development computer, nothing else of ours running, picture read anew, everything included: reading, stitches, checks, offers, previews and packing. Before and after each job a small speed test ran.

| Job | Seconds | Processor | Peak | In time |
|---|---|---|---|---|
| r07, first job | 151.9 | 148.3 | 678 MB | yes |
| patchwork, first job | 188.5 | 171.9 | 629 MB | **no** |
| peacock, first job | 174.8 | 158.1 | 576 MB | yes, barely |
| patchwork, Production | 194.5 | 190.3 | 718 MB | **no** |
| peacock, Production | 188.5 | 180.9 | 636 MB | **no** |
| peacock, closer shades | 168.9 | 165.7 | 613 MB | yes |
| silver | 124.2 | 120.9 | 533 MB | yes |
| r09, first job | 144.1 | 141.3 | 607 MB | yes |
| r09, changed version | 74.4 | 73.5 | 631 MB | yes |

All 30 first jobs were timed this way: median job 86 s, median conversion 64 s, highest memory 707 MB. The last line comes from the long run of all designs, when other programs were busy. Two later runs of the two slow jobs with a trial version gave 198.2 and 199.0 s, and 193.7 and 189.6 s. In the last round the same jobs took 182.6 and 174.5 s, and patchwork's first job took 163 s. The computer is not always equally fast, so jobs this close to the limit may pass on one day and fail on another.

**Where the time goes.** In patchwork 113 s of 195 s are the reading, and 45 s the stitches. No single part stands out any more: the work is spread over hundreds of functions, mostly exact geometry. A trial with nine faster parts gave identical files, but saved only 2 % of the processor time for patchwork and 4 % for peacock, measured side by side with the old code. That is too little for a new engine version shortly before a freeze, so **it was not taken**. It is kept outside the repository as a patch.

**What a customer sees.** Production is a changed version of a design that was read before, and the reading is kept. Then patchwork needs about 86 s and peacock about 99 s, measured in the last round. The slow cases are the very first job of a picture like patchwork, with about 1,900 shapes, and Production when the kept reading is gone, for example after an update of the engine. The service then stops the job at 180 s. The reading is saved long before, after about two minutes, so a second try should be quick. This follows from the code and the times above. The stop and the second try were not tested together for these two designs. The service does not repeat a large job by itself after a timeout, so the person has to press Retry.

The limits were not raised, and no check was left out.

## Colors

* **Professional is the recommended choice** in both Studios. It keeps every thread.
* **Production joins only threads that hardly differ.** Two threads with a color distance of 10 or more (CIEDE2000, the limit of the visual check) stay apart. Joining them is an offer of its own, and it says "This is clearly another color".
* In the last round Production lost visible color in r03, r04, r07 and r09. **Now none of these four is doubtful any more.** In r09 the crown stays blue.
* The price: 14,008 cuts instead of 13,929 for all 30 designs. Knotwork and r02 lose their file for the Brother J5 setting in Production and keep Brother J8 and Melco.

**Closer shades.** All of them are proposals, and none is approved. The third value joins only threads that are nearly the same. It appears where such threads exist.

| Closer shades, not approved | Look | Doubtful | Threads | Cuts | Minutes | Peak |
|---|---|---|---|---|---|---|
| r08 (nothing to join) | 0.809 → 0.921 | yes → no | 1 → 3 | 189 → 588 | 58 → 106 | 514 MB |
| spray (nothing to join) | 0.812 → 0.911 | yes → yes | 7 → 9 | 450 → 576 | 79 → 102 | 436 MB |
| r02 | 0.756 → 0.850 → 0.842 | yes → yes → yes | 8 → 10 → 7 | 1244 → 1386 → 1386 | 196 → 214 → 214 | 460 MB |
| cipher (nothing to join) | 0.824 → 0.886 | yes → yes | 1 → 2 | 145 → 391 | 35 → 66 | 323 MB |
| coral | 0.917 → 0.938 → 0.937 | yes → no → no | 3 → 5 → 4 | 1996 → 1977 → 1977 | 266 → 271 → 271 | 476 MB |
| peacock | 0.863 → 0.884 → 0.884 | yes → no → no | 7 → 10 → 9 | 609 → 627 → 627 | 124 → 130 → 130 | 637 MB |
| r10 (nothing to join) | 0.904 → 0.903 | yes → yes | 6 → 6 | 497 → 572 | 90 → 102 | 537 MB |
| towel | 0.865 → 0.843 → 0.843 | yes → yes → yes | 8 → 12 → 11 | 665 → 1151 → 1151 | 120 → 178 → 178 | 500 MB |

r08 gains most. Its two extra threads, and those of spray, are clearly different colors, so nothing can be saved there. In r02 three of ten threads can go for a small loss. Towel and r10 do not get better by the measure, so the first version is enough there. The palette is chosen for each design from its own picture. There is no general rise in the number of threads.

## Silver

2.3 % of the drawing has no thread, and 2 % is the limit. The open parts are dots smaller than one stitch, scratches of the old cloth and a museum stamp that was read as pale artwork. Nothing there can be recovered without inventing detail. A width of 125 mm does not help (2.9 %).

If a person says that the seven pale places are cloth, and that marks below one stitch may stay out, the same rules pass: 1.9 % as drawn with 474 cuts, or 1.7 % as Professional with 538 cuts, each with experimental files for Brother J5, J8 and Melco. Until then silver has no machine file.

## Cuts

"Unavoidable" is a lower limit for this design: parts that lie apart on bare cloth, and color changes, need a cut unless a thread may cross the cloth in sight. "Possibly avoidable" is the rest. It is an upper limit, because many of those ways would show, or would cross a protected opening.

| Design | Cuts as drawn | Production | Unavoidable | Color changes in it | Possibly avoidable | Threads as drawn → Production | Look as drawn → Production, last round → now |
|---|---|---|---|---|---|---|---|
| bluebell | 104 | 81 | 21 | 3 | 60 | 4 → 4 | 0.92 → 0.92, now 0.93 |
| boteh | 175 | 169 | 146 | 0 | 23 | 1 → 1 | 0.95 → 0.94, now 0.94 |
| celtic | 51 | 51 | 39 | 1 | 12 | 2 → 2 | 1.00 → 1.00, now 1.00 |
| cipher | 145 | 125 | 40 | 0 | 85 | 1 → 1 | 0.82 ! → 0.80 !, now 0.80 ! |
| columbine | 431 | 309 | 166 | 7 | 143 | 8 → 8 | 0.95 ! → 0.94 !, now 0.94 ! |
| coral | 1,996 | 1,963 | 1854 | 2 | 109 | 3 → 3 | 0.92 ! → 0.91 !, now 0.91 ! |
| cranes | 127 | 128 | 9 | 0 | 119 | 1 → 1 | 0.94 → 0.93, now 0.93 |
| crown | 1,214 | 877 | 561 | 11 | 316 | 12 → 12 | 0.93 ! → 0.92 !, now 0.93 ! |
| elephant | 539 | 323 | 147 | 7 | 176 | 8 → 8 | 0.95 → 0.94, now 0.95 |
| initial-f | 118 | 83 | 10 | 4 | 73 | 5 → 5 | 0.99 → 0.99, now 0.99 |
| initial-y | 287 | 295 | 165 | 2 | 130 | 3 → 3 | 0.95 → 0.95, now 0.95 |
| knotwork | 649 | 611 | 489 | 6 | 122 | 7 → 7 | 0.97 ! → 0.97 !, now 0.97 ! |
| mandala | 40 | 53 | 33 | 0 | 20 | 1 → 1 | 0.89 ! → 0.89, now 0.89 |
| patchwork | 1,842 | 1,579 | 746 | 8 | 833 | 9 → 9 | 0.88 ! → 0.89 !, now 0.89 ! |
| peacock | 609 | 323 | 81 | 4 | 242 | 7 → 5 | 0.86 ! → 0.86 !, now 0.86 ! |
| pencil | 151 | 150 | 39 | 0 | 111 | 1 → 1 | 0.84 → 0.83, now 0.83 |
| r01 | 669 | 786 | 459 | 0 | 327 | 2 → 1 | 0.92 ! → 0.88 !, now 0.88 ! |
| r02 | 1,244 | 914 | 714 | 6 | 200 | 8 → 7 | 0.76 ! → 0.75 !, now 0.75 ! |
| r03 | 589 | 453 | 220 | 8 | 233 | 12 → 9 | 0.93 → 0.91 !, now 0.92 |
| r04 | 112 | 97 | 85 | 5 | 12 | 6 → 6 | 0.94 → 0.90 !, now 0.94 |
| r05 | 369 | 259 | 118 | 6 | 141 | 8 → 7 | 0.98 → 0.98, now 0.98 |
| r06 | 13 | 13 | 5 | 0 | 8 | 1 → 1 | 0.99 → 0.99, now 0.99 |
| r07 | 928 | 639 | 294 | 7 | 345 | 8 → 8 | 0.94 → 0.92 !, now 0.94 |
| r08 | 189 | 187 | 86 | 0 | 101 | 1 → 1 | 0.81 ! → 0.79 !, now 0.79 ! |
| r09 | 1,387 | 925 | 539 | 9 | 386 | 10 → 10 | 0.93 → 0.92 !, now 0.93 |
| r10 | 497 | 456 | 234 | 5 | 222 | 6 → 6 | 0.90 ! → 0.88 !, now 0.89 ! |
| silver | 477 | 508 | 314 | 0 | 194 | 1 → 1 | 0.92 ! → 0.92 !, now 0.92 ! |
| spray | 450 | 366 | 268 | 5 | 98 | 7 → 6 | 0.81 ! → 0.81 !, now 0.81 ! |
| towel | 665 | 540 | 344 | 6 | 196 | 8 → 7 | 0.86 ! → 0.84 !, now 0.84 ! |
| tulip | 802 | 745 | 504 | 8 | 241 | 9 → 9 | 0.92 → 0.91, now 0.91 |
| **All** | 16,869 | 14,008 | 8,730 | 120 | 5,278 | | |

"!" means doubtful to the visual check, please compare. For coral 1,854 of 1,963 cuts cannot be avoided. The dots stay separate, as they are in the picture. The estimated sewing time of all 30 falls from 2,941 to 2,605 minutes. These are planning figures, not machine measurements.

## The owner's review page

`evidence/complex/freeze/owner_review/index.html` opens in a browser without a network. It asks 203 questions and answers none:

* reference B: the approved version and both candidates, side by side
* a way to the package with 112 disputed openings. There a person judges the picture first, and the answers of the two AI readers are kept apart
* seven designs with pale parts, place by place or together
* eight closer-shade proposals, picture beside the real stitches
* silver with its three possible answers

The answers are saved as a file. `scripts/owner_review.py check` compares it with the page. An answer counts only for exactly the stitches that were shown. Tested in a browser: no picture is missing, saving works, and a changed file is refused. The page is private and is not in Git.

## First sewing test

`evidence/complex/freeze/operator/stitchai-first-five-samples.zip` is meant for a qualified operator: five strict files with one color each (Counter, Leaf, Capital, Disc, Panel), five previews, sizes, checksums, instructions and empty record sheets. No experimental file is inside. SHA-256 begins with `d34ca6db1e017b2c`. **Nothing was sewn, and the sheets are empty.**

## Private host

| Part | Checked here | Still to be checked on a real host |
|---|---|---|
| Containers, start, restart, limits | the files are read and tested as text. The rehearsal passed on real Docker at GitHub with `933ddb3` | the same on the owner's own host, with real keys. See "After the push" |
| PostgreSQL, Redis, jobs, cancel, retry, separated customers | hosted tests with real local services | under Linux, with the memory and time limits of the containers |
| Encrypted connections | verified connections to PostgreSQL 17 and Memurai. Plain connections, wrong names and unknown authorities are refused | the HTTPS entrance |
| Backup and restore | database and stored files saved, checked and put back in a test | a rehearsal with the real storage |
| Supabase sign-in and private storage | with local stand-ins | everything. No account was used |

`bash infrastructure/private/rehearsal.sh` checks most of the last column by itself, with throwaway values. **There is no working private environment, and none is claimed.**

## GitHub and security

* `main` and the branch are at `0711c3c`. The last two check runs, 52480215758 and 52483331349, succeeded. The two commits of this round and the documents are local only.
* Pillow: on 2026-12-30 the advisory GHSA-rr9w-vmjp-9cg9 still names no fixed version, and 13.0.0 is the newest release. The reasons in SECURITY_REVIEW.md still hold, so the approved exception stays.
* No private picture, key, account file, evidence archive or decision of the owner is tracked. `detect-secrets` 1.5.0 ran on all tracked files, this report included: 430 places in 51 files, all of them in the reviewed list.

## Tests of the frozen code

| Test | Result |
|---|---|
| Software tests | 1,349 passed, none failed. The 70 skipped ones are hosted tests, which run separately |
| Hosted tests with local PostgreSQL 17 and Redis | 98 passed |
| Studio tests | 105 passed. Types, lint and build are clean |
| Browser tests | 4 passed, on a new build in a copy of the code |
| Historical machine files | 142 of 142 identical |
| Earlier object designs and approved references | 31 of 31 with identical stitches |
| 30 complex designs | 30 converted. As drawn and Professional identical to the last round. Production identical in 16, and changed in the 14 where the new color rule applies |

## What only the owner can clear

1. **A first sewn sample**, by a qualified operator, with the package above.
2. **Reference B:** approved version, candidate 1 or candidate 2. The software recommends candidate 2. The approved version is unchanged.
3. **112 openings**, judged by a person.
4. **Seven pale designs:** tulip, cipher, elephant, pencil, spray, r01, r04.
5. **Closer shades**, first r08, spray and r02.
6. **Silver:** one of three answers.
7. **Unseen artwork** from a person outside the development, and the permission for one run.
8. **A private Linux host** with Docker, a Supabase project, a name for HTTPS and two test users.
9. **The T4 notebook** on a real T4. It was never run.
10. **Permission to push** the commits of this round.

What stays open for the software: patchwork, with a fresh reading, and peacock in Production with one, need more than 180 s on this computer. A person then has to press Retry. A first private test should leave out pictures with more than about 1,500 shapes, or measure them on its own host first.

## Where everything is

| What | Where |
|---|---|
| The 30 designs of the freeze | `evidence/complex/final30` |
| Times, silver, review page, operator package | `evidence/complex/freeze` |
| Source, commits, evidence and checksums | `delivery` |

## After the push

GitHub checked `2e3d0f9` on Linux and both checks failed. The stitches and the engine are not concerned, so the freeze at `663afab` stands.

| Check | What failed | Cause | Repair |
|---|---|---|---|
| Rehearsal on Docker | the worker stopped at its start | `packaging` was missing in the locked list. Celery needs it to reach Redis. The test tools bring it along, which hid the gap, and `pip check` does not see it | version 26.3 added, and a test that starts the services with the locked packages alone |
| Software tests | 1 of 1,416: the backup test | the test expected every stored file of a shared database in its own folder. The backup itself was right | the test now counts its own files, and the files that other tests left behind as missing |

A trial of the rehearsal's checks on Windows, with TLS and production settings, found one more fault before it could show: the list of addresses that must refuse a visitor was empty, so that check would have stopped the rehearsal. It is repaired. In that trial the service started, all three listed addresses refused a visitor without a sign-in, and it recovered after Redis was stopped.

The repairs are in `933ddb3`, pushed with the owner's permission. **Both checks passed there on 2026-12-30** (runs 52700941790 and 52700941952). The rehearsal took 3 minutes 19 seconds on Docker: start and health of all services, migration, memory limits, no root, refused plain connections, HTTPS, addresses closed without a sign-in, a restored dump, a killed worker, a lost Redis. It uses invented keys. So a real sign-in, the real file storage and a finished job in the containers are still untested, and there is still no private environment.
