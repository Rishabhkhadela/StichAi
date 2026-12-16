# Evidence required for an inference claim

Preserve the owner's preliminary trial separately. Record its actual prompt, revision, seed, scheduler, dimensions, timing, peak allocated memory, hardware and unmodified output if available. Leave missing values unknown. Diagnostic imports and FP16 matrix computation alone do not establish diffusion output.

For the official trial keep the unmodified ZIP, .sha256 and .jsonl from a single run. Compare the external hash, the manifest, recorded environment, inputs and images, including the two source hashes for guided trials. Inspect images for blank content and unintended changes. A record of a failed request stays in the denominator. A live provider test additionally requires an authenticated Studio request, result and review trail from a real provider. An offline package alone does not demonstrate it.

Local verification from the repository with the test virtual environment installed uses the following.

```powershell
.\.venv\Scripts\python.exe scripts/notebooks132.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_notebooks132.py tests/test_creative131.py
```

The generator reads notebooks/runtime132.txt and the Studio prompt compiler. Tests compile each code cell, exercise the no-GPU error and run the real ZIP writer with clearly labeled transport fixtures. These checks cannot certify actual GPU compatibility.

The owner supplied a successful preliminary Euler run. The official DPM-Solver++ trial remains pending. Use the updated GPU guide and keep the two records separate.
