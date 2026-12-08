@echo off
echo Make sure START_WINDOWS.bat is already running in another window.
echo Installing the test tool (first time only)...
python -m pip install playwright
if not exist shots mkdir shots
set BROWSER=msedge
python tests\ui_check.py http://127.0.0.1:8000 admin@example.com Admin12345 shots
echo.
echo Done. Take a screenshot of the PASS/FAIL list above and send it.
pause
