"""SQLite storage (Table 3.10). Swap the connection for PostgreSQL in deployment."""
import sqlite3
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'learner', consent INTEGER NOT NULL DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT, level TEXT, position INTEGER);
CREATE TABLE IF NOT EXISTS topic_prerequisites(topic_id TEXT REFERENCES topics(id), prerequisite_id TEXT REFERENCES topics(id));
CREATE TABLE IF NOT EXISTS passages(id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id TEXT REFERENCES topics(id), text TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id TEXT REFERENCES topics(id), type TEXT, difficulty TEXT,
  stem TEXT NOT NULL, options TEXT NOT NULL, correct_option TEXT NOT NULL, explanation TEXT, source_passage_id INTEGER REFERENCES passages(id),
  support_quote TEXT, status TEXT NOT NULL DEFAULT 'approved', origin TEXT DEFAULT 'seed');
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER REFERENCES users(id), question_id INTEGER REFERENCES questions(id),
  topic_id TEXT, selected_option TEXT, is_correct INTEGER, time_taken REAL, mastery_after REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS mastery(user_id INTEGER REFERENCES users(id), topic_id TEXT REFERENCES topics(id), mastery_score REAL NOT NULL,
  last_updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, topic_id));
CREATE TABLE IF NOT EXISTS flags(id INTEGER PRIMARY KEY AUTOINCREMENT, question_id INTEGER REFERENCES questions(id), user_id INTEGER REFERENCES users(id),
  reason TEXT, status TEXT NOT NULL DEFAULT 'open', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS password_resets(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER REFERENCES users(id), token_hash TEXT NOT NULL,
  expires_at REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_attempts_user ON attempts(user_id, topic_id);
CREATE INDEX IF NOT EXISTS idx_mastery_user ON mastery(user_id, topic_id);
"""


def connect():
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)  # one connection per request, never shared
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)
