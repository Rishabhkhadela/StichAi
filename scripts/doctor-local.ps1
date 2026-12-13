$ErrorActionPreference = "Stop"
$controller = Join-Path $PSScriptRoot "local.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.12 $controller doctor @args
} else {
    & python $controller doctor @args
}
exit $LASTEXITCODE
