@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\activate.bat" (
    echo Virtual environment not found. Run: python -m venv venv
    exit /b 1
)
call venv\Scripts\activate
pip install -q fastapi "uvicorn[standard]" 2>nul
echo.
echo  LinkedIn Post Writer Chat Board
echo  Open in browser: http://127.0.0.1:8000
echo.
uvicorn chat_server:app --host 127.0.0.1 --port 8000
