@echo off
echo Installing needed pieces (first time only)...
python -m pip install -r requirements.txt
set ITS_SECRET=change-this-to-any-long-text-2026
set ITS_ADMIN_EMAIL=admin@example.com
set ITS_ADMIN_PASSWORD=Admin12345
echo.
echo Opening StockTutor at http://127.0.0.1:8000  (leave this window open)
echo Admin login: admin@example.com / Admin12345
start http://127.0.0.1:8000
python -m uvicorn app.main:app --port 8000
pause
