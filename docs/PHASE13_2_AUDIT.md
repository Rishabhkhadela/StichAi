# Phase 13.2 audit | 15 December 2026

**Partial implementation. Genuine GPU execution remains blocked. No staging, release or production readiness claim.**

## Continuity

Work continued on main in D:/Stich at 1f6cec3bda6acd38179c237a1e082925a3ffa819. The worktree was clean. Live origin HEAD was b23f691b189ef965cdf2b86bfccbe2bc1ff74a2b. The Phase 13.1 commit is local. No push, reset or change to the owner's older E drive checkout. See outputs/phase13.2/repository_checkpoint.json for the packaged commit.

Phase 13.1's four archive hashes were rechecked against the original SHA256SUMS.txt. The historical Phase 12.9 archive remains unavailable in the checked locations. The previously reported 50,855 file checks, 248 cases and 118 eligible binaries are historical. No absent files were recreated or counted as reverified. No engine source, machine eligibility policy or historical benchmark was changed.

## Inference boundary

The owner reports two Tesla T4 devices with 14.43 GB free each, FP16 computation on both, nine imports, SDXL text and image pipelines, DPMSolverMultistepScheduler and Hugging Face connectivity passing on Kaggle. The owner's preliminary seed 42 trial is separate. Its outcome has not been supplied. The development laptop has Intel Iris Xe and no local CUDA. No authenticated GPU session or approved live endpoint was available here.

The [Kaggle](KAGGLE_GPU_SETUP.md) and [Colab](COLAB_GPU_SETUP.md) notebooks target GPU 0 alone and preserve installed packages. They use stabilityai/stable-diffusion-xl-base-1.0 at 462165984030d82259a11f4367a4eed129e94a7b, FP16, 768 × 768, 25 steps, guidance 7.0 and seed 42 for the first image. The official workflow adds second-order DPM-Solver++, VAE slicing and tiling, a negative prompt and expanded embroidery brief. Compare runs only after checking actual metadata. Repository metadata gives 6,941,187,536 bytes in the selected snapshot. No weights were bundled or downloaded locally. See [selection](AI_MODEL_SELECTION.md) and [license notes](MODEL_LICENSES.md).

Both notebooks are built from the same source with a shared prompt compiler. No dataset access is needed. The development and independent JSON hashes were checked without running any cases. Zero of 28 development and zero of 12 independent cases attempted. Do not open the independent evaluation until the development workflow, evaluation rules and owner authorization are in place.

## Artwork handoff

The [result importer](GENERATION_RESULT_IMPORT.md) checks a bounded, stored ZIP in memory, validates manifest and PNG hashes, confines parent links to earlier images, and saves all entries in one local transaction. It records self-reported provenance. Matching hashes establish byte integrity only. A new import or restored copy requires review. Source approval, conversion, native preview, strict export and independent decoding retain their own gates. No hosted upload was added.

Creative Studio supports artistic and embroidery directions, 15 presets, outline controls, prompt suggestions, capability checking, version comparison and restore, zoom, pan and background changes. Reference and refinement cells use an actual earlier image as input. Region masks, ControlNet and live hosted inference are unverified or unavailable.

No genuine result was received. Model loading, successful image generation, quality, peak memory, latency, reference adherence, refinement and genuine conversion remain unmeasured. No generated STAI or DST samples, pass rates or generated-artwork archives. Human and embroidery expert reviews remain pending.

## Verification

The first full Windows Python run recorded 516 passed, 31 skipped and three test_worker timeouts during high disk contention. An overlapping retry passed two with one timeout. An isolated rerun passed all three in 19.01 s with the original test and worker limits. The final full run passed 519 with 31 skipped, zero failures and one warning in 215.83 s. The 20 notebook and import cases are included in the suite total. The 31 skips cover 27 isolated database or queue tests and four POSIX-only fixture tests. Starlette warned of TestClient deprecation.

Ruff lint and formatting passed for 29 files in the backend and integration scope. TypeScript, ESLint, 61 frontend tests and the production Next build passed using the matching temporary Windows test copy. Standalone JavaScript syntax and formatting passed.

On a fresh disposable Windows 11 installation, isolated Python 3.12.10 completed a conversion, independent decoding, a restart and two clean shutdowns. There were 448 decoded movement rows and 14 persisted artifacts verified. Startup took 20.22 s and restart 7.99 s. Conversion took 9.18 s and download plus verification 0.70 s. The recorded HEAD identifies the Phase 13.1 parent while testing uncommitted Phase 13.2 sources. The owner's existing installation was not tested.

The first Chrome harness attempt timed out before the session appeared. The late process was stopped through Studio. The disposable harness now waits for startup and cleans up its child on failure. The fresh repeat completed with 12 screenshots in outputs/phase13.2/browser2. It exercised the offline UI, rejected a malformed ZIP, loaded ordinary test artwork, tested zoom and background, saved a revision, compared versions, checked source bytes and blocked digitizing before approval with HTTP 409. The single-color download passed independent decoding. The two-color fixture produced a supported 436-stitch preview. A logical trim blocked ordinary export and direct download returned HTTP 404. The fixture took 9.27 s from import to review including page reload, 4.78 s for gallery queries, 1.73 s for assessment, 0.39 s for scaling through gallery refresh and 42.83 s from digitizing to preview under concurrent disk load. These are CPU fixture measurements. Successful ZIP ingestion was exercised with transport fixtures at the local API, with no real GPU art in the browser.

The A–Z matrix has 14 passes and 12 blocked cases. C records the owner's GPU preflight only. Provider lifecycle checks used doubles. No hosted import or hosted schema changes. Live tenant checks, PostgreSQL and Redis remain blocked. The Dockerfile and allowlist regression passed. Docker was unavailable and remote CI was not run. The previous web image failure has no verified remote rerun. No secrets, customer projects, deployment or paid API were needed.

## Next evidence

Follow [genuine inference validation](GENUINE_INFERENCE_VALIDATION.md). Keep the preliminary output separate. Return the original official ZIP, its sibling SHA-256 and JSONL privately, or the redacted failure details and JSONL if generation fails. Record human review before approving an image. Run the existing engine only on an explicitly selected approved version. Keep blocked export evidence. Phase 13.3 release qualification remains blocked pending real results, independent evaluation, historical recovery, live security and CI verification, and physical sew-outs.
