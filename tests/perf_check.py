"""Response-time check against a running server. Usage: python tests/perf_check.py http://127.0.0.1:8765 [N]"""
import sys, time, statistics, json, httpx
base = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
c = httpx.Client(base_url=base, timeout=30)
t = c.post('/register', json={'name': 'Perf', 'email': f'perf{int(time.time())}@example.com', 'password': 'Passw0rd!x', 'consent': True}).json()['token']
h = {'Authorization': 'Bearer ' + t}
def timed(fn):
    xs = []
    for _ in range(n):
        s = time.perf_counter(); r = fn(); xs.append((time.perf_counter() - s) * 1000); assert r.status_code == 200, r.text
    xs.sort(); return {'mean_ms': round(statistics.mean(xs), 1), 'p95_ms': round(xs[int(0.95 * len(xs)) - 1], 1), 'max_ms': round(xs[-1], 1)}
def answer():
    q = c.post('/quiz/next', json={'topic_id': 'risk'}, headers=h).json()
    return c.post('/quiz/answer', json={'question_id': q['question_id'], 'selected_option': q['options'][0]['id']}, headers=h)
res = {'Load a stored question': timed(lambda: c.post('/quiz/next', json={'topic_id': 'risk'}, headers=h)),
       'Score an answer and update mastery (includes loading the question)': timed(answer),
       'Load the topic dashboard': timed(lambda: c.get('/topics', headers=h)),
       'Load the progress page': timed(lambda: c.get('/progress', headers=h)),
       'Answer a lesson question (retrieval)': timed(lambda: c.post('/ask', json={'question': 'What is diversification?'}, headers=h))}
res['n'] = n
print(json.dumps(res, indent=1))
