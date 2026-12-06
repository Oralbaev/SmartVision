param(
    [switch]$SkipModels
)

$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            & py -3.12 -c "import sys" 2>$null
            if ($LASTEXITCODE -eq 0) {
                & py -3.12 -m venv .venv
            } else {
                & py -3.11 -m venv .venv
            }
        } else {
            & python -m venv .venv
        }
        if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.11 or 3.12 and run setup again.' }
    }
    $smartPython = '.venv/Scripts/python.exe'
    & $smartPython -m pip install -e '.[voice,dev]'
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }

    if (-not $SkipModels) {
        & $smartPython scripts/download_models.py
        if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Re-run setup to retry.' }
    }

    & $smartPython -m smartvision check
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Review the diagnostic output before starting a voice session.'
    }
} finally {
    Pop-Location
}
