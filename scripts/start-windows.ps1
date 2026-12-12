[CmdletBinding()]
param([switch]$Standard,[switch]$Build)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!(Test-Path -LiteralPath '.env')) { throw 'Run setup-windows.ps1 first.' }
$config = [IO.File]::ReadAllText((Resolve-Path '.env').Path)
if ($config -match 'YOUR_PROJECT' -or $config -notmatch '(?m)^NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_' -or $config -notmatch '(?m)^NEXT_PUBLIC_SUPABASE_URL=https://') {
    throw 'Finish the public and backend Supabase configuration first.'
}
$files = @('-f','compose.yaml')
if (!$Standard) { $files += @('-f','compose.low.yaml') }
& docker compose @files config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Compose configuration failed.' }
$flags = @('up','-d','--wait','--wait-timeout','240')
if ($Build) { $flags += '--build' }
& docker compose @files @flags
if ($LASTEXITCODE -ne 0) { throw 'Startup failed. Run doctor-windows.ps1.' }
Write-Host 'Open http://127.0.0.1:3000'
