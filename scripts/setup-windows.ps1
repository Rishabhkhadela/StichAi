[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path -LiteralPath '.env') {
    Write-Host 'Keeping your existing .env file.'
} else {
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $bytes = New-Object byte[] 32
        $random.GetBytes($bytes)
        $password = [BitConverter]::ToString($bytes).Replace('-', '')
        $template = [IO.File]::ReadAllText((Resolve-Path '.env.example').Path)
        $text = $template.Replace('POSTGRES_PASSWORD=', "POSTGRES_PASSWORD=$password")
        $file = [IO.File]::Open((Join-Path $PWD.Path '.env'), [IO.FileMode]::CreateNew)
        try {
            $data = [Text.Encoding]::UTF8.GetBytes($text)
            $file.Write($data, 0, $data.Length)
        } finally { $file.Dispose() }
    } finally { $random.Dispose() }
    Write-Host 'Created .env with a random local database password. Keep this file private.'
}
Write-Host 'Set the issuer, JWKS, public project URL and publishable key using docs/WINDOWS_SETUP_GUIDE.md.'
& "$PSScriptRoot/doctor-windows.ps1"
