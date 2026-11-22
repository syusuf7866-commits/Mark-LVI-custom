@echo off
setlocal enabledelayedexpansion

title MARK - Autonomous AI Desktop Companion

echo =====================================================================
echo                MARK - AI Desktop Companion (Windows)
echo =====================================================================
echo.

:: 1. Check Python installation
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not added to your Windows PATH!
    echo Please install Python 3.10, 3.11, or 3.12 from python.org
    echo Make sure to check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

:: 2. Check and initialize virtual environment
if not exist ".venv\Scripts\activate.bat" (
    echo [SETUP] Creating Python virtual environment in .venv...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

:: 3. Activate virtual environment
call .venv\Scripts\activate.bat

:: 4. Ensure dependencies are installed
python -c "import PyQt6, google.genai" >nul 2>nul
if %errorlevel% neq 0 (
    echo [SETUP] Installing required dependencies from requirements.txt...
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install dependencies. Please check your internet connection.
        pause
        exit /b 1
    )
)

:: 5. Auto-copy api_keys.json.example if api_keys.json is missing
if not exist "config\api_keys.json" (
    if exist "config\api_keys.json.example" (
        copy /Y "config\api_keys.json.example" "config\api_keys.json" >nul
        echo [INFO] Created config\api_keys.json from template.
    )
)

:: 6. Launch MARK
echo [START] Launching MARK...
echo.
python main.py %*
if %errorlevel% neq 0 (
    echo.
    echo [NOTICE] MARK exited with code %errorlevel%.
    pause
)
