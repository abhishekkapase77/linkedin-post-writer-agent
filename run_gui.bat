@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\activate.bat" (
    echo Virtual environment not found. Run: python -m venv venv
    exit /b 1
)
call venv\Scripts\activate
pip install -q streamlit 2>nul
streamlit run app.py
