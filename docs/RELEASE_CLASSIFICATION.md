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
| Container images built and restarted | Not done here. No container engine on this computer | RELEASE_CHECKLIST.md |
| Independent evaluation | Prepared. Needs the owner's written permission | OBJECT_EVALUATION_PROTOCOL.md |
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

## Moving up

1. Record the commit, the packet hash, the machine, its firmware and the operator for each piece of evidence.
2. A failed sample closes its line again until the cause is found.
3. Only the owner changes the class. The change names the evidence.
