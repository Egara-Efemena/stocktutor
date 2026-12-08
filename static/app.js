'use strict';
const root = document.getElementById('app');
const S = { token: sessionStorage.getItem('t'), user: JSON.parse(sessionStorage.getItem('u') || 'null'), view: 'topics', q: null, tab: 'login' };

function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') e.className = v;
    else if (k === 'style') Object.assign(e.style, v);
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const c of kids.flat()) { if (c == null || c === false) continue; e.append(c.nodeType ? c : document.createTextNode(String(c))); }
  return e;
}
async function api(path, method, body) {
  const r = await fetch(path, { method: method || 'GET', headers: Object.assign({ 'Content-Type': 'application/json' }, S.token ? { Authorization: 'Bearer ' + S.token } : {}), body: body ? JSON.stringify(body) : undefined });
  let j = null; try { j = await r.json(); } catch (e) { /* no body */ }
  if (r.status === 401 && S.token) { logout(); throw new Error('Session expired. Please log in again.'); }
  if (!r.ok) { const d = j && j.detail; throw new Error(!d ? 'Request failed' : typeof d === 'string' ? d : d.map(x => x.msg).join('; ')); }
  return j;
}
function logout() { sessionStorage.clear(); S.token = null; S.user = null; S.view = 'topics'; render(); }
function go(view, extra) { S.view = view; Object.assign(S, extra || {}); render(); }
const bar = p => { const i = h('i'); i.style.width = Math.round(p * 100) + '%'; return h('div', { class: 'bar' }, i); };
const pct = p => Math.round(p * 100) + '%';

function shell(content) {
  const items = [['topics', 'Learn'], ['progress', 'Progress'], ['ask', 'Ask the lessons']].concat(S.user.role === 'admin' ? [['admin', 'Admin']] : []);
  return h('div', {},
    h('header', {}, h('h1', {}, 'StockTutor'),
      h('nav', {}, items.map(([v, t]) => h('button', { class: S.view === v ? 'on' : '', onclick: () => go(v) }, t)),
        h('button', { onclick: logout }, 'Log out (' + S.user.name + ')'))),
    h('div', { class: 'notice' }, 'For education only. This is not investment advice.'),
    h('main', {}, content));
}

function authView() {
  const f = { name: h('input', { id: 'name', autocomplete: 'name' }), email: h('input', { id: 'email', type: 'email', autocomplete: 'email' }), pw: h('input', { id: 'pw', type: 'password', autocomplete: 'current-password' }), consent: h('input', { id: 'consent', type: 'checkbox' }) };
  const err = h('div', { class: 'err', role: 'alert' });
  const reg = S.tab === 'register';
  if (S.tab === 'reset') return resetView();
  const submit = async () => {
    err.textContent = '';
    try {
      const body = reg ? { name: f.name.value, email: f.email.value, password: f.pw.value, consent: f.consent.checked } : { email: f.email.value, password: f.pw.value };
      const r = await api(reg ? '/register' : '/login', 'POST', body);
      S.token = r.token; S.user = r.user; sessionStorage.setItem('t', r.token); sessionStorage.setItem('u', JSON.stringify(r.user)); go('topics');
    } catch (e) { err.textContent = e.message; }
  };
  return h('main', {}, h('div', { class: 'card', style: { maxWidth: '440px', margin: '40px auto' } },
    h('h1', {}, 'StockTutor'), h('p', { class: 'mute' }, 'Learn how the stock market works, with quizzes that adapt to you. For education only, not investment advice.'),
    h('div', { class: 'tabs' }, h('button', { class: 'btn' + (reg ? ' alt' : ''), onclick: () => go('auth', { tab: 'login' }) }, 'Log in'), h('button', { class: 'btn' + (reg ? '' : ' alt'), onclick: () => go('auth', { tab: 'register' }) }, 'Create account')),
    reg && [h('label', { for: 'name' }, 'Name'), f.name],
    h('label', { for: 'email' }, 'Email'), f.email, h('label', { for: 'pw' }, 'Password (at least 8 characters)'), f.pw,
    reg && h('label', {}, f.consent, 'I agree to my learning data being stored to personalise my practice (NDPA 2023).'),
    err, h('div', { class: 'row' }, h('button', { class: 'btn', onclick: submit }, reg ? 'Create account' : 'Log in'), !reg && h('button', { class: 'btn alt', onclick: () => go('auth', { tab: 'reset' }) }, 'Forgot password?'))));
}

function resetView() {
  const email = h('input', { id: 'remail', type: 'email', autocomplete: 'email' }), tok = h('input', { id: 'rtoken' }), pw = h('input', { id: 'rpw', type: 'password', autocomplete: 'new-password' });
  const msg = h('div', { class: 'err', role: 'alert' });
  const ask = async () => { msg.textContent = ''; try { const r = await api('/password-reset/request', 'POST', { email: email.value }); msg.textContent = r.message + ' (In this prototype the token appears in the server log.)'; } catch (e) { msg.textContent = e.message; } };
  const set = async () => { msg.textContent = ''; try { await api('/password-reset/confirm', 'POST', { token: tok.value.trim(), new_password: pw.value }); msg.textContent = 'Password changed. You can now log in.'; } catch (e) { msg.textContent = e.message; } };
  return h('main', {}, h('div', { class: 'card', style: { maxWidth: '440px', margin: '40px auto' } },
    h('h1', {}, 'Reset password'),
    h('label', { for: 'remail' }, 'Email'), email, h('div', { class: 'row' }, h('button', { class: 'btn', onclick: ask }, 'Get reset token')),
    h('label', { for: 'rtoken' }, 'Reset token'), tok, h('label', { for: 'rpw' }, 'New password (at least 8 characters)'), pw,
    msg, h('div', { class: 'row' }, h('button', { class: 'btn', onclick: set }, 'Set new password'), h('button', { class: 'btn alt', onclick: () => go('auth', { tab: 'login' }) }, 'Back to log in'))));
}

async function topicsView() {
  const d = await api('/topics');
  const rec = d.recommendation;
  return [h('div', { class: 'rec' }, h('div', {}, h('strong', {}, 'Recommended next: '), rec.message),
      rec.topic && h('button', { class: 'btn alt', onclick: () => go('lesson', { topic: rec.topic }) }, 'Open topic')),
    h('div', { class: 'grid' }, d.topics.map(t => h('div', { class: 'card' },
      h('div', { class: 'row' }, h('span', { class: 'badge' }, t.level), t.mastered && h('span', { class: 'badge ok' }, 'Mastered')),
      h('h3', {}, t.title), h('p', { class: 'mute' }, t.description), bar(t.mastery),
      h('div', { class: 'mute' }, 'Mastery ' + pct(t.mastery) + ' | next questions: ' + t.next_difficulty),
      h('div', { class: 'row', style: { marginTop: '10px' } }, h('button', { class: 'btn alt', onclick: () => go('lesson', { topic: t.id }) }, 'Lesson'), h('button', { class: 'btn', onclick: () => go('quiz', { topic: t.id, q: null }) }, 'Practise')))))];
}

async function lessonView() {
  const d = await api('/topics/' + encodeURIComponent(S.topic) + '/lesson');
  return h('div', { class: 'card' }, h('h2', {}, d.title), h('p', { class: 'mute' }, d.description),
    d.passages.map(p => h('p', {}, p.text)), h('div', { class: 'row' }, h('button', { class: 'btn', onclick: () => go('quiz', { topic: S.topic, q: null }) }, 'Start quiz'), h('button', { class: 'btn alt', onclick: () => go('topics') }, 'Back to topics')));
}

async function quizView() {
  const box = h('div', {});
  const load = async () => {
    box.replaceChildren(h('p', {}, 'Loading question...'));
    try {
      const q = await api('/quiz/next', 'POST', { topic_id: S.topic });
      const started = Date.now();
      const fbBox = h('div', {});
      const opts = q.options.map(o => h('button', { class: 'opt', onclick: async () => {
        opts.forEach(b => { b.disabled = true; });
        try {
          const r = await api('/quiz/answer', 'POST', { question_id: q.question_id, selected_option: o.id, time_taken: (Date.now() - started) / 1000 });
          opts.forEach((b, i) => { if (q.options[i].id === r.correct_option) b.classList.add('right'); else if (q.options[i].id === o.id) b.classList.add('wrong'); });
          fbBox.replaceChildren(h('div', { class: 'fb ' + (r.correct ? 'ok' : 'bad') },
            h('strong', {}, r.correct ? 'Correct.' : 'Not quite. The answer is: ' + r.correct_text),
            h('p', {}, r.explanation), r.misconception && h('p', {}, h('em', {}, 'Likely misconception: '), r.misconception),
            h('p', { class: 'mute' }, 'From the lesson: ' + r.source),
            h('div', { class: 'mute' }, 'Mastery ' + pct(r.mastery_before) + ' to ' + pct(r.mastery_after) + (r.mastered ? ' (mastered)' : '') + '. Next level: ' + r.next_difficulty), bar(r.mastery_after),
            h('p', {}, h('strong', {}, r.recommendation.message)),
            h('div', { class: 'row' }, h('button', { class: 'btn', onclick: load }, 'Next question'),
              r.recommendation.topic && r.recommendation.topic !== S.topic && h('button', { class: 'btn alt', onclick: () => go('lesson', { topic: r.recommendation.topic }) }, 'Go to suggested topic'),
              h('button', { class: 'btn alt', onclick: () => flag(q.question_id) }, 'Report this question'))));
        } catch (e) { fbBox.replaceChildren(h('div', { class: 'err' }, e.message)); }
      } }, o.text));
      box.replaceChildren(h('div', { class: 'card' }, h('div', { class: 'row' }, h('span', { class: 'badge' }, q.difficulty), h('span', { class: 'mute' }, 'Your mastery ' + pct(q.mastery))),
        h('h3', {}, q.stem), opts, fbBox), h('button', { class: 'btn alt', onclick: () => go('topics') }, 'Back to topics'));
    } catch (e) { box.replaceChildren(h('div', { class: 'err' }, e.message), h('button', { class: 'btn alt', onclick: () => go('topics') }, 'Back to topics')); }
  };
  const flag = async id => { const reason = prompt('What is wrong with this question?'); if (!reason) return; try { await api('/flags', 'POST', { question_id: id, reason }); alert('Thank you. The question has been withdrawn for review.'); } catch (e) { alert(e.message); } };
  await load();
  return box;
}

async function progressView() {
  const d = await api('/progress');
  return [h('div', { class: 'card' }, h('h2', {}, 'Your progress'),
      h('p', {}, d.mastered + ' of ' + d.topics.length + ' topics mastered. ' + d.correct + ' correct out of ' + d.attempts + ' answers' + (d.attempts ? ' (' + pct(d.correct / d.attempts) + ').' : '.')),
      h('p', { class: 'mute' }, d.recommendation.message)),
    h('div', { class: 'card' }, h('table', {}, h('tr', {}, ['Topic', 'Mastery', 'Answers', 'Correct'].map(x => h('th', {}, x))),
      d.topics.map(t => h('tr', {}, h('td', {}, t.title), h('td', {}, pct(t.mastery) + (t.mastered ? ' (mastered)' : '')), h('td', {}, t.attempts), h('td', {}, t.correct))))),
    h('div', { class: 'card' }, h('h3', {}, 'Recent answers'), d.history.length ? h('table', {}, h('tr', {}, ['When', 'Topic', 'Result', 'Mastery'].map(x => h('th', {}, x))),
      d.history.map(x => h('tr', {}, h('td', {}, x.created_at), h('td', {}, x.title), h('td', {}, x.is_correct ? 'Correct' : 'Wrong'), h('td', {}, pct(x.mastery_after))))) : h('p', { class: 'mute' }, 'No answers yet.')),
    h('button', { class: 'btn danger', onclick: async () => { if (confirm('Delete your account and all your learning data?')) { await api('/me', 'DELETE'); logout(); } } }, 'Delete my account and data')];
}

function askView() {
  const input = h('input', { placeholder: 'For example: What is diversification?' }), out = h('div', {});
  const send = async () => {
    try { const r = await api('/ask', 'POST', { question: input.value }); out.replaceChildren(h('div', { class: 'card' }, h('p', {}, r.answer), r.sources.length ? h('p', { class: 'mute' }, 'Source passages: ' + r.sources.map(s => '#' + s.passage_id).join(', ')) : null, h('p', { class: 'mute' }, r.notice))); }
    catch (e) { out.replaceChildren(h('div', { class: 'err' }, e.message)); }
  };
  return [h('div', { class: 'card' }, h('h2', {}, 'Ask the lessons'), h('p', { class: 'mute' }, 'Answers come only from approved lesson passages. Requests for stock tips or price predictions are declined.'), input, h('div', { class: 'row', style: { marginTop: '10px' } }, h('button', { class: 'btn', onclick: send }, 'Ask'))), out];
}

async function adminView() {
  const [ps, fl, rp] = await Promise.all([api('/admin/passages'), api('/admin/flags'), api('/admin/report')]);
  const topic = h('input', { placeholder: 'topic id, e.g. risk' }), text = h('textarea', { rows: 4, placeholder: 'New lesson passage (needs approval before it is used)' }), msg = h('div', { class: 'err' });
  return [h('div', { class: 'card' }, h('h2', {}, 'Report'), h('p', {}, rp.learners + ' learners, ' + rp.attempts + ' answers, ' + rp.correct + ' correct, ' + rp.questions + ' approved questions, ' + rp.open_flags + ' open flags.'),
      h('table', {}, h('tr', {}, ['Topic', 'Answers', 'Correct'].map(x => h('th', {}, x))), rp.per_topic.map(t => h('tr', {}, h('td', {}, t.title), h('td', {}, t.attempts), h('td', {}, t.correct))))),
    h('div', { class: 'card' }, h('h3', {}, 'Flagged questions'), fl.length ? fl.map(f => h('div', { class: 'row', style: { marginBottom: '8px' } }, h('span', {}, '#' + f.question_id + ' ' + f.stem + ' | ' + f.reason + ' | ' + f.status),
      f.status === 'open' && [h('button', { class: 'btn alt', onclick: async () => { await api('/admin/flags/' + f.id, 'PATCH', { action: 'restore' }); go('admin'); } }, 'Restore'), h('button', { class: 'btn danger', onclick: async () => { await api('/admin/flags/' + f.id, 'PATCH', { action: 'retire' }); go('admin'); } }, 'Retire')])) : h('p', { class: 'mute' }, 'No flags.')),
    h('div', { class: 'card' }, h('h3', {}, 'Lesson passages'),
      ps.map(p => h('div', { class: 'row', style: { marginBottom: '8px' } }, h('span', { class: 'badge' + (p.approved ? ' ok' : '') }, p.approved ? 'approved' : 'pending'), h('strong', {}, p.title), h('span', { class: 'mute' }, p.text.slice(0, 90) + '...'),
        !p.approved && h('button', { class: 'btn', onclick: async () => { await api('/admin/passages/' + p.id + '/approve', 'PATCH'); go('admin'); } }, 'Approve'))),
      h('h4', {}, 'Add a passage'), topic, h('div', { style: { height: '8px' } }), text, msg,
      h('button', { class: 'btn', onclick: async () => { try { await api('/admin/passages', 'POST', { topic_id: topic.value, text: text.value }); go('admin'); } catch (e) { msg.textContent = e.message; } } }, 'Save as pending'))];
}

async function render() {
  if (!S.token) { root.replaceChildren(authView()); return; }
  const wrap = h('div', {}, h('p', {}, 'Loading...'));
  root.replaceChildren(shell(wrap));
  try {
    const views = { topics: topicsView, lesson: lessonView, quiz: quizView, progress: progressView, ask: askView, admin: adminView };
    const out = await views[S.view]();
    wrap.replaceChildren(...[].concat(out));
  } catch (e) { wrap.replaceChildren(h('div', { class: 'err' }, e.message)); }
}
render();
