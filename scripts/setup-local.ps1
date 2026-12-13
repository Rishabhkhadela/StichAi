$ErrorActionPreference = "Stop"
$controller = Join-Path $PSScriptRoot "local.py"
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.12 $controller setup @args
} else {
    & python $controller setup @args
}
exit $LASTEXITCODE
