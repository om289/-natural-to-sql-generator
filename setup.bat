@echo off
title SQL Query Generator Studio - Setup
echo ==========================================================
echo       SQL Query Generator Studio Setup Utility
echo ==========================================================
echo.

:: Check Python installation
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not added to your system PATH.
    echo Please install Python 3.9+ and try again.
    pause
    exit /b 1
)

:: Create Virtual Environment
echo [INFO] Creating Python virtual environment in .venv...
python -m venv .venv
if %errorlevel% neq 0 (
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)

:: Upgrade Pip & Install Requirements
echo [INFO] Upgrading pip in the virtual environment...
.venv\Scripts\python.exe -m pip install --upgrade pip

echo [INFO] Installing project dependencies...
.venv\Scripts\pip.exe install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies from requirements.txt.
    pause
    exit /b 1
)

:: Environment Setup
if not exist .env (
    echo [INFO] Creating .env file from .env.example...
    copy .env.example .env >nul
) else (
    echo [INFO] .env file already exists. Skipping copying.
)

echo.
echo ==========================================================
echo   Setup Complete!
echo ==========================================================
echo.
echo   To get started:
echo   1. Open the '.env' file in a text editor.
echo   2. Set your API keys (e.g. GEMINI_API_KEY, ANTHROPIC_API_KEY).
echo   3. Start the FastAPI backend by running: run_server.bat
echo   4. Open 'frontend/index.html' in your web browser.
echo.
pause
