"""Bank-first question selection with LLM generation, validation and storage (Sections 3.4.5, 4.2.2)."""
import json, random
from . import llm, retrieval
from .validator import validate_question

ORDER = ['easy', 'medium', 'hard']


def _row_to_q(r):
    q = dict(r)
    q['options'] = json.loads(q['options'])
    return q


def generate_and_store(conn, topic_id, difficulty, tries=3):
    """Generate with the LLM, validate every rule, then store. Returns a question dict or None."""
    if not llm.available():
        return None
    title = conn.execute('SELECT title FROM topics WHERE id=?', (topic_id,)).fetchone()['title']
    passages = retrieval.retrieve(conn, title, topic_id, k=3)
    if not passages:
        return None
    by_id = {p['id']: p for p in passages}
    stems = [r['stem'] for r in conn.execute('SELECT stem FROM questions WHERE topic_id=?', (topic_id,))]
    for _ in range(tries):
        q = llm.generate_question(title, difficulty, 'multiple_choice', passages)
        if not q or q.get('error'):
            continue
        try:
            passage = by_id.get(int(q.get('source_passage_id')))
        except (TypeError, ValueError):
            passage = None
        if not passage:
            continue
        q['topic'], q['difficulty'], q['type'] = topic_id, difficulty, 'multiple_choice'
        ok, _why = validate_question(q, passage['text'], stems)
        if not ok or not llm.supports(passage['text'], q):
            continue
        cur = conn.execute('INSERT INTO questions(topic_id,type,difficulty,stem,options,correct_option,explanation,source_passage_id,support_quote,status,origin) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                           (topic_id, 'multiple_choice', difficulty, q['stem'], json.dumps(q['options']), q['correct_option'],
                            q['explanation'], passage['id'], q['support_quote'], 'approved', 'llm'))
        conn.commit()
        return _row_to_q(conn.execute('SELECT * FROM questions WHERE id=?', (cur.lastrowid,)).fetchone())
    return None


def next_question(conn, user_id, topic_id, difficulty):
    rows = [_row_to_q(r) for r in conn.execute("SELECT * FROM questions WHERE topic_id=? AND status='approved'", (topic_id,))]
    seen = {r['question_id'] for r in conn.execute(
        'SELECT question_id FROM attempts WHERE user_id=? AND topic_id=? ORDER BY id DESC LIMIT 20', (user_id, topic_id))}
    exact_unseen = [q for q in rows if q['difficulty'] == difficulty and q['id'] not in seen]
    if exact_unseen:
        return random.choice(exact_unseen)
    new = generate_and_store(conn, topic_id, difficulty)
    if new:
        return new
    if not rows:
        return None
    dist = lambda q: abs(ORDER.index(q['difficulty']) - ORDER.index(difficulty))
    best = min((dist(q), q['id'] in seen) for q in rows)
    return random.choice([q for q in rows if (dist(q), q['id'] in seen) == best])


def public_view(q):
    opts = [{'id': o['id'], 'text': o['text']} for o in q['options']]
    if q['type'] != 'true_false':
        random.shuffle(opts)
    return {'question_id': q['id'], 'topic_id': q['topic_id'], 'difficulty': q['difficulty'], 'type': q['type'],
            'stem': q['stem'], 'options': opts}
