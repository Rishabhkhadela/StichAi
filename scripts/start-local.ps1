$ErrorActionPreference = "Stop"
$controller = Join-Path $PSScriptRoot "local.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.12 $controller start @args
} else {
    & python $controller start @args
}
exit $LASTEXITCODE
