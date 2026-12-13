$ErrorActionPreference = "Stop"
$controller = Join-Path $PSScriptRoot "local.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.12 $controller stop @args
} else {
    & python $controller stop @args
}
exit $LASTEXITCODE
