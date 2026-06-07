@echo off
title SQL Query Generator Studio - Server
echo ==========================================================
echo       Starting SQL Query Generator Backend Server
echo ==========================================================
echo.

if not exist .venv (
    echo [ERROR] Virtual environment (.venv) not found.
    echo Please run 'setup.bat' first to install dependencies.
    pause
    exit /b 1
)

echo [INFO] Starting FastAPI application on http://127.0.0.1:8000
.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload
if %errorlevel% neq 0 (
    echo [ERROR] Server crashed or failed to start.
    pause
)
