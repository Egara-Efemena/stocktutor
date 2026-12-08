"""Retrieval over approved passages. TF-IDF cosine similarity keeps the prototype dependency-free;
the retrieve() interface lets sentence-transformer embeddings and FAISS replace it (Section 2.3.2)."""
import math, re
from collections import Counter

STOP = set('a an the of to and or in on for is are was were be it its that this with as by at from can may not'.split())


def tok(t):
    return [w for w in re.findall(r'[a-z0-9]+', t.lower()) if w not in STOP]


def retrieve(conn, query, topic_id=None, k=3):
    rows = conn.execute('SELECT id, topic_id, text FROM passages WHERE approved=1').fetchall()
    docs = [(r['id'], r['topic_id'], r['text'], Counter(tok(r['text']))) for r in rows]
    n = len(docs)
    df = Counter()
    for d in docs:
        df.update(d[3].keys())
    idf = lambda w: math.log((n + 1) / (df.get(w, 0) + 1)) + 1
    vec = lambda c: {w: f * idf(w) for w, f in c.items()}
    norm = lambda v: math.sqrt(sum(x * x for x in v.values())) or 1.0
    qv = vec(Counter(tok(query)))
    qn = norm(qv)
    out = []
    for pid, tid, text, c in docs:
        if topic_id and tid != topic_id:
            continue
        dv = vec(c)
        score = sum(qv[w] * dv.get(w, 0) for w in qv) / (qn * norm(dv))
        if score > 0:
            out.append({'id': pid, 'topic_id': tid, 'text': text, 'score': round(score, 4)})
    return sorted(out, key=lambda x: -x['score'])[:k]
