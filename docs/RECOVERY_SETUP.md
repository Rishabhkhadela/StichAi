# StitchAI 13.2.2 engineering build

Windows verification is outstanding. Use a new folder, such as D:\StitchAI-1322-Trial, and a disposable Studio root. Leave existing data and installations in place. Requires 64-bit Python 3.12, Node 22 or 24, npm, network access for dependency installation and at least 1 GiB free.

Open PowerShell in the extracted StichAi folder. Run each line separately. Stop on any failure.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$trial = Join-Path $env:LOCALAPPDATA "StitchAI-1322-$stamp"
$report = Join-Path $env:TEMP "StitchAI-smoke-$stamp.json"
py -3.12 scripts/local.py doctor --root "$trial" --port 8877
py -3.12 scripts/local.py setup --root "$trial" --port 8877
py -3.12 scripts/windows_smoke.py --root "$trial" --report "$report" --port 8877
Get-Content "$report"
```

A pass confirms only the disposable test. Check worker diagnostics on failure. Keep any existing Studio data private. To start Studio after a pass, run the next command.

```powershell
py -3.12 scripts/local.py start --root "$trial" --port 8877
```

## Two private revisions

Run the following in the extracted directory. The first command scans D:\Stich for the exact two approved PNGs. It creates a new ZIP and never uploads it. The second command runs a local comparison using the newly installed runtime. The diagnostic may take several minutes. If either file is missing, check the original outputs under phase13.2\preliminary_gpu\alternative\four-color.png and phase13.2\preliminary_gpu\review-final\candidate.png. Do not substitute other images.

```powershell
py -3.12 scripts/collect_botanicals.py 'D:\Stich'
& "$trial\runtime\Scripts\python.exe" -I scripts/compare_botanicals.py StitchAI-botanicals.zip "botanical-$stamp"
```

## Existing Git checkout

The source ZIP has no .git directory. The separate patch contains only changes after the partial 590e0db commit. To apply it, ensure the correct checkout is clean and has that commit. Check the patch first, then use a new local branch. Adjust the patch location if your Downloads folder is elsewhere.

```powershell
Set-Location -LiteralPath 'D:\Stich'
git status --short
git log -1 --oneline
$patch = Join-Path "$HOME\Downloads" "StitchAI-13.2.2.patch"
git apply --check "$patch"
git switch -c recovery-13-2-2
git am "$patch"
```

The local commit ID on your machine will differ because the patch is being applied to your actual history. No push is necessary.
