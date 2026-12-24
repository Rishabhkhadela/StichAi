$ErrorActionPreference = "Continue"
# Collects versions, memory and the reasons of the last stopped conversions.
# It also has to run where Python 3.12 is missing, because that is one of the findings.
$root = if ($env:STITCHAI_LOCAL_DIR) { $env:STITCHAI_LOCAL_DIR } else { Join-Path $env:LOCALAPPDATA "StitchAI" }
for ($i = 0; $i -lt $args.Count - 1; $i++) { if ($args[$i] -eq "--root") { $root = $args[$i + 1] } }
$tool = Join-Path $PSScriptRoot "diagnose_local.py"
$with = if ($args -contains "--root") { $args } else { @("--root", $root) + $args }
$tries = @()
$own = Join-Path $root "runtime\Scripts\python.exe"
if (Test-Path -LiteralPath $own) { $tries += , @($own) }
if (Get-Command py -ErrorAction SilentlyContinue) { $tries += , @("py", "-3.12"); $tries += , @("py", "-3") }
if (Get-Command python -ErrorAction SilentlyContinue) { $tries += , @("python") }
foreach ($t in $tries) {
    $program = $t[0]
    $first = @($t | Select-Object -Skip 1)
    $null = & $program @first -I -c "import sqlite3" 2>&1
    if ($LASTEXITCODE -eq 0) {
        & $program @first -I $tool @with
        exit $LASTEXITCODE
    }
}
Write-Host "PROBLEM: no working Python was found. Install 64-bit Python 3.12 and run this again."
exit 1
