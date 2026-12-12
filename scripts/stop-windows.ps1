[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
& docker compose -f compose.yaml stop
if ($LASTEXITCODE -ne 0) { throw 'Service stop failed.' }
Write-Host 'Services stopped. Database, broker and artwork volumes retained.'
