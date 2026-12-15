# Creative evaluation protocol

The project-authored text-only set in datasets/creative131 contains 28 development and 12 independent briefs. The independent SHA-256 is 73e096c3c78c995abd27e8566f64159859a13d53069ae202fc7db3b92c990b3c with LF line endings. Freeze settings on development before opening the independent run. Do not replace failures or search for preferred seeds. No third-party reference images are bundled.

Use services/generation/lab.py as described in GPU_INFERENCE_SETUP.md. Preserve each request directory even after interruptions. Count an attempt from request creation. Technical success requires a decodable image with matching hash, model and seed. Report counts and elapsed times by cohort and retain unsuccessful requests in denominators. Record cold and warm measurements separately. No genuine request was run here.

Use the full source and normal test environment on the CPU host. Set PYTHONPATH to the repository, services/api, packages/embroidery-engine/src and packages/shared-schemas/src. Run python scripts/evaluate131.py RUN_DIRECTORY for measurements alone. For explicitly authorized lab data, run once in a fresh copy with --authorize-test-conversion. This invokes the real engine with default machine constraints and records validation, grid, logical trims, stitch count, status and rejection reason. Strict successes are recompiled and independently decoded. No user approval is implied by the batch flag. Never use it for customer projects.

## Review protocol

Automatic observations include resolution, palette, transparency, color count, scan dimensions, gradients, component sizes and holes. Compare the binary masks with the existing exact pixel-boundary tracer and reconstructed mask. Quantify XOR pixels and area change. Preserve disconnected regions and counters. Compare simplification only when topology and deviation checks pass. The vectorization suite covers two disconnected components with a hole and eight random masks. Raster preprocessing or segmentation can still alter artistic detail.

For human review, score subject, composition, palette, outline clarity, region separation, background and applicable reference fidelity individually as absent, partial or clear. Record reviewer, date and comments about lost detail. Mark missing reviews pending. Report expert sew-out findings separately. The targets of 90% technical generation, ten supported previews and five strict files remain unevaluated.
