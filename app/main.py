"""FastAPI application: routes for learners and administrators (Table 4.6)."""
import hashlib, json, logging, re, secrets, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import config, db, auth, content, retrieval, quiz_generator, feedback
from .bkt import update_mastery, difficulty_for, is_mastered, DEFAULT
from .recommender import recommend, recommend_next

log = logging.getLogger('its')
MAX_FAILS, FAIL_WINDOW, RESET_MINUTES = 5, 600, 30
_fails: dict = {}  # email -> list of failure times (in memory; cleared on restart)
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
ADVICE = [re.compile(p, re.I) for p in (
    r'\bshould i (buy|sell|invest|put|hold)', r'\bwhat (stocks?|shares?) (should|to|do) .*(buy|sell|invest)',
    r'\b(best|top|good|hot) (stocks?|shares?)\b', r'\b(stock|share) tips?\b',
    r'\b(will|is) .*\b(go up|rise|fall|drop|crash|double)\b', r'\bpredict')]
NOTICE = 'This system is for education only. It does not give investment advice.'


@asynccontextmanager
async def lifespan(app):
    if config.SECRET == 'dev-secret-change-me':
        log.warning('ITS_SECRET is not set: using the development secret. Set ITS_SECRET before any real use.')
    db.init_db()
    with db.connect() as c:
        content.seed(c)
    yield


app = FastAPI(title='AI-Based Intelligent Tutoring System for Stock Market Education', lifespan=lifespan)


@app.middleware('http')
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'DENY'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    if not request.url.path.startswith(('/docs', '/redoc', '/openapi')):
        resp.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
    return resp


def get_db():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def current_user(authorization: str | None = Header(default=None), conn=Depends(get_db)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Please log in.')
    payload = auth.verify_token(authorization[7:])
    if not payload:
        raise HTTPException(401, 'Session expired. Please log in again.')
    row = conn.execute('SELECT * FROM users WHERE id=?', (payload['uid'],)).fetchone()
    if not row:
        raise HTTPException(401, 'Account not found.')
    return dict(row)


def admin_only(user=Depends(current_user)):
    if user['role'] != 'admin':
        raise HTTPException(403, 'Administrator access only.')
    return user


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=120)
    password: str = Field(min_length=8, max_length=72)
    consent: bool


class LoginIn(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=72)


class ResetRequestIn(BaseModel):
    email: str = Field(max_length=120)


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)


class QuizNextIn(BaseModel):
    topic_id: str


class AnswerIn(BaseModel):
    question_id: int
    selected_option: str = Field(max_length=4)
    time_taken: float | None = None


class FlagIn(BaseModel):
    question_id: int
    reason: str = Field(min_length=1, max_length=300)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=300)


class PassageIn(BaseModel):
    topic_id: str
    text: str = Field(min_length=20, max_length=2000)


class ResolveIn(BaseModel):
    action: str


def user_out(u):
    return {'id': u['id'], 'name': u['name'], 'email': u['email'], 'role': u['role']}


def mastery_map(conn, uid):
    return {r['topic_id']: r['mastery_score'] for r in conn.execute('SELECT topic_id, mastery_score FROM mastery WHERE user_id=?', (uid,))}


def prereq_map(conn):
    d = {r['id']: [] for r in conn.execute('SELECT id FROM topics')}
    for r in conn.execute('SELECT topic_id, prerequisite_id FROM topic_prerequisites'):
        d[r['topic_id']].append(r['prerequisite_id'])
    return d


def topic_row(conn, tid):
    row = conn.execute('SELECT * FROM topics WHERE id=?', (tid,)).fetchone()
    if not row:
        raise HTTPException(404, 'Topic not found.')
    return row


def describe(conn, rec):
    if rec.get('topic'):
        rec['topic_title'] = conn.execute('SELECT title FROM topics WHERE id=?', (rec['topic'],)).fetchone()['title']
    a = rec['action']
    rec['message'] = {
        'revise_prerequisite': f"Revise \u2018{rec.get('topic_title')}\u2019 first. It supports this topic.",
        'practise': f"Keep practising this topic at {rec.get('difficulty')} level.",
        'advance': f"Well done. Move on to \u2018{rec.get('topic_title')}\u2019.",
        'start': f"Start with \u2018{rec.get('topic_title')}\u2019.",
        'course_complete': 'You have mastered every topic. Revise any topic to keep it fresh.'}[a]
    return rec


@app.get('/health')
def health():
    return {'status': 'ok', 'llm_configured': bool(config.LLM_API_KEY), 'notice': NOTICE}


@app.post('/register')
def register(body: RegisterIn, conn=Depends(get_db)):
    if not body.consent:
        raise HTTPException(400, 'Consent is required to create an account.')
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(400, 'Enter a valid email address.')
    if conn.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
        raise HTTPException(409, 'That email is already registered.')
    cur = conn.execute('INSERT INTO users(name,email,password_hash,role,consent) VALUES(?,?,?,?,1)',
                       (body.name.strip(), email, auth.hash_password(body.password), 'learner'))
    conn.commit()
    u = dict(conn.execute('SELECT * FROM users WHERE id=?', (cur.lastrowid,)).fetchone())
    return {'token': auth.make_token(u['id'], u['role']), 'user': user_out(u)}


def _recent_fails(email):
    now = time.time()
    _fails[email] = [t for t in _fails.get(email, []) if now - t < FAIL_WINDOW]
    return _fails[email]


@app.post('/login')
def login(body: LoginIn, conn=Depends(get_db)):
    email = body.email.strip().lower()
    if len(_recent_fails(email)) >= MAX_FAILS:
        raise HTTPException(429, 'Too many failed attempts. Wait 10 minutes and try again, or reset your password.')
    row = conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
    if not row or not auth.check_password(body.password, row['password_hash']):
        _fails.setdefault(email, []).append(time.time())
        raise HTTPException(401, 'Incorrect email or password.')
    _fails.pop(email, None)
    u = dict(row)
    return {'token': auth.make_token(u['id'], u['role']), 'user': user_out(u)}


def deliver_reset(email: str, token: str):
    """No email service is configured in the prototype, so the reset token is written to the server log.
    Replace this function with real email delivery before any live use."""
    log.warning('Password reset token for %s: %s (valid %d minutes)', email, token, RESET_MINUTES)


@app.post('/password-reset/request')
def password_reset_request(body: ResetRequestIn, conn=Depends(get_db)):
    email = body.email.strip().lower()
    row = conn.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
    if row:
        token = secrets.token_urlsafe(32)
        conn.execute('UPDATE password_resets SET used=1 WHERE user_id=? AND used=0', (row['id'],))
        conn.execute('INSERT INTO password_resets(user_id,token_hash,expires_at) VALUES(?,?,?)',
                     (row['id'], hashlib.sha256(token.encode()).hexdigest(), time.time() + 60 * RESET_MINUTES))
        conn.commit()
        deliver_reset(email, token)
    return {'message': 'If that email is registered, a reset token has been issued.'}  # same reply either way


@app.post('/password-reset/confirm')
def password_reset_confirm(body: ResetConfirmIn, conn=Depends(get_db)):
    h = hashlib.sha256(body.token.encode()).hexdigest()
    row = conn.execute('SELECT * FROM password_resets WHERE token_hash=? AND used=0', (h,)).fetchone()
    if not row or row['expires_at'] < time.time():
        raise HTTPException(400, 'That reset token is invalid or has expired.')
    conn.execute('UPDATE users SET password_hash=? WHERE id=?', (auth.hash_password(body.new_password), row['user_id']))
    conn.execute('UPDATE password_resets SET used=1 WHERE id=?', (row['id'],))
    conn.commit()
    email = conn.execute('SELECT email FROM users WHERE id=?', (row['user_id'],)).fetchone()['email']
    _fails.pop(email, None)
    return {'reset': True}


@app.get('/me')
def me(user=Depends(current_user)):
    return user_out(user)


@app.delete('/me')
def delete_me(user=Depends(current_user), conn=Depends(get_db)):
    for t in ('attempts', 'mastery', 'flags'):
        conn.execute(f'DELETE FROM {t} WHERE user_id=?', (user['id'],))
    conn.execute('DELETE FROM users WHERE id=?', (user['id'],))
    conn.commit()
    return {'deleted': True}


@app.get('/topics')
def topics(user=Depends(current_user), conn=Depends(get_db)):
    m, pre = mastery_map(conn, user['id']), prereq_map(conn)
    rows = conn.execute('SELECT * FROM topics ORDER BY position').fetchall()
    out = []
    for r in rows:
        p = m.get(r['id'], DEFAULT.p_init)
        out.append({'id': r['id'], 'title': r['title'], 'description': r['description'], 'level': r['level'],
                    'prerequisites': pre[r['id']], 'mastery': round(p, 3), 'mastered': is_mastered(p),
                    'next_difficulty': difficulty_for(p)})
    rec = describe(conn, recommend_next(m, pre, [r['id'] for r in rows]))
    return {'topics': out, 'recommendation': rec}


@app.get('/topics/{tid}/lesson')
def lesson(tid: str, user=Depends(current_user), conn=Depends(get_db)):
    t = topic_row(conn, tid)
    ps = [{'id': r['id'], 'text': r['text']} for r in conn.execute('SELECT id, text FROM passages WHERE topic_id=? AND approved=1', (tid,))]
    return {'id': t['id'], 'title': t['title'], 'description': t['description'], 'passages': ps, 'notice': NOTICE}


@app.post('/quiz/next')
def quiz_next(body: QuizNextIn, user=Depends(current_user), conn=Depends(get_db)):
    topic_row(conn, body.topic_id)
    p = mastery_map(conn, user['id']).get(body.topic_id, DEFAULT.p_init)
    diff = difficulty_for(p)
    q = quiz_generator.next_question(conn, user['id'], body.topic_id, diff)
    if not q:
        raise HTTPException(404, 'No approved questions are available for this topic yet.')
    out = quiz_generator.public_view(q)
    out['target_difficulty'] = diff
    out['mastery'] = round(p, 3)
    return out


@app.post('/quiz/answer')
def quiz_answer(body: AnswerIn, user=Depends(current_user), conn=Depends(get_db)):
    row = conn.execute('SELECT * FROM questions WHERE id=?', (body.question_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Question not found.')
    q = quiz_generator._row_to_q(row)
    if body.selected_option not in {o['id'] for o in q['options']}:
        raise HTTPException(400, 'That option does not belong to this question.')
    passage = conn.execute('SELECT text FROM passages WHERE id=?', (q['source_passage_id'],)).fetchone()
    fb = feedback.build_feedback(q, body.selected_option, passage['text'] if passage else '')
    before = mastery_map(conn, user['id']).get(q['topic_id'], DEFAULT.p_init)
    after = update_mastery(before, fb['correct'], qtype=q.get('type') or 'mcq')
    conn.execute('INSERT INTO mastery(user_id,topic_id,mastery_score) VALUES(?,?,?) ON CONFLICT(user_id,topic_id) DO UPDATE SET mastery_score=excluded.mastery_score, last_updated=CURRENT_TIMESTAMP',
                 (user['id'], q['topic_id'], after))
    conn.execute('INSERT INTO attempts(user_id,question_id,topic_id,selected_option,is_correct,time_taken,mastery_after) VALUES(?,?,?,?,?,?,?)',
                 (user['id'], q['id'], q['topic_id'], body.selected_option, int(fb['correct']), body.time_taken, after))
    conn.commit()
    rec = describe(conn, recommend(mastery_map(conn, user['id']), prereq_map(conn), q['topic_id']))
    fb.update({'mastery_before': round(before, 3), 'mastery_after': round(after, 3), 'mastered': is_mastered(after),
               'next_difficulty': difficulty_for(after), 'recommendation': rec})
    return fb


@app.get('/progress')
def progress(user=Depends(current_user), conn=Depends(get_db)):
    m = mastery_map(conn, user['id'])
    stats = {r['topic_id']: r for r in conn.execute('SELECT topic_id, COUNT(*) n, SUM(is_correct) c FROM attempts WHERE user_id=? GROUP BY topic_id', (user['id'],))}
    topics_out, total, correct = [], 0, 0
    for r in conn.execute('SELECT id, title FROM topics ORDER BY position'):
        s = stats.get(r['id'])
        n, c = (s['n'], s['c']) if s else (0, 0)
        total, correct = total + n, correct + c
        p = m.get(r['id'], DEFAULT.p_init)
        topics_out.append({'id': r['id'], 'title': r['title'], 'mastery': round(p, 3), 'mastered': is_mastered(p), 'attempts': n, 'correct': c})
    hist = [dict(r) for r in conn.execute('SELECT a.created_at, t.title, a.is_correct, a.mastery_after FROM attempts a JOIN topics t ON t.id=a.topic_id WHERE a.user_id=? ORDER BY a.id DESC LIMIT 20', (user['id'],))]
    return {'topics': topics_out, 'attempts': total, 'correct': correct, 'mastered': sum(t['mastered'] for t in topics_out),
            'history': hist, 'recommendation': describe(conn, recommend_next(m, prereq_map(conn), [t['id'] for t in topics_out]))}


@app.post('/flags')
def flag(body: FlagIn, user=Depends(current_user), conn=Depends(get_db)):
    if not conn.execute('SELECT 1 FROM questions WHERE id=?', (body.question_id,)).fetchone():
        raise HTTPException(404, 'Question not found.')
    conn.execute('INSERT INTO flags(question_id,user_id,reason) VALUES(?,?,?)', (body.question_id, user['id'], body.reason.strip()))
    conn.execute("UPDATE questions SET status='flagged' WHERE id=? AND status='approved'", (body.question_id,))
    conn.commit()
    return {'flagged': True}


@app.post('/ask')
def ask(body: AskIn, user=Depends(current_user), conn=Depends(get_db)):
    if any(p.search(body.question) for p in ADVICE):
        return {'answer': 'I cannot give investment advice, recommend stocks or predict prices. I can explain how markets, risk and valuation work. Try asking about diversification or the P/E ratio.', 'sources': [], 'declined': True, 'notice': NOTICE}
    hits = retrieval.retrieve(conn, body.question, k=2)
    if not hits:
        return {'answer': 'I can only answer from the approved lessons, and I found nothing relevant. Try rewording your question.', 'sources': [], 'declined': False, 'notice': NOTICE}
    return {'answer': hits[0]['text'], 'sources': [{'passage_id': h['id'], 'topic_id': h['topic_id'], 'score': h['score']} for h in hits], 'declined': False, 'notice': NOTICE}


@app.get('/admin/passages')
def admin_passages(admin=Depends(admin_only), conn=Depends(get_db)):
    return [dict(r) for r in conn.execute('SELECT p.id, p.topic_id, t.title, p.text, p.approved FROM passages p JOIN topics t ON t.id=p.topic_id ORDER BY p.id')]


@app.post('/admin/passages')
def admin_add_passage(body: PassageIn, admin=Depends(admin_only), conn=Depends(get_db)):
    topic_row(conn, body.topic_id)
    cur = conn.execute('INSERT INTO passages(topic_id,text,approved) VALUES(?,?,0)', (body.topic_id, body.text.strip()))
    conn.commit()
    return {'id': cur.lastrowid, 'approved': False}


@app.patch('/admin/passages/{pid}/approve')
def admin_approve(pid: int, admin=Depends(admin_only), conn=Depends(get_db)):
    if not conn.execute('SELECT 1 FROM passages WHERE id=?', (pid,)).fetchone():
        raise HTTPException(404, 'Passage not found.')
    conn.execute('UPDATE passages SET approved=1 WHERE id=?', (pid,))
    conn.commit()
    return {'id': pid, 'approved': True}


@app.get('/admin/flags')
def admin_flags(admin=Depends(admin_only), conn=Depends(get_db)):
    return [dict(r) for r in conn.execute('SELECT f.id, f.reason, f.status, f.question_id, q.stem, q.status AS question_status FROM flags f JOIN questions q ON q.id=f.question_id ORDER BY f.id DESC')]


@app.patch('/admin/flags/{fid}')
def admin_resolve(fid: int, body: ResolveIn, admin=Depends(admin_only), conn=Depends(get_db)):
    if body.action not in ('restore', 'retire'):
        raise HTTPException(400, 'Action must be restore or retire.')
    f = conn.execute('SELECT * FROM flags WHERE id=?', (fid,)).fetchone()
    if not f:
        raise HTTPException(404, 'Flag not found.')
    conn.execute("UPDATE questions SET status=? WHERE id=?", ('approved' if body.action == 'restore' else 'retired', f['question_id']))
    conn.execute("UPDATE flags SET status='resolved' WHERE id=?", (fid,))
    conn.commit()
    return {'id': fid, 'resolved': True}


@app.get('/admin/report')
def admin_report(admin=Depends(admin_only), conn=Depends(get_db)):
    one = lambda sql: conn.execute(sql).fetchone()[0] or 0
    per = [dict(r) for r in conn.execute('SELECT t.title, COUNT(a.id) attempts, COALESCE(SUM(a.is_correct),0) correct FROM topics t LEFT JOIN attempts a ON a.topic_id=t.id GROUP BY t.id ORDER BY t.position')]
    return {'learners': one("SELECT COUNT(*) FROM users WHERE role='learner'"), 'attempts': one('SELECT COUNT(*) FROM attempts'),
            'correct': one('SELECT SUM(is_correct) FROM attempts'), 'open_flags': one("SELECT COUNT(*) FROM flags WHERE status='open'"),
            'questions': one("SELECT COUNT(*) FROM questions WHERE status='approved'"), 'per_topic': per}


app.mount('/static', StaticFiles(directory=str(config.BASE / 'static')), name='static')


@app.get('/', include_in_schema=False)
def index():
    return FileResponse(config.BASE / 'static' / 'index.html')
