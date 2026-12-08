#!/bin/bash
cd "$(dirname "$0")"
python3 -m pip install -r requirements.txt
export ITS_SECRET=change-this-to-any-long-text-2026 ITS_ADMIN_EMAIL=admin@example.com ITS_ADMIN_PASSWORD=Admin12345
echo "Open http://127.0.0.1:8000  (admin: admin@example.com / Admin12345)"
(sleep 3; open http://127.0.0.1:8000 2>/dev/null || xdg-open http://127.0.0.1:8000 2>/dev/null) &
python3 -m uvicorn app.main:app --port 8000
