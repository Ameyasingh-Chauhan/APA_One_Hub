# Start the APA One Hub backend (:8000) and frontend (:5173) on Windows PowerShell.
# Each server opens in its own window; close the windows to stop them.
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$Backend = Join-Path $Root 'backend'
if (-not (Test-Path (Join-Path $Backend '.venv'))) {
  Write-Host '> creating backend virtualenv'
  python -m venv (Join-Path $Backend '.venv')
  & (Join-Path $Backend '.venv\Scripts\python.exe') -m pip install -q -r (Join-Path $Backend 'requirements.txt')
}
if (-not (Test-Path (Join-Path $Backend '.env'))) {
  Copy-Item (Join-Path $Backend '.env.example') (Join-Path $Backend '.env')
}
if (-not (Test-Path (Join-Path $Root 'vertex-key.json'))) {
  Write-Warning 'vertex-key.json not found in project root - extraction will run in fallback mode'
}

$Frontend = Join-Path $Root 'frontend'
if (-not (Test-Path (Join-Path $Frontend 'node_modules'))) {
  Write-Host '> installing frontend packages'
  Push-Location $Frontend; npm install --no-audit --no-fund; Pop-Location
}

Start-Process powershell -WorkingDirectory $Backend -ArgumentList '-NoExit', '-Command', '.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000'
Start-Process powershell -WorkingDirectory $Frontend -ArgumentList '-NoExit', '-Command', 'npm run dev'
Write-Host '> backend  http://localhost:8000/api/health'
Write-Host '> frontend http://localhost:5173'
