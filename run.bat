@echo off
REM Start the YouTube Converter on Windows.
cd /d "%~dp0"

if not exist .venv (
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\pip.exe install -r requirements.txt
)

.venv\Scripts\uvicorn.exe backend.app:app --host 0.0.0.0 --port 8000 %*
