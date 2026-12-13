# Back up and restore

The default root on Windows is %LOCALAPPDATA%\StitchAI. Linux uses ~/.local/share/StitchAI. Stop Studio and wait for shutdown first. Preserve studio.sqlite3, any SQLite journals, all .src files and complete .out directories together. Use an encrypted location under your control. Exclude the runtime, lock, session token and unfinished .part directories.

Example in PowerShell from the project root, with a fresh backup name and a different destination.

~~~powershell
.\scripts\stop-local.ps1
$root = Join-Path $env:LOCALAPPDATA 'StitchAI'
$backup = Join-Path $env:USERPROFILE ('StitchAI-backup-' + (Get-Date -Format yyyyMMddHHmmss))
New-Item -ItemType Directory -Path $backup -ErrorAction Stop
Get-ChildItem -LiteralPath $root | Where-Object { $_.Name -like 'studio.sqlite3*' -or $_.Name -like '*.src' -or $_.Name -like '*.out' } | Copy-Item -Destination $backup -Recurse
$restore = Join-Path $env:LOCALAPPDATA 'StitchAI-restored'
New-Item -ItemType Directory -Path $restore -ErrorAction Stop
Copy-Item "$backup\*" -Destination $restore -Recurse
.\scripts\setup-local.ps1 --root $restore
.\scripts\start-local.ps1 --root $restore
~~~

Choose a new path if either folder exists. Keep using --root with stop and open too. Verify old versions, artwork and checksums with Get-FileHash. Retain the original until all checks pass. The Linux drill restored four jobs to a separate root, checked SQLite integrity, reopened a preview and compared a downloaded DST hash. PowerShell commands remain unexecuted on Windows.
