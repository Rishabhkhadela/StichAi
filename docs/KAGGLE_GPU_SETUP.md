# Official Phase 13.2 GPU smoke

Use the updated notebooks/stitchai_phase13_2_kaggle.ipynb. Keep the notebook private. Select a Tesla T4 accelerator and enable Internet for uncached files. A dual T4 allocation uses only GPU 0. Keep the existing working Kaggle environment. Release any old pipeline first by restarting the kernel after saving earlier work. There is no need to rerun the botanical experiment.

## First run

Count code cells using the numbered headings. Change nothing. MODE stays SMOKE, RESUME_ZIP stays empty and both optional switches remain False.

1. Run 1 and 2 for GPU 0 FP16 verification and dependency reporting. Only missing libraries trigger installation. No PyTorch replacement.
2. Run 3 after reviewing MODEL_LICENSES.md. Hugging Face snapshot download reuses its cache and checks the pinned sizes and four FP16 weight hashes. The selected files total 6,941,187,536 bytes. Allow approximately 10 GB free disk for a fresh cache and temporary files, plus under 16 MiB for each result ZIP. The earlier 7.11 GB observation was a separate download.
3. Run 4 for CPU load and GPU 0 offload hooks, then 5 to define the compiler, writer and runner. Do not add a CUDA transfer. Run 6 once for the official lotus. The run uses 768 × 768, FP16, 25 steps, guidance 7, seed 42 and DPM-Solver++ order two. Budget roughly 1–5 minutes after download for loading and one image as a planning estimate. Actual DPM latency and quality remain unknown.
4. **Skip 7 and 8.** Run 9 for file links. In /kaggle/working download the original matching stitchai-<run>.zip, .sha256 and .jsonl. The ZIP includes RGB PNGs, manifest.json and manifest.sha256. Return all three files privately. Do not rename or repack them. The updated local importer supports this version.
5. Keep DEVELOPMENT and INDEPENDENT closed. No external service or account token is required by the code.

## Recovery and later steps

If only a download fails, repeat 9 or download the three files from the Files pane. If cell 3 fails, fix connectivity or disk space and repeat 3. Keep the JSONL and redacted exception, cell number, package versions and GPU memory report after a failure. Never send credentials. No automatic quality reduction occurs. If the first inference fails without a ZIP, retain that log and start a fresh run after diagnosing the cause.

To continue after a successful checkpoint in a new kernel, place the three original files together in private notebook storage. Set RESUME_ZIP in cell 1 to the full ZIP path. Use the same mode and batch. Run 1–6 and 9. The notebook checks the ZIP, hashes and completion history, skips already saved seeds and writes to a new run ID. It retains earlier images and per-image runtime details. Model files are reused when still cached. A recycled VM may require a new download.

After successful official review only, in the same live kernel run EXTRA_CONCEPTS = True in a separate cell, then 7 for two serial alternatives. Set IMAGE_EDITS = True before 8 for image guidance and refinement using actual saved PNGs. Run 9 after each milestone. Save the earlier trio separately before adding images. Do not reset cell 5 in a running batch.

For later development only, supply the unchanged development.json and official smoke trio. Set MODE to DEVELOPMENT, DEVELOPMENT_FILE to the JSON path, SMOKE_RECEIPT to the official smoke ZIP path and BATCH_START to 0, 4, 8, 12, 16, 20 or 24. Use 1–6 and 9 for one four-image batch. Preserve failure logs. Independent mode raises before any prompts are loaded. No independent file is included.

## Compatibility

Both notebooks prefer VAE component methods and check legacy fallbacks. Optional methods are recorded only if invoked. Explicit loader parameter names take priority. For generic keyword loaders the owner-tested Diffusers 0.42 line uses dtype and the older pinned 0.35.2 environment uses torch_dtype. Hooks attach while weights are on CPU. Shared components switch hooks when changing pipelines. GPU execution still requires a real run. See [Diffusers memory guidance](https://huggingface.co/docs/diffusers/en/optimization/memory).

[AutoencoderKL](https://huggingface.co/docs/diffusers/en/api/models/autoencoderkl) documents force_upcast for SDXL precision. Float32 casts may be intentional. The exact warning path is unverified without the full log. Temporary FP16 CPU placement is a staging step. Keep warnings visible and report device mismatches, black frames, nonfinite outputs or memory errors. No VAE precision override is applied.
