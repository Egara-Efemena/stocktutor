import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
from app import config


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'DB_PATH', str(tmp_path / 't.db'))
    monkeypatch.setattr(config, 'ADMIN_EMAIL', 'admin@test.com')
    monkeypatch.setattr(config, 'ADMIN_PASSWORD', 'AdminPass123')
    monkeypatch.setattr(config, 'LLM_API_KEY', None)
    from app.main import app
    with TestClient(app) as c:
        yield c


def register(client, email='ada@test.com', name='Ada'):
    r = client.post('/register', json={'name': name, 'email': email, 'password': 'Passw0rd!x', 'consent': True})
    assert r.status_code == 200, r.text
    return {'Authorization': 'Bearer ' + r.json()['token']}


def admin(client):
    r = client.post('/login', json={'email': 'admin@test.com', 'password': 'AdminPass123'})
    assert r.status_code == 200, r.text
    return {'Authorization': 'Bearer ' + r.json()['token']}


def answer(client, h, topic, correct=True):
    q = client.post('/quiz/next', json={'topic_id': topic}, headers=h).json()
    from app import db
    with db.connect() as conn:
        right = conn.execute('SELECT correct_option FROM questions WHERE id=?', (q['question_id'],)).fetchone()[0]
    ids = [o['id'] for o in q['options']]
    choice = right if correct else next(i for i in ids if i != right)
    r = client.post('/quiz/answer', json={'question_id': q['question_id'], 'selected_option': choice}, headers=h)
    assert r.status_code == 200, r.text
    return q, r.json()
