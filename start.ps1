# LocalMatrix Windows Launcher (PowerShell 5.1+ compatible, UTF-8 without BOM)
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDist = Join-Path $Root "frontend\dist"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$Port = 8420
$Url = "http://127.0.0.1:$Port"

Write-Host "=== LocalMatrix — Air-Gapped Document Intelligence ===" -ForegroundColor Yellow

# 1. Create Python venv if missing (skip Microsoft Store WindowsApps alias stub, require >=3.11)
if (-not (Test-Path $VenvPython)) {
    Write-Host "[1/3] Creating Python virtual environment..." -ForegroundColor Cyan
    $SysPy = Get-Command python -CommandType Application -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -and $_.Source -notmatch "WindowsApps" } |
        Select-Object -First 1
    if ($SysPy) {
        & $SysPy.Source -m venv (Join-Path $BackendDir ".venv")
    } elseif (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
        py -3 -m venv (Join-Path $BackendDir ".venv")
    } else {
        throw "Python 3.11+ not found (Microsoft Store alias is not a Python runtime). Install from python.org."
    }
    if ($LASTEXITCODE -ne 0) { throw "Failed to create Python virtual environment." }
    & $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Failed to install backend requirements." }
} else {
    $ReqFile = Join-Path $BackendDir "requirements.txt"
    $StampFile = Join-Path $BackendDir ".venv\.lm_req_hash"
    $CurHash = (Get-FileHash $ReqFile -Algorithm SHA256).Hash
    if (-not (Test-Path $StampFile) -or (Get-Content $StampFile -Raw).Trim() -ne $CurHash) {
        Write-Host "[1/3] Updating backend dependencies..." -ForegroundColor Cyan
        & $VenvPython -m pip install -r $ReqFile
        if ($LASTEXITCODE -ne 0) { throw "Failed to update backend requirements." }
        [System.IO.File]::WriteAllText($StampFile, $CurHash, [System.Text.UTF8Encoding]::new($false))
    }
}

# 2. Build frontend if dist missing
if (-not (Test-Path (Join-Path $FrontendDist "index.html"))) {
    Write-Host "[2/3] Building frontend bundle (offline PDF.js worker included)..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend")
    npm install
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "npm install failed." }
    npm run build
    if ($LASTEXITCODE -ne 0) { Pop-Location; throw "npm run build failed." }
    Pop-Location
}

# 3. Check demo PDFs
$DemoContracts = Join-Path $Root "demo_docs\contracts"
if (-not (Test-Path $DemoContracts)) {
    Write-Host "[*] Generating demo PDF packs..." -ForegroundColor Cyan
    & $VenvPython (Join-Path $BackendDir "scripts\generate_demo_pdfs.py")
    if ($LASTEXITCODE -ne 0) { throw "Failed to generate demo PDFs." }
}

Write-Host "[3/3] Starting LocalMatrix on $Url (100% Local / Air-Gap ON by default)" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor DarkGray

Start-Job -ScriptBlock {
    param($u)
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 400
        try {
            $r = Invoke-WebRequest -Uri "$u/api/health" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) { Start-Process $u; break }
        } catch {}
    }
} -ArgumentList $Url | Out-Null

Push-Location $BackendDir
try {
    & $VenvPython -m uvicorn app.main:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
