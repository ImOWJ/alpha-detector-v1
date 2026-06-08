@echo off
echo ========================================
echo Alpha Detector V1 Server Start
echo ========================================
echo.

echo [1/4] Killing existing processes...
taskkill /F /IM python.exe > nul 2>&1
taskkill /F /IM node.exe > nul 2>&1
echo Existing processes killed
echo.

echo [2/4] Starting backend server...
cd /d "%~dp0backend"
start "Alpha Detector Backend" cmd /k "venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8002 --log-level warning"
echo Backend server started (port 8002)
echo.

echo [3/4] Starting frontend server...
cd /d "%~dp0frontend"
start "Alpha Detector Frontend" cmd /k "npm run dev"
echo Frontend server started (port 3001)
echo.

echo [4/4] Waiting for servers...
timeout /t 5 /nobreak > nul

echo ========================================
echo All servers started!
echo Backend: http://localhost:8002
echo Frontend: http://localhost:3001
echo ========================================
echo.
pause
