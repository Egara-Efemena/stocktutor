"""Settings read from environment variables so secrets never live in code."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get('ITS_DB', str(BASE / 'its.db'))
SECRET = os.environ.get('ITS_SECRET', 'dev-secret-change-me')
TOKEN_HOURS = int(os.environ.get('ITS_TOKEN_HOURS', '8'))
ADMIN_EMAIL = os.environ.get('ITS_ADMIN_EMAIL')
ADMIN_PASSWORD = os.environ.get('ITS_ADMIN_PASSWORD')
LLM_API_KEY = os.environ.get('LLM_API_KEY')
LLM_MODEL = os.environ.get('LLM_MODEL', 'claude-sonnet-5-5')
LLM_TEMPERATURE = os.environ.get('LLM_TEMPERATURE')
LLM_TIMEOUT = float(os.environ.get('LLM_TIMEOUT', '20'))
