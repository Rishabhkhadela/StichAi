# Private Kaggle smoke run

The owner's preliminary experiment is separate. Keep its original PNG, actual prompt, settings and measurements under the preliminary label. Do not invent missing fields or convert it to an official result by renaming it.

1. Download notebooks/stitchai_phase13_2_kaggle.ipynb. Import that file into a **private** Kaggle notebook. Enable Internet and select a T4 accelerator. Two T4s are fine. Use a clean kernel after saving any previous results so a second SDXL copy does not occupy GPU 0.
2. Run the first two code cells. The first checks CUDA with actual FP16 matrix multiplication. The second preserves installed packages and installs only missing libraries with their dependencies. If the existing stack fails an import, inspect the named dependency and restart a clean runtime. Do not replace the platform's PyTorch build automatically.
3. Review MODEL_LICENSES.md. Run the download cell to fetch the pinned files, up to 6,941,187,536 bytes before cache reuse. Allow extra disk space for the cache. A network or model access failure stops the run. The cell checks sizes and four weight hashes. It never uses a token or loads remote code.
4. Run the load and compiler cells, then the first milestone cell. The lotus uses GPU 0, FP16, 768 by 768 pixels, 25 steps, guidance 7.0, DPM-Solver++ order 2 and seed 42. Review the first PNG. Stop on failure. Keep the attempt JSONL even if no ZIP was written. Run All also starts the optional cells after successful smoke.
5. From /kaggle/working download the three matching stitchai-<run> files ending in .zip, .sha256 and .jsonl. The ZIP already contains the PNG. Save a copy before the optional cells. Kaggle file links are also displayed by the final cell.
6. Optionally run the two serial alternatives, then the image guidance and refinement cell. Each success updates the cumulative ZIP for this run, retaining previous PNGs. The final download cell lists current files. To repeat with a fresh run ID start a new kernel. Never publish the notebook or results.

Return the ZIP, sidecar checksum and JSONL privately. The preliminary and official runs are engineering trials. No development or independent dataset is attached or executed. See GENERATION_RESULT_IMPORT.md for review in Studio.
