# Artwork evaluation protocol

The schema and frozen manifest are in datasets/evaluation. Seventeen development inputs are project-created synthetic raster fixtures. Three locked external illustrations are Mountain, Camera and Bike from lucide-react 0.577.0, rendered at 96 px with a dark green stroke and transparent background. The complete upstream ISC and MIT notices accompany the raster derivatives. There is no private customer artwork. The three illustrations have now been evaluated. Do not tune on them and then report them as an unseen holdout.

The manifest records the source, license, digest, dimensions, transparency, distinct RGBA values, complexity, category, presence of text, anticipated strategies, known holes, material, width, reference availability and split. The 5 mm hoop is a declared rejection control. Strategy expectations are hypotheses, not ground truth. No independent reference digitization or physical sew-out is supplied. Add freshly licensed examples under new identifiers. Preserve raw bytes, keep related variants together, register expectations before execution and lock a fresh benchmark for future changes.

Run python scripts/evaluate121.py from the project root with default development limits. It verifies unique hashes, independently checks ingestion, measures conversion, verifies STAI, decodes and regenerates eligible DST, and retains all cases. Use conversion_baseline.json for per-case information. No labels changed when complexity errors were normalized. Coverage is an engine-modeled area metric per region when available. Raw tatami bands can extend beyond a boundary. A separate diagnostic measures sewn segment length outside the union with 0.0000001 mm tolerance and detects protected void crossings. Missing geometry is unmeasured. None of these substitutes for machine validation.

Two eligible examples in outputs/phase12.1/sewout include machine bytes, native source, charts, validation, physical size, configured hoop, decoded counts and blank operator records. Only a qualified operator should proceed after review. Approval remains pending.


## Phase 12.2

See [Evaluation protocol](CONVERSION_EVALUATION.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

The 60 new examples are stored under datasets/phase12_3. Keep the observed 16 previous cases as regression only. See [independent collection](INDEPENDENT_DATASET_COLLECTION.md).
