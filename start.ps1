<#
.SYNOPSIS
    One-command startup for OnlyRags (FastAPI backend + React Vite frontend).
#>
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ParentRoot = Split-Path -Parent $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$FallbackPython = Join-Path $ParentRoot ".venv\Scripts\python.exe"

if (Test-Path $VenvPython) {
    $Python = $VenvPython
} elseif (Test-Path $FallbackPython) {
    $Python = $FallbackPython
} else {
    Write-Error "No Python virtual environment found in OnlyRags\.venv or .venv"
    exit 1
}

Write-Host "Starting OnlyRags Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$Backend = Start-Process -FilePath $Python `
    -ArgumentList "-m", "uvicorn", "main:app", "--app-dir", (Join-Path $ProjectRoot "backend"), "--host", "127.0.0.1", "--port", "8000", "--reload" `
    -PassThru

Write-Host "Starting OnlyRags Frontend on http://localhost:5173 ..." -ForegroundColor Cyan
try {
    npm --prefix (Join-Path $ProjectRoot "frontend") run dev
} finally {
    if ($Backend -and !$Backend.HasExited) {
        Write-Host "Stopping backend process..." -ForegroundColor Yellow
        Stop-Process -Id $Backend.Id -Force -ErrorAction SilentlyContinue
    }
}
