# Run from the extracted project in the same ordinary PowerShell session as Studio.
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Native Windows is required' }
$system = Get-CimInstance -ClassName Win32_OperatingSystem
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$admin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($admin) { throw 'Use a non-elevated PowerShell session' }
function Get-StudioVersion([string]$Program, [string[]]$Arguments) {
    $value = & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed to query $Program" }
    if (($value -join ' ') -notmatch '^[a-zA-Z0-9. ]+$') { return 'unknown' }
    return ($value -join ' ')
}
$base = if ($env:STITCHAI_LOCAL_DIR) { $env:STITCHAI_LOCAL_DIR } else { $env:LOCALAPPDATA }
$report = [ordered]@{
    acceptance = 'PENDING MANUAL STUDIO CHECKS'
    utc = [DateTime]::UtcNow.ToString('o')
    windows = $system.Caption
    build = $system.Version
    arch = $system.OSArchitecture
    elevated = $admin
    memoryFreeKiB = $system.FreePhysicalMemory
    diskFreeBytes = ([System.IO.DriveInfo]::new([System.IO.Path]::GetPathRoot($base))).AvailableFreeSpace
    python = (Get-StudioVersion 'py.exe' @('-3.12','-c','import sys; print(sys.version.split()[0],sys.maxsize.bit_length()+1)'))
    node = (Get-StudioVersion 'node.exe' @('--version'))
    npm = (Get-StudioVersion 'npm.cmd' @('--version'))
    git = (Get-StudioVersion 'git.exe' @('--version'))
    shell = $PSVersionTable.PSVersion.ToString()
    processPolicy = (Get-ExecutionPolicy -Scope Process).ToString()
    effectivePolicy = (Get-ExecutionPolicy).ToString()
}
$report | ConvertTo-Json | Set-Content -Encoding UTF8 -Path (Join-Path $env:TEMP 'StitchAI-128-host.json')
$report
