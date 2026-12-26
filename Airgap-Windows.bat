@echo off
rem Airgapped Dependency - double-click to open the app (on a computer WITH internet).
rem Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight). PolyForm Noncommercial 1.0.0. No warranty.
cd /d "%~dp0"
py -3 -c "" >nul 2>nul && (py -3 airgap.py gui & goto :end)
python -c "" >nul 2>nul && (python airgap.py gui & goto :end)
echo Python is not installed. Opening the browser version instead, which does not need it.
start "" "%~dp0docs\index.html"
:end
if errorlevel 1 pause
