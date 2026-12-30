# Release classes

StitchAI uses three classes. A class needs all of its evidence. Converting every development design is not evidence for a higher class.

| Class | What it means | What it needs |
|---|---|---|
| Engineering preview | Designs and simulations, checked digitally | Tests, decoded machine files, comparison with the picture |
| Private beta | Invited users, documented workflows, supported kinds of designs, qualified machine settings | Everything above, a private host that passed its checks, and sewn samples for each setting that is offered |
| Commercial release | Open to customers | Everything above, an independent evaluation, physical qualification of every offered kind of design, reliable operation, and a documented list of machines |

**Today StitchAI is an engineering preview.** The code for a private beta is ready to be tested on a private host. Two groups of evidence are missing, and no software work can replace them: sewn samples, and checks with live accounts.

## State of the evidence

| Evidence | State | Where |
|---|---|---|
| Unit, engine and Studio tests | Pass | TESTING_STRATEGY.md |
| Older region results unchanged | 142 of 142 files identical | OBJECT_DIGITIZING.md |
| Decoded files follow the makers' documents | Pass, on a model of each controller | MACHINE_CAPABILITY_PROFILES.md |
| Hosted jobs, tenants, storage, cancel, retry, limits | Pass with local PostgreSQL, Redis and private file storage | AUTHORIZATION_POLICY.md, JOB_PROCESSING_SPECIFICATION.md |
| Hosted checks with live Supabase, gateway, backup and alerts | Not done. Needs accounts and a private host | PRIVATE_STAGING_GUIDE.md |
| Container images built and restarted | Not passed. No container engine on this computer. At GitHub the images were built on 2026-12-30, but the worker stopped at its start. The cause is repaired, the rehearsal has to pass next | PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md |
| Independent evaluation | Run once: 5 of 5 converted. Too small and too simple for a claim about customer artwork | OBJECT_EVALUATION_PROTOCOL.md |
| Complex artwork from museums, seen during development | At 100 mm 18 of 20 convert and 14 give experimental files, only 2 with every mark. No strict DST | REAL_WORLD_COMPLEX_ARTWORK_CHALLENGE.md |
| Complex artwork not seen before | Ten pictures, run once. At 100 mm 8 convert and 4 give experimental files, none with every mark. Clearly worse than the pictures used for tuning | RESERVED_ARTWORK_RESULTS.md |
| The same 30 pictures after the latest work, all of them known | At 100 mm 30 convert, 22 give experimental files, 7 more after a person confirms pale parts, only 2 with every mark. No strict DST. All jobs stay within 768 MB. 29 of 30 first jobs stay within 180 s, patchwork needs 188 s. Production of patchwork and peacock also goes over 180 s when the picture has to be read anew. 15 of 30 look doubtful to the visual check | FINAL_ENGINEERING_FREEZE_AND_QUALIFICATION.md |
| Any sewn sample | None | `scripts/object_sewout.py` |
| Controller import and cut behavior on a real machine | None | MACHINE_CAPABILITY_PROFILES.md |
| WORKER INTERRUPTED on the affected computer | Cause not confirmed | WINDOWS_TROUBLESHOOTING.md |

## Scope of a first private beta

The first beta should be narrow. Each line opens only when its last column is done.

| Kind of design | What a user gets | Opens after |
|---|---|---|
| One color without cuts: shapes, letters, simple fills | Strict DST | Groups 1 to 3 of the sew-out packets are clean on the beta machine |
| Several threads | Design, simulation and layers. No machine file | The private host passed its checks |
| Several threads with a machine file | Experimental file for one machine and one jump count | Group 4 is clean, and an operator confirmed every cut and color change |
| Ornamental monograms and fine linework | Design, simulation and proposals. No machine file | Groups 5 and 6 are clean |
| Cloth other than woven cotton | Nothing special is offered | Group 7 gave measured amounts |

These stay outside the beta: AI artwork generation without an approved provider, photographs with shades of one hue, designs larger than the field of the machine, and every experimental profile without an operator record.

A user must see on each result which class it belongs to. The web app shows strict files, experimental files and designs without a machine file as three different things, and asks for a confirmation before an experimental download.

## What blocks a private beta

| Nr | Blocker | Who can clear it | How |
|---:|---|---|---|
| 1 | No file was ever sewn | A qualified operator | Groups 1 to 3 of the sew-out packets on one named machine, with filled records |
| 2 | No private host, no live accounts | The owner | A Linux host behind a gateway, a Supabase project and two test users. Then the steps in PRIVATE_STAGING_GUIDE.md |
| 3 | Containers, hard time limit and memory limit untested | Development, on Linux | Build the images and run the hosted tests there. The largest reference needed 107 seconds of 180 here, and a slower host needs its own measurement |
| 4 | WORKER INTERRUPTED on one computer is unexplained | The owner | Run `diagnose-local.ps1` there. This blocks local installations, not the hosted beta |

## What also blocks a commercial release

| Nr | Blocker | Who can clear it | How |
|---:|---|---|---|
| 5 | No result on real customer artwork that nobody tuned for. The five designs of the first set are small drawings by the project's author. The ten museum pictures of the second set did clearly worse than the pictures used for tuning | The owner supplies a set with rights | A suggested 30 or more pictures from other people, chosen before anyone converts them, and one run under a new freeze |
| 6 | No experimental profile was confirmed on its machine | A qualified operator | Group 4, with every cut and color change checked |
| 7 | Fabric amounts are not calibrated | A qualified operator | Group 7, with measured widths |
| 8 | Rights for the reference pictures are not confirmed | The owner | Written permission, or other artwork |
| 9 | Backup, restore, alerts and support are not rehearsed | Development with the owner | RELEASE_CHECKLIST.md on the private host |

## Moving up

1. Record the commit, the packet hash, the machine, its firmware and the operator for each piece of evidence.
2. A failed sample closes its line again until the cause is found.
3. Only the owner changes the class. The change names the evidence.
