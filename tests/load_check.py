"""Small concurrent-load check against a running server (stored questions only, one machine, loopback).
Usage: python tests/load_check.py http://127.0.0.1:8766 [USERS] [REQUESTS_PER_USER]
Each simulated learner registers, then repeatedly loads a stored question and submits an answer."""
import sys, time, statistics, json, threading, httpx
base = sys.argv[1]; users = int(sys.argv[2]) if len(sys.argv) > 2 else 20; per = int(sys.argv[3]) if len(sys.argv) > 3 else 10
lat, errs, lock = [], [], threading.Lock()
def worker(i):
    c = httpx.Client(base_url=base, timeout=60)
    r = c.post('/register', json={'name': f'L{i}', 'email': f'load{i}_{int(time.time())}@example.com', 'password': 'Passw0rd!x', 'consent': True})
    if r.status_code != 200:
        with lock: errs.append(('register', r.status_code)); return
    h = {'Authorization': 'Bearer ' + r.json()['token']}
    for _ in range(per):
        s = time.perf_counter(); q = c.post('/quiz/next', json={'topic_id': 'risk'}, headers=h); t1 = (time.perf_counter() - s) * 1000
        s = time.perf_counter(); a = c.post('/quiz/answer', json={'question_id': q.json().get('question_id'), 'selected_option': 'A'}, headers=h); t2 = (time.perf_counter() - s) * 1000
        with lock:
            lat.append(t1); lat.append(t2)
            for x in (q, a):
                if x.status_code != 200: errs.append((x.url.path, x.status_code))
ts = [threading.Thread(target=worker, args=(i,)) for i in range(users)]
s = time.perf_counter(); [t.start() for t in ts]; [t.join() for t in ts]; total = time.perf_counter() - s
lat.sort()
print(json.dumps({'simulated_learners': users, 'requests': len(lat), 'errors': len(errs), 'wall_seconds': round(total, 2),
  'mean_ms': round(statistics.mean(lat), 1), 'p95_ms': round(lat[int(0.95 * len(lat)) - 1], 1), 'max_ms': round(lat[-1], 1)}, indent=1))
