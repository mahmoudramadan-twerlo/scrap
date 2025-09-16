# start.bat - Windows startup script
@echo off
title FastAPI Web Scraper

echo FastAPI Web Scraper - Startup Script
echo ======================================

REM Check Python version
python --version >nul 2>&1
if errorlevel 1 (
    echo Error: Python not found. Please install Python 3.8+
    pause
    exit /b 1
)

echo Python found

REM Create virtual environment if it doesn't exist
if not exist venv (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Install/upgrade dependencies
echo Installing dependencies...
pip install --upgrade pip
pip install -r requirements.txt

REM Create necessary directories
echo Creating directories...
if not exist scraped_content mkdir scraped_content
if not exist markdown_output mkdir markdown_output
if not exist vector_db mkdir vector_db
if not exist uploads mkdir uploads
if not exist logs mkdir logs

REM Check if main.py exists
if not exist main.py (
    echo Error: main.py not found. Please ensure all files are in the project directory.
    pause
    exit /b 1
)

REM Start the server
echo Starting FastAPI server...
echo Dashboard: http://localhost:8000
echo API Docs: http://localhost:8000/docs
echo Press Ctrl+C to stop
echo ======================================

uvicorn main:app --host 0.0.0.0 --port 8000 --reload

pause