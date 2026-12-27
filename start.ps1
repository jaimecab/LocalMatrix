# LocalMatrix Windows Launcher (PowerShell 5.1+ compatible, UTF-8 without BOM)
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDist = Join-Path $Root "frontend\dist"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$Port = 8420
$Url = "http://127.0.0.1:$Port"

Write-Host "=== LocalMatrix — Air-Gapped Document Intelligence ===" -ForegroundColor Yellow

# 1. Create Python venv if missing (skip Microsoft Store WindowsApps alias stub)
if (-not (Test-Path $VenvPython)) {
    Write-Host "[1/3] Creating Python virtual environment..." -ForegroundColor Cyan
    $SysPy = Get-Command python -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch "WindowsApps" } | Select-Object -First 1
    if ($SysPy) {
        & $SysPy.Source -m venv (Join-Path $BackendDir ".venv")
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv (Join-Path $BackendDir ".venv")
    } else {
        throw "Python 3.11+ not found (Microsoft Store alias is not a Python runtime). Install from python.org."
    }
    & $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt")
}

# 2. Build frontend if dist missing
if (-not (Test-Path (Join-Path $FrontendDist "index.html"))) {
    Write-Host "[2/3] Building frontend bundle (offline PDF.js worker included)..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend")
    npm install
    npm run build
    Pop-Location
}

# 3. Check demo PDFs
$DemoContracts = Join-Path $Root "demo_docs\contracts"
if (-not (Test-Path $DemoContracts)) {
    Write-Host "[*] Generating demo PDF packs..." -ForegroundColor Cyan
    & $VenvPython (Join-Path $BackendDir "scripts\generate_demo_pdfs.py")
}

Write-Host "[3/3] Starting LocalMatrix on $Url (100% Local / Air-Gap ON by default)" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor DarkGray

Start-Process $Url
Push-Location $BackendDir
try {
    & $VenvPython -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
