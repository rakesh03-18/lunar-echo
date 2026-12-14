$ErrorActionPreference = "SilentlyContinue"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $ProjectRoot ".lunar_echo_pids.json"

Write-Host "=== LUNAR ECHO SHUTDOWN ===" -ForegroundColor Cyan

if (Test-Path $PidFile) {
  $data = Get-Content $PidFile -Raw | ConvertFrom-Json
  if ($data.frontend_pid) {
    Write-Host "Stopping frontend process tree (PID $($data.frontend_pid))..."
    taskkill /PID $data.frontend_pid /T /F *> $null
  }
  if ($data.backend_pid) {
    Write-Host "Stopping FastAPI backend process (PID $($data.backend_pid))..."
    taskkill /PID $data.backend_pid /T /F *> $null
  }
  Remove-Item $PidFile -Force
}

# Fallback port cleanup if services were started manually
foreach ($port in 8000, 5173, 4173) {
  $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  foreach ($c in $conns) {
    if ($c.OwningProcess -and $c.OwningProcess -ne $PID) {
      Write-Host "Stopping listener on port $port (PID $($c.OwningProcess))..."
      Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
  }
}

Write-Host "[OK] LUNAR ECHO local backend and frontend stopped." -ForegroundColor Green
