@echo off
setlocal EnableExtensions
echo ========================================
echo Alpha Detector V1 Server Stop
echo ========================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='SilentlyContinue';" ^
  "$ports=8002,3001;" ^
  "foreach($port in $ports){" ^
  "  $conns=Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue;" ^
  "  if($conns){" ^
  "    $conns | ForEach-Object { Write-Host ('Stopping port ' + $port + ' PID ' + $_.OwningProcess); Stop-Process -Id $_.OwningProcess -Force }" ^
  "  } else { Write-Host ('Port ' + $port + ' - not running') }" ^
  "};" ^
  "Get-Process cmd -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like 'Alpha Detector Backend*' -or $_.MainWindowTitle -like 'Alpha Detector Frontend*' } | ForEach-Object { Write-Host ('Closing window: ' + $_.MainWindowTitle); Stop-Process -Id $_.Id -Force }"

echo.
echo ========================================
echo Stop complete
echo ========================================
echo.
pause
