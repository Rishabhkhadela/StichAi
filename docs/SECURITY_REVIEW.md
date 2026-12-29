# Security review of 2026-12-28

Scope: the Pillow warning and the findings of the secret scan that stop the GitHub checks. No history was changed. On 2026-12-29 the owner approved the one exception and the run of the scan tool that are described below.

## The Pillow warning

| | |
|---|---|
| Package | `pillow==13.0.0`, in `services/api/runtime.lock` and `services/local/runtime.lock` |
| Advisory | [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), CVE-2026-137940, published on 2026-12-21 |
| Severity | Moderate, CVSS 4.0 score 5.7, availability only |
| Affected | Every version up to and including 13.0.0, which was the newest one on PyPI |
| Fixed version | None is named |
| Fault | `ImageMath` divides the smallest 32-bit number by -1. The processor stops the program |
| Needed for it | A program that runs `ImageMath` division or modulo with -1 on the pixels of a crafted 32-bit picture, for example a TIFF |

**StitchAI does not reach this code.** This was read in the source, not assumed:

* No file of the engine, the services or the scripts imports or calls `ImageMath`.
* An upload must begin and end like a PNG or a JPEG, and `Image.open` gets `formats=["PNG", "JPEG"]`. A TIFF is refused before a decoder sees it.
* The engine turns every picture into 8-bit RGB or RGBA first.
* Even a crash would end one worker process. Each customer job has its own, and the dispatcher records the lost attempt.

`tests/test_security_review.py` keeps the first two points true.

**What can be done**

1. Move to the fixed release on the day it exists. The lock files, `pip-audit` and the hashes of the libraries in kept readings then change together, and the byte comparison of the historical files has to run again.
2. Until then the package check on GitHub skips this one advisory by its number, `--ignore-vuln GHSA-rr9w-vmjp-9cg9` in `.github/workflows/backend.yml`. The owner approved that on 2026-12-29 for the reasons above. On that day PyPI still named no fixed version, and none of the other 45 locked packages had a warning. Every other advisory still stops the check. The exception goes away with the fixed release.
3. An older Pillow is no way out. All of them are affected.

## The secret scan

The scan on GitHub (`detect-secrets` 1.5.0) compares the committed files with a list of reviewed findings, `infrastructure/secret-fingerprints.json`. Data files that were added since the list was made contain new checksums, so the scan stops.

The first review, on 2026-12-28, was made without the tool and used its published limits instead: quoted hexadecimal text above 3.0 bits per character, quoted base64 text above 4.5 bits, names such as password, secret or token with a quoted value, and fixed patterns for the keys of common providers. It was stricter than the tool, which leaves out lock files. The run of the tool itself is described at the end of this section.

Result: 1,013 committed files, 1,064 findings, 327 of them in the reviewed list, 737 not, in 35 files. Each of the 737 was put into a class by its place and name.

| Finding | Number | Files | What it is |
|---|---|---|---|
| `integrity` in lock files | 607 | 2 | Checksums of npm packages, public |
| 64 hexadecimal digits | 111 | 22 | SHA-256 of pictures, results, model files and archives |
| 40 hexadecimal digits | 7 | 6 | Public revisions of models and commits |
| 16 hexadecimal digits | 1 | 1 | The first bytes of every PNG file, `image.py` |
| Names with "token" or "password" | 7 | 3 | The npm packages `css-tokenizer` and `js-tokens`, the HTML value `new-password`, the word `bearer` |
| Address with a password | 4 | 3 | Test databases, see below |
| Key of a provider, private key, signed token | 0 | 0 | |

The addresses with a password:

* `.github/workflows/backend.yml` line 19: the throwaway PostgreSQL of the check itself, on `localhost` of the runner. It exists for the minutes of one run.
* `tests/test_backend.py` line 328: an address that cannot exist, port 1, to test a refusal.
* `tests/test_release_tools.py` lines 18 and 19: made-up addresses on `localhost`, which the test expects to be blanked out.

**No real credential was found, so nothing has to be rotated.** Key files, `.env` files and account files were never committed in any branch. The four committed `*.env.example` files hold empty or local values.

**The run of the tool, 2026-12-29.** `detect-secrets` 1.5.0 ran on the committed files in an environment of its own, without asking any provider online. It found 429 places. 312 were in the reviewed list, 117 were not, in 27 files:

| Finding | Number | What it is |
|---|---|---|
| 64 hexadecimal digits | 110 | SHA-256 of pictures, results, model files and archives, 8 of them in the two notebooks |
| 40 hexadecimal digits | 5 | Public revisions of models and commits |
| Made-up test values | 2 | A key of 36 times the letter x and an address on `localhost`, both in `tests/test_release_tools.py` |

All 117 agree with the table above, and none is a credential. Their checksums were added to `infrastructure/secret-fingerprints.json`, and no entry was removed.

## Kept readings

New in this round, so it belongs here. A kept reading holds objects and plans derived from a customer's artwork, but not the picture.

* The name of an entry is a SHA-256 over owner, picture, crop, size, settings, engine code and library versions. The entry repeats them in full and is refused when one differs.
* In the hosted service the owner is the workspace. `test_kept_readings_stay_in_their_workspace` proves that a second workspace with the same picture and settings gets no hit.
* An entry is data only (JSON). Loading it cannot run code. It is size limited before and while unpacking, written to a temporary name and then renamed.
* Deleting a project does not delete its kept readings. In the hosted service they expire after 1 day, unless `STITCHAI_READINGS_DAYS` says otherwise, or earlier when more than 512 MB is kept. See DATA_RETENTION_POLICY.md.
