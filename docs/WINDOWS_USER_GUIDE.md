# StitchAI Studio 12.8 on Windows

**Native Windows acceptance remains blocked.** This is a candidate for local evaluation. Keep your existing checkout and private Studio data. You can use Studio without Docker, cloud services, Codex Desktop or a GPU.

## First run

Extract **one** ZIP into a new writable folder such as `E:\StichAi-12.8`. The small Local-Setup ZIP runs Studio. Choose the complete StichAi ZIP for development, Git history, hosted code and evidence. Use the folder directly containing apps, scripts, services and packages. Never merge two extracted releases.

Use ordinary PowerShell. Install Python 3.12 x64 with the py launcher and Node 22 or 24 with npm if missing. The first setup downloads pinned Python packages and the local frontend compiler. Check each step before running the next. Setup builds inside the extracted directory and creates a private Python environment. Use a new data directory for this trial to protect older jobs.

```powershell
Set-Location -LiteralPath 'E:\StichAi-12.8\StichAi'
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI-128'
py -3.12 scripts/local.py doctor
py -3.12 scripts/local.py setup
py -3.12 scripts/local.py start --pending 1
```

Keep this window open. Wait for the authorized browser tab. Upload a small PNG, choose its dimensions and convert. Review coverage, machine status and simulation. Only eligible jobs have a DST button. Keep private session links and project files on your computer.

For later runs use the same folder, environment variable and start command. One worker runs with one waiting job. Use a second PowerShell for shutdown.

```powershell
Set-Location -LiteralPath 'E:\StichAi-12.8\StichAi'
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI-128'
py -3.12 scripts/local.py stop
```

## Recovery

- If a browser tab closes, use `py -3.12 scripts/local.py open` with the same data folder. For a stale session, confirm Studio has exited and start again. Keep the database and project files intact.
- If port 8765 is occupied, use `$env:STITCHAI_LOCAL_PORT = '8877'` before doctor, setup and start. Keep the loopback host. For a locked workspace stop its owner first. After an interrupted job, retry as a new version.
- Use `py -0p`, `node --version` and `npm.cmd --version` to diagnose missing tools. Run setup again after correcting dependencies. If scripts are restricted use the Python commands directly. No policy changes are needed.
- Stop before backups. See LOCAL_BACKUP_AND_RESTORE.md and substitute the actual private data path above for the default. Keep the database, journals, source files and outputs together. Restore into a fresh location. Recreate the runtime there with setup.

## Native acceptance drill

Repeat on a fresh 12.7 extraction and a fresh 12.8 extraction separately, using distinct test data folders and paths with spaces and Unicode characters. The full repository contains the prior WINDOWS_RELEASE_VALIDATION.md checklist. Use a non-elevated PowerShell. The optional `scripts/windows-runtime.ps1` captures OS, user privilege, RAM, disk and tool versions under TEMP. Record port results from doctor. Keep all logs private. If wrappers are blocked, collect the host values interactively. No launcher step should require elevation.

For exact stdout, stderr and exit status, use the following snippet in the extracted folder instead of a normal trial. Run it once per release. It uses a new private test directory, waits while you perform the browser checks and requests a graceful stop. Check that the browser is ready before pressing Enter. On startup failure inspect the saved logs before retrying.

```powershell
$logs = Join-Path $env:LOCALAPPDATA ('StitchAI QA ' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $logs
$env:STITCHAI_LOCAL_DIR = Join-Path $logs 'Studio પરીક્ષણ'
$env:PYTHONUTF8 = '1'
function Start-StitchAITrial([string]$Step) {
    $argv = @('-3.12','scripts/local.py',$Step)
    if ($Step -eq 'start') { $argv += @('--pending','1') }
    Start-Process -FilePath py.exe -ArgumentList $argv -PassThru -NoNewWindow -RedirectStandardOutput "$logs\$Step.out" -RedirectStandardError "$logs\$Step.err"
}
foreach ($step in @('doctor','setup')) {
    $p = Start-StitchAITrial $step
    $p.WaitForExit()
    $p.ExitCode | Set-Content "$logs\$step.rc"
    if ($p.ExitCode -ne 0) { throw "See $logs" }
}
$studio = Start-StitchAITrial start
Read-Host 'Check Studio and complete the trial. Press Enter to stop'
if (!$studio.HasExited) {
    $stop = Start-StitchAITrial stop
    $stop.WaitForExit()
    $stop.ExitCode | Set-Content "$logs\stop.rc"
}
if (!$studio.WaitForExit(60000)) { throw "Shutdown pending. Inspect $logs" }
$studio.ExitCode | Set-Content "$logs\start.rc"
```

Record screenshots without URL fragments. Verify automatic opening, unauthenticated denial, project creation, PNG and JPEG conversion, progress, cancel, retry, interrupted child recovery, immutable history, downloads, rejection without DST, private files, playback, second-launch conflict and lock recovery. Restart with the same data path, then verify backup and restore by comparing download hashes. Require native evidence for every scenario before approval.

## Git in the full archive

Run `git status -sb`, `git remote -v`, `git log -3 --oneline`, then `git fetch origin` and `git log --left-right --oneline origin/main...main`. The full archive includes local changes ahead of the observed remote. Preserve local commits. Use a fast-forward pull only when the remote is ahead and your working tree is clean. If histories diverge, inspect both sides before integrating. Publishing requires a separate decision.

## 12.8 editor check

Use a small, nonprivate test PNG. After conversion, select R1 in Source, Segments, Vector and Stitches. Choose Tatami on a broad rectangle, change direction to 90° and save. Check the two previews and the new version ID. Undo and redo should leave both files unchanged. Try Running on the same wide patch. That version must have no machine download. Use the region guide for details.

Run `.\scripts\diagnose-local.ps1`. It writes a new `StitchAI-diagnostic-….json` in the current directory. Only share that file. It checks runtime versions, free memory, default port availability and a temporary Unicode SQLite roundtrip, and lists why the last conversions stopped. WINDOWS_TROUBLESHOOTING.md explains it. It never authorizes a release. Mark the native scenarios in a separate copy of the report only after observing them. Keep personal artwork, database backups, console logs and session links private.

## Phase 13.2 offline import

Extract the local ZIP and use a fresh private data root outside the checkout for testing. In PowerShell run the following with 64-bit Python 3.12 and Node 22 or 24.

```powershell
$root = Join-Path $env:LOCALAPPDATA 'StitchAI-132-Trial'
python -I scripts/local.py setup --root $root
python -I scripts/local.py start --root $root
```

See GENERATION_RESULT_IMPORT.md. No GPU, notebook account or hosted credentials are needed to open Studio. Use python -I scripts/local.py stop --root $root from a second shell with the same root. Do not share session files or workspace databases.

## Updated Phase 13.2 trial and migration

Keep the older E drive workspace and private data untouched. Close any running Studio cleanly before making a private backup. Extract the updated local setup into a new directory. Open PowerShell there. Use 64-bit Python 3.12 and Node 22 or 24. These commands create a separate data root and avoid the older installation.

```powershell
$root = Join-Path $env:LOCALAPPDATA 'StitchAI-132-Updated'
if (Test-Path -LiteralPath $root) { throw 'Choose a fresh trial folder' }
python -I scripts/local.py setup --root $root --port 8894
if ($LASTEXITCODE -ne 0) { throw 'Setup failed' }
python -I scripts/local.py start --root $root --port 8894
```

In another PowerShell window in the same extracted folder, with the original ZIP in Downloads, run the following to recreate the botanical review. Keep the exported files private. The output path must be new.

```powershell
$root = Join-Path $env:LOCALAPPDATA 'StitchAI-132-Updated'
$archive = Join-Path $HOME 'Downloads\StitchAI-First-Genuine-Sketch.zip'
$out = Join-Path $root 'botanical-review'
& "$root\runtime\Scripts\python.exe" -I scripts/review132.py --root $root --archive $archive --out $out
& "$root\runtime\Scripts\python.exe" -I scripts/measure132.py $out
```

Open My designs and choose Wildflower review. The script reads the active loopback session locally and creates an unapproved project. Version IDs differ per project. Compare the image hash and dimensions before deciding. The original unmodified preliminary ZIP also works through the existing notebook import button for an original-only review. The legacy exception recognizes only the supplied exact bytes. Official packages have their own schema.

To stop, use `python -I scripts/local.py stop --root $root`. Preserve both installations and migrate by importing verified artwork into new projects. No database replacement, automatic approval transfer or in-place upgrade of the older workspace is implied. The earlier installation's worker status remains unknown.

### Replay the four-color study

Use the same active updated Studio and PowerShell variables from the botanical review. Run the following to prepare the separately reviewed four-color artwork. Recreated versions are unapproved. The earlier authorization applies only to the original studio revisions.

```powershell
$second = Join-Path $root 'botanical-four-color'
& "$root\runtime\Scripts\python.exe" -I scripts/review132.py --root $root --archive $archive --out $second --four-color
```
