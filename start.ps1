# MARK - Autonomous AI Desktop Companion (PowerShell Launcher)
$Host.UI.RawUI.WindowTitle = "MARK - Autonomous AI Desktop Companion"

Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host "               MARK - AI Desktop Companion (Windows)                 " -ForegroundColor White
Write-Host "=====================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Python is not installed or not in your PATH!" -ForegroundColor Red
    Write-Host "Please install Python 3.10+ from https://www.python.org and check 'Add Python to PATH'."
    Read-Host "Press Enter to exit..."
    exit 1
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

# 2. Check virtual environment
$VenvActivate = Join-Path $ScriptDir ".venv\Scripts\Activate.ps1"
if (-not (Test-Path $VenvActivate)) {
    Write-Host "[SETUP] Creating Python virtual environment in .venv..." -ForegroundColor Yellow
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create virtual environment." -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
}

# 3. Activate virtual environment
& $VenvActivate

# 4. Check dependencies
python -c "import PyQt6, google.genai" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[SETUP] Installing dependencies from requirements.txt..." -ForegroundColor Yellow
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to install dependencies." -ForegroundColor Red
        Read-Host "Press Enter to exit..."
        exit 1
    }
}

# 5. Auto-copy api_keys.json.example if api_keys.json is missing
$ConfigPath = Join-Path $ScriptDir "config\api_keys.json"
$ExamplePath = Join-Path $ScriptDir "config\api_keys.json.example"
if (-not (Test-Path $ConfigPath)) {
    if (Test-Path $ExamplePath) {
        Copy-Item -Path $ExamplePath -Destination $ConfigPath -Force
        Write-Host "[INFO] Created config\api_keys.json from template." -ForegroundColor Green
    }
}

# 6. Launch MARK
Write-Host "[START] Launching MARK..." -ForegroundColor Green
Write-Host ""
python main.py $args
if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[NOTICE] MARK exited with code $LASTEXITCODE." -ForegroundColor Yellow
    Read-Host "Press Enter to exit..."
}
