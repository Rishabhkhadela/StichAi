# Windows verification for StitchAI 13.2.2

Use a new extracted folder. Keep the existing Studio installation, data and working tree unchanged. This check requires 64-bit Python 3.12 with the Windows py launcher, Node 22 or 24, npm, internet access for dependency installation and at least 1 GiB free space. Use a normal user account.

1. Extract the complete archive. Open the StichAi folder and double-click verify-windows.cmd. It copies the app into a new directory under LOCALAPPDATA. It installs the locked runtime there and starts a disposable Studio on loopback port 8877.
2. If that port is occupied, use PowerShell in the extracted directory and run the command below with a free port. Each run creates a new private workspace.
3. Keep the displayed diagnostic folder. Check verification.json for a Windows pass and smoke.json for worker stage, exit events, publication, decoded movement count and two shutdowns. The procedure checks native STAI replay, image integrity and downloaded DST bytes. It does not inspect the browser layout or operate a machine.

```powershell
py -3.12 -I scripts/verify_install.py --port 8878
```

After a successful automated run, open the extracted copy with the existing local setup and start scripts. Check the visible artwork, approval, conversion, preview and download in the browser. The fabric menu changes the preview only. Pull compensation is a separate experimental control and defaults to zero. Keep the baseline controls unchanged for the first comparison.

## If WORKER INTERRUPTED recurs

Keep the failed installation intact. Share only the two diagnostic JSON files after reviewing them for paths or identifiers. Never send session.json, database files, credentials or unrelated artwork. If setup failed before the smoke test there may only be verification.json. Compare the installed commit and Python version. Missing worker start events suggest a process launch problem. A started worker that exits before ready suggests an import or conversion failure. Look for its last stage, exception category and exit code. A ready event without publication requires checking exit status, cancellation, staged hash verification and Windows file-access errors. These are diagnostic leads. No specific cause has been confirmed on the owner's PC.

## Existing source and private input

Use the included complete source if the local checkout is older than the recovery commit. The incremental patch requires the exact e35cdcf source for this release qualification update. Keep the original checkout unchanged and use a separate copy if applying it. No Git command is needed for the smoke test.

If the approved PNGs are available locally, run the following from the extracted directory after the clean test. Replace the example diagnostic directory with the actual one shown by the verifier. The collector checks both recorded hashes. The comparison runs locally at 90 mm and writes per-region diagnostics without issuing approvals. Keep the existing approval records intact.

```powershell
py -3.12 scripts/collect_botanicals.py 'D:\Stich'
$check = Join-Path $env:LOCALAPPDATA 'StitchAI-check-REPLACE'
& "$check\data\runtime\Scripts\python.exe" -I scripts/compare_botanicals.py StitchAI-botanicals.zip "$check\botanical-report"
```
