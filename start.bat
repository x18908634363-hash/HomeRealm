@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
  py -3 start.py %*
  goto :done
)
where python >nul 2>nul
if not errorlevel 1 (
  python start.py %*
  goto :done
)
echo.
echo Python 3 was not found.
echo Install Python 3.9+ from https://www.python.org/downloads/ and run this file again.
echo The local app needs no pip packages.
echo.
pause
goto :eof
:done
if errorlevel 1 pause
