# StitchAI Phase 12.2 engineering audit

**Local implementation verified with open performance and operational targets. Keep Phase 13 on hold.** The starting checkout was clean on main at 5149697, synchronized with origin/main. Its tree matches the archived 7bcc47b. GitHub assigned new commit IDs during the earlier upload. Backend workflow 48928651292 succeeded on 5149697. There was no push or remote CI run for this new phase. See the archive's Git history for the release commit.

## Reproduction and integrity

Python 3.12.16, Node 24, Chromium 158.0.8127.0 in headless software rendering mode, PostgreSQL 16.2 and Redis 6.2.14 ran on Linux. The Python runtime was rebuilt from services/api/runtime.lock with editable local packages. Existing locked web dependencies were reused. Browser workflows used the production Next build, disposable ES256 identity, FastAPI, PostgreSQL, Redis, Celery and local object storage. Exact versions and captured test output are under outputs/phase12.2/checks and the test reports. Test code ran only against temporary data. The source archive includes the earlier outputs. All 2,251 pre-existing output files match historical.sha256.

| Test | Baseline | Final |
|---|---:|---:|
| Python | 318 in 49.55 s | 346 in 57.89 s |
| Frontend | 46 | 47 |
| Full browser workflow | 40.6 s | 43.8 s |
| Strict TypeScript, lint, production build | Passed | Passed |

One Starlette test-client deprecation remains. The previously rejected 30 mm rounded input now succeeds. The existing backend and browser rejection tests therefore use 29 mm, which remains unsafe to round. A new test proves the original 30 mm still fails ordinary rounding and passes only with a separate validated candidate. The original near-hole rejection test remains intact.

## Evaluation

All rows retained. No customer accuracy estimate follows from these fixtures. The new drawings use four variants of 16 geometric families. The held-back set shares families with development. No expert stitch references or physical outcomes exist. Baseline and candidate use identical per-image settings. Baseline includes a separate run on the new inputs. The improved locked pass ran once.

| Split | Inputs | Ingested | Native | Supported | Review | Unsupported | Resource | Strict before | Strict after | Trim / grid / hoop rejects |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Regression | 20 | 20 | 19 | 12 | 2 | 5 | 1 | 3 | 6 (30%) | 5 / 0 / 1 |
| Development | 48 | 48 | 45 | 30 | 1 | 14 | 3 | 8 | 10 (20.83%) | 8 / 12 / 0 |
| Locked | 16 | 16 | 15 | 8 | 2 | 5 | 1 | 2 | 2 (12.5%) | 2 / 4 / 0 |

No experimental profile was selected in the evaluation. The separate control uses explicit three-jump behavior. All 18 accepted strict files passed independent decode, regeneration and a second per-region segment check with zero measured outside length and zero hole intrusions. No rejected case received a DST. Elapsed times including diagnostics were 15.65, 35.09 and 13.53 seconds respectively. Peak sampled process RSS was 88.7, 90.8 and 91.5 MB. These 20 ms samples include retained process memory and may miss short spikes.

The original target of 12 strict files remains unmet. The three prior exports were retained. The baseline had 16 native, 11 supported, two review, three unsupported, four resource failures and two grid failures. Feature, decision and candidate details are keyed by artwork identifier. See conversion_before_after.json, root_cause_analysis.json, quantization_repair_report.json and the per-case directories for original settings, plans, drawings, actual decode results and rejection provenance.

| Regression case | Baseline | Current result and cause |
|---|---|---|
| single | strict | strict, 408 tatami stitches |
| multi | trim | two trims including a thread change |
| running | grid | strict, 26 movements on a bounded inset outline |
| arc | unsupported | strict, 251 movements after correcting cap orientation |
| rounded | grid | strict, 161 movements with 136 alternate grid positions |
| pointed | unsupported | 0.25 mm minimum estimate, below the 1 mm column minimum |
| islands | trim | disconnected regions still need cuts |
| hole | trim | four cuts around split rows, no reserved underlay route |
| fragmented | resource | first JPEG color mask alone contains 105 components |
| lettering | unsupported | branched T requires decomposition |
| corridor | review | passage narrower than a row |
| curved-lettering | review | excessive modeled band overflow |
| gradient | trim | seven color changes |
| low-resolution | trim | seven color changes across eight groups |
| straight | strict | strict, 148 movements |
| hoop | hoop | unchanged 30 mm submission exceeds the 5 mm hoop |
| jpeg | strict | strict, 408 movements |
| Mountain | resource | one region after edge correction, branched outline remains unsupported |
| Camera | resource | two regions, closed outline and counters require decomposition |
| Bike | resource | four regions, isolated details and complex topology remain unsupported |

## Engineering results

The unchanged 64-region guard stopped Mountain, Camera and Bike at observed lower bounds of 76, 69 and 69 components. Single-pigment edge correction preserved alpha and removed spurious colors before segmentation. The JPEG remains over budget. Conservative simplification requires equality with the source. Non-equivalent candidates stay diagnostic. No routine deletion of tiny components, automatic hoop changes or forced stitch strategies were introduced.

The raster arc previously reached 95.44% modeled area with invalid 0.6815 mm same-rail spacing and 0.603/0.640 mm end gaps. Validated cap fitting reached 96.38%, zero measured end gaps and 4.4074 mm² residual area. Rounded and straight envelopes reached 98.73% and 98.67%. Running outlines have no area score. The pointed shape has no valid envelope. Automatic recognition of arbitrary lettering, curves and tapered tips remains unresolved.

The near-hole source at y=1.04 passes above a hole ending at 1.02. Rounding to 1.0 is rejected. Constrained search selects (1,1.1) to (4,1.0), clearing the hole even at x=3. With a 0.05 mm tolerance that repair fails. The separate impossible corridor also fails. All five original trim failures persist. A two-leg hidden underlay route succeeded on the dedicated control. No original benchmark item supplied eligible hidden underlay.

## Studio and performance

Studio shows artwork comparison, preprocessing, complexity and strategy diagnostics, strict profile and actual grid movement provenance. The API still exposes only strict DST. Renderer cleanup drops snapshot, spatial and prefix storage on disposal. Scene and result queries have immediate garbage collection after detachment. Blob URLs, animation callbacks and observer cleanup were inspected. The three sustained production UI runs used synthetic seeded scenes and the local test backend. They were shortened to a 120-second minimum, completing 10 visits each in 128–129 seconds. They do not reproduce a full 52-visit soak. Closed-editor post-GC heap grew 6.70→7.65, 6.70→7.63 and 6.82→7.66 MB. Peak sampled open heap was 28.86 MB. Retention remains unexplained. No leak-free or GPU memory conclusion is warranted.

The first baseline measured 698.2 ms at 100k. Three alternating old/new runs gave the following median cold redraws in ms.

| Events | Original | Current |
|---:|---:|---:|
| 1,000 | 61.1 | 56.8 |
| 10,000 | 123.7 | 127.3 |
| 50,000 | 361.2 | 343.8 |
| 100,000 | 643.2 | 652.6 |

The 50% reduction was missed. The 100k median regressed by 1.46%. Reverse seek moved from 5.3 to 5.8 ms, cached restore from 1.3 to 1.4 ms and incremental playback from 61.44 to 61.64 FPS. All 105 reference comparisons matched. The small changes to call arguments and width calculation did not remove the cost of three ordered strokes per event. Further renderer work is required. No overlapping stroke batching was enabled.

## Operations and delivery

The recovery drill exercised interruption, database restart and a fresh restore with 63 object hashes and two exact regenerations. See recovery/ and operational_acceptance_matrix.json. A retains the previous clean web install result. S is partial. The staged-file scan passed after reviewing dataset hashes. The separate production JavaScript marker scan was not repeated. Eight external checks remain blocked. Docker and Podman were unavailable, the host was Linux and no authorized hosted identity, object bucket or private staging target was available.

1. For B and C configure the local environment using LOCAL_DEVELOPMENT_GUIDE.md and SUPABASE_SETUP_GUIDE.md. Run `docker compose up -d --build --wait`, then `docker compose ps`. Sign in, convert datasets/evaluation/development/single.png at 30 mm, download and decode the DST, then verify multi.png rejects and retains STAI.
2. For I–L follow the two-account procedure in SUPABASE_SETUP_GUIDE.md. Check genuine email confirmation and login, refresh after expiry, password recovery and invalid links, cross-account denial and both anonymous and authenticated direct bucket denial. Keep credentials outside Git.
3. For W use WINDOWS_SETUP_GUIDE.md from the extracted repository and run doctor, setup, start, upload, download and stop on Windows. For X follow PRIVATE_STAGING_GUIDE.md on an authorized private host and repeat the two-account checks through the gateway.
4. For physical trials inspect the seven operator packs. The multicolor control is explicitly experimental. Record defects and photographs separately. All physical approvals remain pending.

For reproduction use a disposable clean checkout and the test services specified in TESTING_STRATEGY.md. Run `python -m pytest -q`, then in apps/web run `npm run check`, `npm run lint`, `npm test` and `npm run build`. Use scripts/fullstack12.sh with the local test settings documented for Phase 12. Redirect historical output paths to a fresh directory before using older measurement scripts. From a fresh checkout run `python scripts/evaluate122.py` and `python scripts/samples122.py`. Evaluation intentionally refuses to overwrite existing case directories. Keep the frozen dataset. Use separate worktrees for reproduction. The verification archive contains the completed run, including manual diagnosis, earlier comparisons and measured sessions.

Hold model training and release until independent diverse artwork, operator judgments, machine testing, improved conversion yield and operational gates are available.
