# Windows release validation · 12.6

**BLOCKED** pending a native Windows computer. Linux tests, including simulated Windows sharing errors, cannot approve this gate. No PowerShell policy changes are required. Keep your old project and its data intact.

## First use

Extract the complete project ZIP to a new folder. For a normal installation use `E:\StichAi-12.6\StichAi`. For this acceptance drill use `E:\Stitch AI પરીક્ષણ\StichAi`. Check that the chosen folder directly contains scripts, services, packages and apps. Use a standard user account and PowerShell. Install Python 3.12 with the py launcher and Node 22 or 24 with npm. Git is useful for the checkout check. Only initial package installation requires network access.

Use a fresh private data folder outside the checkout. Keep this PowerShell window open. To prevent confusion with previous Studio data, the following commands stop if the drill folder already exists.

```powershell
Set-Location -LiteralPath 'E:\Stitch AI પરીક્ષણ\StichAi'
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI 126 પરીક્ષણ'
if (Test-Path -LiteralPath $env:STITCHAI_LOCAL_DIR) { throw 'Choose a fresh drill directory' }
git status -sb
git log -2 --oneline
.\scripts\windows-runtime.ps1
py -3.12 scripts/local.py doctor
py -3.12 scripts/local.py setup
py -3.12 scripts/local.py start --pending 1
```

Check each exit code before continuing. The optional host collector writes `StitchAI-126-host.json` in TEMP. If script execution is restricted, leave the policy intact and collect the same information interactively.

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,OSArchitecture,FreePhysicalMemory
Get-PSDrive -PSProvider FileSystem | Select-Object Name,Free
$PSVersionTable.PSVersion
Get-ExecutionPolicy -Scope Process
Get-ExecutionPolicy
py -3.12 -c "import sys; print(sys.executable, sys.version)"
node --version
npm.cmd --version
git --version
```

## Evidence checklist

Use only synthetic test files. Record start and end times, screenshots and exact errors per step. Keep the session file, URL fragment, private absolute home directory and tokens out of any shared logs.

1. Confirm the launcher opens Studio. A separate private browser window visiting the bare loopback address should lack job access. Use the launcher tab for authorized work. In a second terminal run doctor with an alternate fresh data root on the occupied port and confirm refusal.
2. From `datasets\evaluation\development` copy lettering.png to a Unicode filename with spaces. Create a project, keep the automatic 30 mm defaults, submit, observe progress and compare source, segmentation and previews. Play and seek. Download STAI and strict DST. Record the hashes with Get-FileHash. Repeat with jpeg.jpg.
3. Try multi.png. Check the retained native plan and absent DST. Try fragmented.jpg. Inspect the palette proposal and confirm that a rejected job publishes no machine file. Submit a corrupt PNG and verify rejection. A job file request for an unlisted filename must fail. For a reproducible traversal test use the Python tests below in a separate development environment.
4. Start another job and cancel during conversion. Retry and verify separate immutable IDs in the same project. Create another version and verify the first download hash is unchanged. In this disposable workspace only, interrupt the spawned conversion child in Task Manager after identifying it by parent PID. Verify failure, absence of partial downloads and successful retry.
5. In a second PowerShell window use the same directory and data path to stop Studio.

```powershell
Set-Location -LiteralPath 'E:\Stitch AI પરીક્ષણ\StichAi'
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI 126 પરીક્ષણ'
py -3.12 scripts/local.py stop
```

6. Confirm both processes exit, the session file disappears and doctor reports the port available. Start again, compare saved versions, then stop before copying. Follow LOCAL_BACKUP_AND_RESTORE.md. Restore into a new directory, run setup there to recreate the runtime, and compare the original STAI and DST hashes. Never copy a live SQLite database.
7. In a separate checkout with development dependencies installed, run `py -3.12 -m pytest tests/test_phase126.py tests/test_local123.py -k "portable_device or boundary or interrupt or worker or collision"`. Record any environment skips separately. Inspect that a request containing path separators cannot retrieve a private file. Leave acceptance pending until every check has recorded evidence.

For routine use choose a stable data directory and reuse it in each terminal. To use the default location open a fresh PowerShell without the drill environment variable. Do not replace an earlier installation's private workspace without a stopped backup. No Docker, cloud credentials, GPU, Redis or PostgreSQL are used by this launcher.
