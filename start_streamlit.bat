@echo off
cd /d "%~dp0"
if not exist backend\.venv\Scripts\python.exe (python -m venv backend\.venv || goto :error)
backend\.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :error
if not exist backend\.env (
  copy backend\.env.example backend\.env >nul
  echo Add your two API keys in Notepad, save, then run this again.
  notepad backend\.env
  pause
  exit /b 0
)
cd backend
.venv\Scripts\python.exe -m selah setup || goto :error
cd ..
backend\.venv\Scripts\python.exe -m streamlit run streamlit_app.py --server.address 127.0.0.1
pause
exit /b 0
:error
echo Something failed. See the message above.
pause
exit /b 1
