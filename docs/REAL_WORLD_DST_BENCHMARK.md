# DST development and independent protocol v1

Original project drawings in datasets/dst1321 are controlled probes. The two privately approved botanical revisions are a single real artwork family. Neither probe quality nor two retries constitute independent field evidence. The development manifest fixes 16 probes and their category before conversion. Both botanical failures are predefined complex regressions. Attempt all 18 including resource stops. The five separate independent drawings are reserved for later authorized evaluation. No tuning, execution or substitution. Earlier cohorts remain closed.

Simple means a single basic shape, line or elementary logo. Medium includes a counter, branching, lettering, irregular silhouette or simple color panels. Complex includes multicomponent motifs, nested ornament, illustrations or genuine derived artwork. Fixed settings and hashes are in the manifests. No changed artwork is authorized. Development SHA-256 59cdcd1109c2038724c0418cc45423599ec166c4534711581c4bf076b304edfd. Independent SHA-256 5b21544e86c281eaada9663588f99dbcd50255ce32c2fc4c78b4dc07a1af5316. Check LF file bytes.

Count returned diagnostic or better separately from supported nonempty native and strict independently decoded export. Denominators are all attempts by declared category. Report failed cases explicitly and real artwork separately. Targets for strict digital success are 98%, 90% and 80% respectively. Require 100% export decoding, no invalid movements, hoop or hole violations, minimum region reconstruction IoU 98% and intended fill area coverage 95% with a provisional 0.4 mm thread footprint. Blank values are unmeasured. No visual or physical score without review.

## Development results

|Category|Attempts|Baseline native|New native|Baseline strict|New strict|Target|
|---|---:|---:|---:|---:|---:|---:|
|Simple|5|4|4|4|4 (80%)|98%|
|Medium|6|4|6|2|3 (50%)|90%|
|Complex|7|1|1|0|0 (0%)|80%|
|All|18|9|11|6|7 (38.9%)|Separate by category|
|Owner subset|2|0|0|0|0|One underlying design|

No category reached its strict goal. Controlled drawings alone produced 7/16 strict exports. The curved letter counter became eligible. Monogram and leaf became supported native designs. Monogram and blossom fail grid geometry. Leaf and ribbon require logical trims. Peak, buta and toran require review, while vine, fish and both approved revisions include unsupported regions. The actual overlay, rejected proposals, timings and decisions accompany every available plan in the engineering evidence. See [measurement definitions](DST_ACCURACY_METRICS.md).

This is a small, purpose-built engineering cohort, with one owner-supplied real source. The independent split has different original designs but the same design author and is too small for a population estimate. No external professional reference was authenticated. [EmbroViewer's public examples](https://embroviewer.com/samples/) include paired SVG and DST, but the listing did not establish professional hand digitization or redistribution rights. No external assets were bundled or used as ground truth. For future licensed pairs retain source, author, permitted uses and original thread chart. Align size and orientation before comparing coverage, local direction, spacing, underlay, color order, jump and trim policy, travel, design dimensions and expert assessment. Do not require matching individual needles.

## Replay and freeze

The baseline uses be64385 engine sources. The improved run uses the engine committed in b5a52a9. Use a separate checkout for each version with the same new harness and test environment. Never reset the owner's checkout. From the repository root in PowerShell use a fresh output directory. Place the supplied evidence tree under outputs/phase13.2.1 and the private preliminary_gpu folder under outputs/phase13.2 for owner replay, preserving the approved.json relative paths.

```powershell
$env:PYTHONPATH="$pwd\packages\embroidery-engine\src;$pwd\services\api;$pwd\packages\shared-schemas\src;$pwd"
$env:OPENBLAS_NUM_THREADS="1"
$python=".\.venv\Scripts\python.exe"
$dir="outputs/phase13.2.1/replay"
foreach ($id in "four-color","version6") {
    & $python scripts/dst1321.py outputs/phase13.2.1/approved.json $id $dir
    if ($LASTEXITCODE) { throw "Owner replay failed" }
}
foreach ($item in (Get-Content datasets/dst1321/development.json -Raw | ConvertFrom-Json)) {
    & $python scripts/dst1321.py datasets/dst1321/development.json $item.id $dir
    if ($LASTEXITCODE) { throw "Development replay failed" }
}
& $python scripts/dst1321_audit.py $dir
& $python scripts/dst1321_metrics.py outputs/phase13.2.1 replay
```

For any later authorized independent run freeze the source commit, exact input hashes, settings, categories, metrics script and all thresholds first. Count every attempt including failures and publish separately. No authorization is implied by this document.

The final unchanged-palette guard was replayed on all 18 inputs after b5a52a9. Native bytes, DST bytes and statuses matched. The package BUILD_COMMIT and evaluation-freeze.json identify the final source and scoring files. Earlier regression tests that already use legacy fixtures remain part of the project suite. The new independent split and Phase 13.2 AI evaluation were not executed.

The independent split was run once on 2026-12-24 with the object path, after the owner allowed it. See OBJECT_EVALUATION_PROTOCOL.md. It is observed now, and later runs on it are development.
