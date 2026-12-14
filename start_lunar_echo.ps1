param(
  [ValidateSet("dev", "preview")]
  [string]$Mode = "dev",
  [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$PidFile = Join-Path $ProjectRoot ".lunar_echo_pids.json"

Write-Host "=== LUNAR ECHO + PARI OFFLINE STARTUP ===" -ForegroundColor Cyan

# 1. Check Ollama installation
$OllamaExe = Get-Command ollama -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $OllamaExe) {
  $DefaultOllama = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
  if (Test-Path $DefaultOllama) { $OllamaExe = $DefaultOllama }
}
if ($OllamaExe) {
  Write-Host "[OK] Ollama binary: $OllamaExe" -ForegroundColor Green
} else {
  Write-Warning "[MISSING] Ollama CLI not found. Install Ollama before running offline AI."
}

# 2 & 3. Start or verify Ollama service on 127.0.0.1:11434 and check qwen3:4b
$OllamaUrl = "http://127.0.0.1:11434/api/tags"
$OllamaRunning = $false
try {
  $tags = Invoke-RestMethod -Uri $OllamaUrl -TimeoutSec 2
  $OllamaRunning = $true
} catch {
  if ($OllamaExe) {
    Write-Host "[INFO] Starting local Ollama serve on 127.0.0.1:11434..." -ForegroundColor Yellow
    Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
    try {
      $tags = Invoke-RestMethod -Uri $OllamaUrl -TimeoutSec 3
      $OllamaRunning = $true
    } catch {
      Write-Warning "[ERROR] Could not reach Ollama at $OllamaUrl"
    }
  }
}

if ($OllamaRunning) {
  $hasQwen = $tags.models | Where-Object { $_.name -eq "qwen3:4b" -or $_.name -like "qwen3:4b:*" }
  if ($hasQwen) {
    Write-Host "[OK] Ollama service running and qwen3:4b model present." -ForegroundColor Green
  } else {
    Write-Warning "[MISSING] qwen3:4b is not present in local Ollama models."
  }
}

# 6 & 8. Verify Whisper.cpp binary and model
$WhisperExe = "C:\Users\Rakesh maganageri\PARI\whisper.cpp\build\bin\Release\whisper-cli.exe"
$WhisperModel = "C:\Users\Rakesh maganageri\PARI\whisper.cpp\models\ggml-base.en.bin"
if ((Test-Path $WhisperExe) -and (Test-Path $WhisperModel)) {
  try {
    & $WhisperExe --help *> $null
    Write-Host "[OK] Whisper.cpp executable and ggml-base.en.bin verified." -ForegroundColor Green
  } catch {
    Write-Warning "[BLOCKED] Whisper.cpp exists at $WhisperExe, but Windows Application Control blocked execution. Offline SAPI fallback will handle STT."
  }
} else {
  Write-Warning "[MISSING] Whisper.cpp CLI or ggml-base.en.bin missing."
}

# 7 & 8. Verify Piper voice model and openWakeWord local models
$PiperModel = Join-Path $BackendDir "data\speech\en_US-lessac-medium.onnx"
$PiperCfg = "$PiperModel.json"
$OwwMel = Join-Path $BackendDir "data\wakeword\melspectrogram.onnx"
$OwwEmb = Join-Path $BackendDir "data\wakeword\embedding_model.onnx"
$OwwVad = Join-Path $BackendDir "data\wakeword\silero_vad.onnx"

if ((Test-Path $PiperModel) -and (Test-Path $PiperCfg)) {
  Write-Host "[OK] Piper local voice model found ($PiperModel)." -ForegroundColor Green
} else {
  Write-Warning "[MISSING] Piper voice model missing in backend\data\speech\."
}

if ((Test-Path $OwwMel) -and (Test-Path $OwwEmb) -and (Test-Path $OwwVad)) {
  Write-Host "[OK] openWakeWord ONNX + Silero VAD assets found." -ForegroundColor Green
} else {
  Write-Warning "[MISSING] openWakeWord ONNX assets missing in backend\data\wakeword\."
}

# 4. Start FastAPI backend on loopback 127.0.0.1:8000
$BackendProc = $null
try {
  $null = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
  Write-Host "[OK] FastAPI backend already running on http://127.0.0.1:8000" -ForegroundColor Green
} catch {
  Write-Host "[INFO] Starting FastAPI backend on 127.0.0.1:8000..." -ForegroundColor Cyan
  $BackendProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", "`"$BackendDir`"", "--host", "127.0.0.1", "--port", "8000" `
    -PassThru -WindowStyle Minimized
  Start-Sleep -Seconds 3
}

# Pre-warm qwen3:4b into memory offline so first PARI query is fast
if ($OllamaRunning) {
  try {
    $warmBody = '{"model":"qwen3:4b","messages":[{"role":"user","content":"ready"}],"stream":false,"think":false,"keep_alive":"30m","options":{"num_predict":4}}'
    $null = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:11434/api/chat" -ContentType "application/json" -Body $warmBody -TimeoutSec 60
    Write-Host "[OK] qwen3:4b warmed in memory (keep_alive=30m)." -ForegroundColor Green
  } catch {
    Write-Warning "[WARN] Could not pre-warm qwen3:4b: $_"
  }
}

# 5. Start local frontend (dev or built offline preview)
$FrontendPort = if ($Mode -eq "preview") { 4173 } else { 5173 }
$FrontendUrl = "http://localhost:$FrontendPort/mission-console"
$FrontendProc = $null

try {
  $null = Invoke-WebRequest -Uri "http://localhost:$FrontendPort/" -UseBasicParsing -TimeoutSec 2
  Write-Host "[OK] Frontend already serving on http://localhost:$FrontendPort/" -ForegroundColor Green
} catch {
  if ($Mode -eq "preview") {
    Write-Host "[INFO] Starting production offline preview on 127.0.0.1:4173..." -ForegroundColor Cyan
    $FrontendProc = Start-Process -FilePath "cmd.exe" `
      -ArgumentList "/c", "npx vite preview --host 127.0.0.1 --port 4173" `
      -WorkingDirectory $ProjectRoot -PassThru -WindowStyle Minimized
  } else {
    Write-Host "[INFO] Starting Vite local server on 127.0.0.1:5173..." -ForegroundColor Cyan
    $FrontendProc = Start-Process -FilePath "cmd.exe" `
      -ArgumentList "/c", "npm run dev -- --port 5173" `
      -WorkingDirectory $ProjectRoot -PassThru -WindowStyle Minimized
  }
  Start-Sleep -Seconds 3
}

@{
  backend_pid  = if ($BackendProc) { $BackendProc.Id } else { $null }
  frontend_pid = if ($FrontendProc) { $FrontendProc.Id } else { $null }
  mode         = $Mode
  started_at   = (Get-Date).ToString("o")
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

# Final health verification
try {
  $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 4
  Write-Host "[HEALTH] overall=$($health.overall_status) pari_full=$($health.pari_fully_operational) stt=$($health.speech_runtime.stt_active_engine) tts=$($health.speech_runtime.tts_active_engine)" -ForegroundColor Cyan
} catch {
  Write-Warning "[ERROR] FastAPI health endpoint unreachable after startup."
}

# 10. Open LUNAR ECHO Mission Console
if (-not $NoBrowser) {
  Start-Process $FrontendUrl
}

Write-Host "Mission Console URL: $FrontendUrl" -ForegroundColor Green
Write-Host "Stop services with: .\stop_lunar_echo.ps1" -ForegroundColor DarkGray
