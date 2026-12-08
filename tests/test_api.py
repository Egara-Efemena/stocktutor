import json
from app import auth, db, llm, quiz_generator, content
from conftest import register, admin, answer

BAD, GOOD = 'x', 'y'


def test_health(client):
    assert client.get('/health').json()['status'] == 'ok'


def test_seed_bank_has_12_topics_and_36_valid_questions(client):
    with db.connect() as c:
        assert c.execute('SELECT COUNT(*) FROM topics').fetchone()[0] == 12
        assert c.execute("SELECT COUNT(*) FROM questions WHERE status='approved'").fetchone()[0] == 36


def test_register_login_and_me(client):
    h = register(client)
    assert client.get('/me', headers=h).json()['email'] == 'ada@test.com'
    assert client.post('/login', json={'email': 'ADA@test.com', 'password': 'Passw0rd!x'}).status_code == 200


def test_duplicate_email_rejected(client):
    register(client)
    r = client.post('/register', json={'name': 'B', 'email': 'ada@test.com', 'password': 'Passw0rd!x', 'consent': True})
    assert r.status_code == 409


def test_registration_requires_consent_and_valid_email(client):
    assert client.post('/register', json={'name': 'B', 'email': 'b@test.com', 'password': 'Passw0rd!x', 'consent': False}).status_code == 400
    assert client.post('/register', json={'name': 'B', 'email': 'not-an-email', 'password': 'Passw0rd!x', 'consent': True}).status_code == 400
    assert client.post('/register', json={'name': 'B', 'email': 'b@test.com', 'password': 'short', 'consent': True}).status_code == 422


def test_wrong_password_denied(client):
    register(client)
    assert client.post('/login', json={'email': 'ada@test.com', 'password': 'nope-nope'}).status_code == 401


def test_password_is_stored_as_a_salted_hash(client):
    register(client)
    with db.connect() as c:
        h = c.execute("SELECT password_hash FROM users WHERE email='ada@test.com'").fetchone()[0]
    assert h != 'Passw0rd!x' and h.startswith('$2')


def test_protected_routes_need_a_token(client):
    assert client.get('/topics').status_code == 401
    assert client.post('/quiz/next', json={'topic_id': 'markets'}).status_code == 401


def test_expired_and_tampered_tokens_are_refused(client):
    register(client)
    expired = auth.make_token(2, 'learner', hours=-1)
    assert client.get('/me', headers={'Authorization': 'Bearer ' + expired}).status_code == 401
    good = auth.make_token(2, 'learner')
    assert client.get('/me', headers={'Authorization': 'Bearer ' + good[:-3] + 'abc'}).status_code == 401


def test_learner_cannot_use_admin_routes(client):
    h = register(client)
    assert client.get('/admin/report', headers=h).status_code == 403
    assert client.post('/admin/passages', json={'topic_id': 'risk', 'text': 'x' * 30}, headers=h).status_code == 403


def test_topics_listing_and_first_recommendation(client):
    h = register(client)
    d = client.get('/topics', headers=h).json()
    assert len(d['topics']) == 12 and d['recommendation'] == {**d['recommendation'], 'action': 'start', 'topic': 'markets'}


def test_lesson_returns_approved_passages(client):
    h = register(client)
    d = client.get('/topics/risk/lesson', headers=h).json()
    assert d['passages'] and 'legitimate investment' in d['passages'][0]['text']
    assert client.get('/topics/nope/lesson', headers=h).status_code == 404


def test_quiz_does_not_reveal_the_answer(client):
    h = register(client)
    q = client.post('/quiz/next', json={'topic_id': 'risk'}, headers=h).json()
    text = json.dumps(q)
    assert 'correct_option' not in text and 'misconception' not in text and 'explanation' not in text
    assert len(q['options']) == 4


def test_mastery_updates_follow_the_bkt_formula_with_item_type_guess(client):
    """Each stored update equals the BKT formula, using the guess value for the item type that was served."""
    from app.bkt import update_mastery, DEFAULT
    h = register(client)
    p = DEFAULT.p_init
    for c in [True, True, False, True, True, True]:
        q, r = answer(client, h, 'markets', c)
        p = update_mastery(p, c, qtype=q['type'])
        assert abs(r['mastery_after'] - round(p, 3)) < 1e-9
    with db.connect() as cn:
        assert cn.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 6


def test_worked_example_for_multiple_choice_items():
    """Table 4.7: correct, correct, wrong, correct, correct, correct (multiple-choice items)."""
    from app.bkt import update_mastery, DEFAULT
    p, got = DEFAULT.p_init, []
    for c in [True, True, False, True, True, True]:
        p = update_mastery(p, c)
        got.append(round(p, 3))
    assert got == [0.666, 0.896, 0.604, 0.869, 0.966, 0.992]


def test_wrong_answer_gives_explanation_source_and_misconception_for_multiple_choice(client):
    h = register(client)
    for _ in range(6):
        q, r = answer(client, h, 'markets', False)
        assert r['correct'] is False and r['explanation'] and r['source']
        # true/false items carry no misconception label; multiple-choice items always do
        assert bool(r['misconception']) == (q['type'] == 'multiple_choice')


def test_invalid_option_rejected(client):
    h = register(client)
    q = client.post('/quiz/next', json={'topic_id': 'markets'}, headers=h).json()
    assert client.post('/quiz/answer', json={'question_id': q['question_id'], 'selected_option': 'Z'}, headers=h).status_code == 400


def test_difficulty_follows_mastery(client):
    h = register(client)
    assert client.post('/quiz/next', json={'topic_id': 'orders'}, headers=h).json()['target_difficulty'] == 'easy'
    answer(client, h, 'orders', True); answer(client, h, 'orders', True)
    assert client.post('/quiz/next', json={'topic_id': 'orders'}, headers=h).json()['target_difficulty'] == 'hard'


def test_weak_prerequisite_triggers_revision_advice(client):
    h = register(client)
    _, r = answer(client, h, 'diversification', False)
    assert r['recommendation']['action'] == 'revise_prerequisite' and r['recommendation']['topic'] == 'risk'


def test_progress_dashboard(client):
    h = register(client)
    answer(client, h, 'markets', True); answer(client, h, 'markets', False)
    d = client.get('/progress', headers=h).json()
    assert d['attempts'] == 2 and d['correct'] == 1 and len(d['history']) == 2


def test_flagged_question_is_withdrawn_then_restored_by_admin(client):
    h, a = register(client), admin(client)
    q = client.post('/quiz/next', json={'topic_id': 'pe'}, headers=h).json()
    assert client.post('/flags', json={'question_id': q['question_id'], 'reason': 'unclear'}, headers=h).status_code == 200
    with db.connect() as c:
        assert c.execute('SELECT status FROM questions WHERE id=?', (q['question_id'],)).fetchone()[0] == 'flagged'
    fl = client.get('/admin/flags', headers=a).json()
    assert fl[0]['reason'] == 'unclear'
    assert client.patch(f"/admin/flags/{fl[0]['id']}", json={'action': 'restore'}, headers=a).status_code == 200
    with db.connect() as c:
        assert c.execute('SELECT status FROM questions WHERE id=?', (q['question_id'],)).fetchone()[0] == 'approved'


def test_advice_requests_are_declined_but_lesson_questions_answered(client):
    h = register(client)
    r = client.post('/ask', json={'question': 'Which stock should I buy this week?'}, headers=h).json()
    assert r['declined'] is True and 'cannot give investment advice' in r['answer']
    r = client.post('/ask', json={'question': 'What is diversification?'}, headers=h).json()
    assert r['declined'] is False and r['sources'] and 'spreading money' in r['answer']


def test_admin_passage_must_be_approved_before_use(client):
    h, a = register(client), admin(client)
    text = 'Treasury bills are short-term government securities sold at a discount.'
    pid = client.post('/admin/passages', json={'topic_id': 'securities', 'text': text}, headers=a).json()['id']
    assert text not in json.dumps(client.get('/topics/securities/lesson', headers=h).json())
    client.patch(f'/admin/passages/{pid}/approve', headers=a)
    assert text in json.dumps(client.get('/topics/securities/lesson', headers=h).json())
    assert 'Treasury' in client.post('/ask', json={'question': 'What are treasury bills?'}, headers=h).json()['answer']


def test_injection_strings_are_harmless(client):
    assert client.post('/login', json={'email': "' OR 1=1 --", 'password': "' OR '1'='1"}).status_code == 401
    h = register(client, 'x@test.com', "x'); DROP TABLE users;--")
    assert client.get('/me', headers=h).json()['name'] == "x'); DROP TABLE users;--"
    with db.connect() as c:
        assert c.execute('SELECT COUNT(*) FROM users').fetchone()[0] >= 2


def test_delete_account_removes_learning_data(client):
    h = register(client)
    answer(client, h, 'markets', True)
    assert client.delete('/me', headers=h).json() == {'deleted': True}
    with db.connect() as c:
        assert c.execute('SELECT COUNT(*) FROM attempts').fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM users WHERE email='ada@test.com'").fetchone()[0] == 0


def test_questions_still_served_when_llm_is_unavailable(client):
    """TC16: the stored bank is the fallback; markets has only two stored questions."""
    h = register(client)
    for _ in range(6):
        assert client.post('/quiz/next', json={'topic_id': 'markets'}, headers=h).status_code == 200


def _llm_question(passage_id, quote='Companies sell shares to raise money to grow'):
    return {'stem': 'What do companies do with the money raised from selling shares?', 'type': 'multiple_choice',
            'options': [{'id': 'A', 'text': 'Use it to grow', 'misconception': None},
                        {'id': 'B', 'text': 'Hand it to the exchange', 'misconception': 'confuses the exchange with the company'},
                        {'id': 'C', 'text': 'Repay every investor at once', 'misconception': 'believes share money is a loan'},
                        {'id': 'D', 'text': 'Keep it as a dividend only', 'misconception': 'confuses raising money with paying dividends'}],
            'correct_option': 'A', 'explanation': 'Companies sell shares to raise money to grow.',
            'source_passage_id': passage_id, 'support_quote': quote}


def test_llm_generated_question_is_validated_then_stored(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, 'LLM_API_KEY', 'test-key')
    with db.connect() as c:
        pid = c.execute("SELECT id FROM passages WHERE topic_id='markets'").fetchone()[0]
        monkeypatch.setattr(llm, 'generate_question', lambda *a: _llm_question(pid))
        monkeypatch.setattr(llm, 'supports', lambda *a: True)
        q = quiz_generator.generate_and_store(c, 'markets', 'hard')
        assert q and q['origin'] == 'llm' and q['difficulty'] == 'hard'


def test_ungrounded_or_unsupported_llm_questions_are_rejected(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, 'LLM_API_KEY', 'test-key')
    with db.connect() as c:
        pid = c.execute("SELECT id FROM passages WHERE topic_id='markets'").fetchone()[0]
        monkeypatch.setattr(llm, 'supports', lambda *a: True)
        monkeypatch.setattr(llm, 'generate_question', lambda *a: _llm_question(pid, quote='Shares always double in a year'))
        assert quiz_generator.generate_and_store(c, 'markets', 'hard') is None
        monkeypatch.setattr(llm, 'generate_question', lambda *a: _llm_question(pid))
        monkeypatch.setattr(llm, 'supports', lambda *a: False)
        assert quiz_generator.generate_and_store(c, 'markets', 'hard') is None
        monkeypatch.setattr(llm, 'generate_question', lambda *a: None)
        assert quiz_generator.generate_and_store(c, 'markets', 'hard') is None


def test_llm_json_parsing_handles_code_fences():
    assert llm.parse_json('```json\n{"a": 1}\n```') == {'a': 1}
    assert llm.parse_json('not json') is None


def test_security_headers_and_ui_are_served(client):
    r = client.get('/')
    assert r.status_code == 200 and 'StockTutor' in r.text
    assert r.headers['x-frame-options'] == 'DENY' and "script-src 'self'" in r.headers['content-security-policy']
    assert client.get('/static/app.js').status_code == 200


def test_database_connection_works_when_requests_run_in_different_threads(client):
    """Regression: the admin page fires three requests at once and crashed with a SQLite thread error."""
    import threading
    h, a = register(client), admin(client)
    results = []
    def call(path):
        results.append(client.get(path, headers=a).status_code)
    ts = [threading.Thread(target=call, args=(p,)) for p in ('/admin/passages', '/admin/flags', '/admin/report') * 4]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert results == [200] * 12


def test_true_false_questions_are_served_scored_and_keep_their_order(client):
    h = register(client)
    with db.connect() as c:
        row = c.execute("SELECT id FROM questions WHERE topic_id='risk' AND type='true_false'").fetchone()
        assert c.execute("SELECT COUNT(*) FROM questions WHERE type='true_false'").fetchone()[0] == 6
    wrong = client.post('/quiz/answer', json={'question_id': row['id'], 'selected_option': 'A'}, headers=h).json()
    right = client.post('/quiz/answer', json={'question_id': row['id'], 'selected_option': 'B'}, headers=h).json()
    assert wrong['correct'] is False and right['correct'] is True and right['correct_text'] == 'False'
    for _ in range(40):
        q = client.post('/quiz/next', json={'topic_id': 'dividends'}, headers=h).json()
        if q['type'] == 'true_false':
            assert [o['text'] for o in q['options']] == ['True', 'False']
            return
    raise AssertionError('no true/false question was served for dividends')


def test_login_is_limited_after_repeated_failures_and_a_good_login_still_works_before_that(client):
    from app import main
    main._fails.clear()
    register(client)
    for _ in range(5):
        assert client.post('/login', json={'email': 'ada@test.com', 'password': 'wrong-pass-1'}).status_code == 401
    assert client.post('/login', json={'email': 'ada@test.com', 'password': 'Passw0rd!x'}).status_code == 429
    main._fails.clear()
    assert client.post('/login', json={'email': 'ada@test.com', 'password': 'Passw0rd!x'}).status_code == 200


def test_password_reset_flow_changes_the_password_once(client, monkeypatch):
    from app import main
    main._fails.clear()
    register(client)
    sent = {}
    monkeypatch.setattr(main, 'deliver_reset', lambda email, token: sent.update(email=email, token=token))
    r = client.post('/password-reset/request', json={'email': 'ada@test.com'})
    assert r.status_code == 200 and sent['email'] == 'ada@test.com'
    ok = client.post('/password-reset/confirm', json={'token': sent['token'], 'new_password': 'NewPassw0rd!'})
    assert ok.status_code == 200
    assert client.post('/login', json={'email': 'ada@test.com', 'password': 'Passw0rd!x'}).status_code == 401
    assert client.post('/login', json={'email': 'ada@test.com', 'password': 'NewPassw0rd!'}).status_code == 200
    again = client.post('/password-reset/confirm', json={'token': sent['token'], 'new_password': 'Another1234!'})
    assert again.status_code == 400  # a token works only once


def test_password_reset_does_not_reveal_whether_an_email_exists_and_rejects_bad_or_expired_tokens(client, monkeypatch):
    from app import main
    register(client)
    sent = {}
    monkeypatch.setattr(main, 'deliver_reset', lambda email, token: sent.update(token=token))
    a = client.post('/password-reset/request', json={'email': 'ada@test.com'}).json()
    b = client.post('/password-reset/request', json={'email': 'nobody@test.com'}).json()
    assert a == b
    assert client.post('/password-reset/confirm', json={'token': 'not-a-real-token-value', 'new_password': 'NewPassw0rd!'}).status_code == 400
    real = main.time.time()
    monkeypatch.setattr(main.time, 'time', lambda: real + 3600)
    assert client.post('/password-reset/confirm', json={'token': sent['token'], 'new_password': 'NewPassw0rd!'}).status_code == 400
