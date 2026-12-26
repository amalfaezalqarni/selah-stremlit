@echo off
rem Starts SELAH on Windows. Safe to run again any time.
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe (python -m venv .venv || goto :error)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :error
if not exist .env (
  copy .env.example .env >nul
  echo Created backend\.env - add your two API keys in Notepad, save, then run this again.
  notepad .env
  pause
  exit /b 0
)
.venv\Scripts\python.exe -m selah setup || goto :error
echo Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop.
.venv\Scripts\python.exe -m selah serve
pause
exit /b 0
:error
echo Something failed. See the message above.
pause
exit /b 1
