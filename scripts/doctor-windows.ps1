[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
foreach ($command in @('git','python','py','node','npm','docker','wsl')) {
    $found = [bool](Get-Command $command -ErrorAction SilentlyContinue)
    Write-Host ("{0} available = {1}" -f $command,$found)
}
if (Get-Command docker -ErrorAction SilentlyContinue) {
    & docker info --format '{{.OSType}}' *> $null
    Write-Host ("Docker engine responding = {0}" -f ($LASTEXITCODE -eq 0))
    & docker compose version *> $null
    Write-Host ("Compose available = {0}" -f ($LASTEXITCODE -eq 0))
}
Write-Host ("Free GiB = {0:N1}" -f ((Get-PSDrive $PWD.Drive.Name).Free / 1073741824))
Write-Host ("Environment file present = {0}" -f (Test-Path -LiteralPath '.env'))
foreach ($port in @(3000,8000)) {
    $client = New-Object Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1',$port)
        Write-Host "Port $port is in use."
    } catch { Write-Host "No loopback listener on $port." } finally { $client.Dispose() }
}
foreach ($url in @('http://127.0.0.1:8000/health','http://127.0.0.1:8000/ready','http://127.0.0.1:3000/')) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 4 -MaximumRedirection 0
        Write-Host ("{0} HTTP {1}" -f $url,$r.StatusCode)
    } catch { Write-Host "$url unavailable" }
}
