@echo off
REM Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
rem Double-click to start the prototype on Windows. It opens in your web browser.
rem If Windows shows a security warning the first time, choose More info, then Run anyway.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PY="

py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto run

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto run

python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python3"
if defined PY goto run

echo Python 3.9 or later is needed to run the prototype - nothing else is.
echo Opening https://www.python.org/downloads/windows/
echo Install it with "Add python.exe to PATH" ticked, then double-click this file again.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1

:run
%PY% launch_prototype.py %*
if errorlevel 1 (
  echo.
  echo Something went wrong - see the messages above.
  pause
)
endlocal
