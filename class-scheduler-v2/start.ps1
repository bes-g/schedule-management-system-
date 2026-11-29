param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$RunPy = Join-Path $Root "backend\run.py"

Write-Host "Starting Class Scheduler v2 on http://${BindHost}:${Port} ..." -ForegroundColor Cyan
& $Python $RunPy --host $BindHost --port $Port
