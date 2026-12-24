# Critical blocker · Studio opens but conversion reports WORKER INTERRUPTED

**Native Windows acceptance is BLOCKED.** The existing installation can open Studio at 127.0.0.1:8765. The owner reports that every conversion fails with no stitches published. Its precise version, machine logs, exit code and failure stage have not been established. An older GitHub screenshot is insufficient to identify the running build. Keep the existing installation and data unchanged.

## Check a fresh copy

Extract StitchAI-Phase-12.9-Local-Setup.zip into a new E:\StichAi-12.9 directory. Open ordinary, non-elevated PowerShell. Use 64-bit Python 3.12 with the py launcher, Node 22 or 24, npm, at least 1 GiB free space and network access for first installation. Studio runs locally without Docker, Codex Desktop, a GPU or a paid service. Run one command at a time. Stop if any command fails.

```powershell
Set-Location -LiteralPath 'E:\StichAi-12.9\StichAi'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$trial = Join-Path $env:LOCALAPPDATA "StitchAI-129-test-$stamp"
$report = Join-Path $env:TEMP "StitchAI-smoke-$stamp.json"
py -3.12 scripts/local.py doctor --root "$trial" --port 8877
py -3.12 scripts/local.py setup --root "$trial" --port 8877
py -3.12 scripts/windows_smoke.py --root "$trial" --port 8877 --report "$report"
Write-Output $report
```

The smoke test refuses a populated data root and an existing report filename. It checks the pinned dependencies and private launch, submits a known 120 × 60 red patch, verifies denial before approval, approves it, checks the worker startup and publication, reads both PNGs, verifies STAI and hashes, recompiles the plan and decodes the downloaded DST independently. It stops Studio, reopens the project, checks persisted artifacts and stops again. This procedure leaves the synthetic project in the test folder. A failed setup cannot be diagnosed by a later successful launch from a different folder.

After PASS, open the same **test** workspace and try one previously failing design locally. Verify the version and compare it with the original installation. A supported digital conversion and a cleanly rejected export are distinct from an interrupted process.

```powershell
py -3.12 scripts/local.py start --root "$trial" --port 8877 --pending 1
```

Use the automatically opened tab. Press Ctrl+C in the running terminal to stop, or use the following in a second terminal with the same folder and the actual trial path.

```powershell
py -3.12 scripts/local.py stop --root "$trial" --port 8877
```

## One report from the affected computer

This is the quickest way to find out what happened. Run it on the computer where conversions stop, after a conversion has stopped there. It works offline and changes nothing.

1. Open PowerShell in the StitchAI folder. Do not run it as administrator.
2. Run the first line. With a data folder of your own, run the second line with that folder.

```powershell
.\scripts\diagnose-local.ps1
py -3.12 scripts\diagnose_local.py --root "D:\StitchAIData"
```

3. Read the short list on the screen. It names the reason of each stopped conversion.
4. Send back the file `StitchAI-diagnostic-….json` from the same folder.

| The report holds | Where it comes from |
|---|---|
| Python, Node and npm versions, 64-bit check, free memory, processors | The computer |
| Exit code, reason and message of the last 12 conversions | Studio's own record |
| Whether you cancelled, whether the time limit was reached, whether Studio was closed | Studio's own record |
| Highest memory use and lowest free memory during each conversion | Studio's own record |
| Whether the results were published and still match their checksums | The data folder |
| Crashes of Python or Node, low memory and unexpected restarts in the last 7 days | The Windows event log |

It holds no artwork, file names, project names, folder paths or session tokens. Crashes of other programs are only counted.

The free memory during a conversion is recorded from this version on. Older conversions show it as empty.

## Collect evidence safely

Share only the report above, the smoke JSON and, for a failed conversion, **Download diagnostics** from that job. If setup itself fails, report the failing step and error code with personal paths removed. Never upload session.json, the tokenized browser URL, the workspace database, an environment dump, raw logs or private artwork. Check the original checkout separately with git rev-parse HEAD and git status --short when Git metadata exists. Do not reset or merge folders.

| Last observation | Investigate next |
| --- | --- |
| No session or readiness | Check free space, loopback port, Python architecture, lock ownership and the private runtime installation. |
| starting without spawn | Check parent exception, OS code, executable permissions, process policy and temporary directory. |
| spawn without started | Check child interpreter, isolated module paths, Python startup, Windows Event Viewer and blocked executable events. |
| started with import exception | Check the recorded dependency versions, traceback frames, DLL loading and pinned package installation. |
| Stage or heartbeat then abrupt exit | Compare child PID, exit code, memory and last stage with Windows logs. An exit code alone does not prove memory exhaustion. |
| TIMEOUT or cancellation | Check the recorded reason and stage. No automatic retry or timeout extension is applied. |
| ready without publication | Inspect integrity failures, file-sharing locks, rename permissions, disk and SQLite access. Preserve any existing validated versions. |

The parent currently allows 180 seconds for the ordinary job. The watchdog and staged integrity checks remain active. Transient sharing violations use the existing bounded retry schedule. Do not disable endpoint protection or run Studio as administrator to bypass an unexplained failure. The Linux forced-interruption experiment demonstrates diagnostics only. Windows acceptance requires a report from the owner's actual environment and investigation of any remaining interruptions.

## Phase 13.1 verified Windows pipe failure

On the 12.9 checkout the private Python 3.12.10 child sent ready after publishing to staging and exited 0. The parent polled an already closed Windows pipe and raised BrokenPipeError 109. This produced WORKER_INTERRUPTED before publication. The updated parent stops reading on ready and treats that specific pipe close as EOF. Without a terminal result, successful exit, source integrity, intact artifacts and an active deadline, publication remains blocked.

Use a fresh private directory outside the source tree from an ordinary PowerShell session. Check that python is 64-bit 3.12 and Node is 22 or 24. These commands do not open the existing workspace.

```powershell
$qa = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
python -I scripts/local.py setup --root $qa --port 8881
python -I scripts/windows_smoke.py --root $qa --port 8881 --report "$qa-smoke.json"
```

Keep the sanitized report only. Never share session.json or the private database. If the pattern differs, inspect startup, heartbeats, exception type, exit and withheld events before diagnosing. Missing ready, a crash or a timeout needs a separate investigation. Do not delete the existing data root or weaken the verifier.

## Why a conversion stopped

Since the object digitizing work, a stopped job shows a reason and a next step. Studio takes the reason from recorded events, exit codes and error numbers only. When they do not settle it, the job says so.

| Message | Recorded evidence |
|---|---|
| You cancelled this conversion | The cancel request |
| Studio was closed while this conversion was running | A stop event before the job ended |
| Studio ended without being closed | The job was still running at the next start, and no stop event exists |
| Took longer than the time limit | The time limit, 180 seconds by default |
| Too little free memory | A memory error, or a Windows exit code for missing memory |
| More parts than Studio can convert at once | The engine's own size limit |
| The conversion program crashed | A Windows exception code, or another failing exit code without a Python error |
| Something outside Studio ended the conversion program | An exit code that Task Manager and similar tools use, without a crash record |
| The conversion program did not start | A start attempt without the program's first message |
| The disk is full, or a file is kept open | The Windows error number |

After any of these, the artwork, settings and earlier versions stay as they were. **Retry** starts a new attempt from the saved source where that can help.

An exit code used by Task Manager can also come from security software. The message therefore names both and claims neither.

The owner's WORKER INTERRUPTED report is still open. Closing Studio during a job gave the same status on a clean Windows 11 computer, but nothing from the affected computer confirms that this was the cause. The next report from there should be the file of `diagnose-local.ps1`. Tests run five real conversions, end them in different ways and check that the report tells them apart: ended from outside, cancelled, Studio closed, too slow, and finished.
