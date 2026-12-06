@echo off
setlocal
cd /d "%~dp0"

set "BACKEND_PORT=8000"
set "STREAMLIT_PORT=8501"
set "C_TUTOR_API_BASE=http://127.0.0.1:%BACKEND_PORT%"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" -c "import fastapi, uvicorn, streamlit, httpx" >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Missing dependencies. Run:
  echo   %PY% -m pip install -r requirements.txt
  pause
  exit /b 1
)

if not exist "logs" mkdir "logs"

echo [1/2] Starting FastAPI backend on http://127.0.0.1:%BACKEND_PORT%
start "C Tutor API" /min cmd /c "%PY% -m uvicorn main:app --host 127.0.0.1 --port %BACKEND_PORT% --log-level info > logs\backend.log 2>&1"

echo Waiting for backend...
timeout /t 3 /nobreak >nul

echo [2/2] Starting Streamlit frontend on http://127.0.0.1:%STREAMLIT_PORT%
echo      API docs: http://127.0.0.1:%BACKEND_PORT%/docs
echo.
"%PY%" -m streamlit run frontend\app.py --server.address 127.0.0.1 --server.port %STREAMLIT_PORT% --server.headless true --browser.gatherUsageStats false

taskkill /FI "WINDOWTITLE eq C Tutor API*" /T /F >nul 2>&1
endlocal
