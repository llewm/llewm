$ErrorActionPreference = 'Stop'
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 "$PSScriptRoot/install-preview.py" @args
} else {
    & python "$PSScriptRoot/install-preview.py" @args
}
exit $LASTEXITCODE
