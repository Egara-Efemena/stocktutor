"""Hosted LLM client (Anthropic Messages API). Without LLM_API_KEY the system runs on the stored question bank (NFR6)."""
import json, re
import httpx
from . import config

SYSTEM = ('You write multiple-choice questions for a stock market course. Use ONLY the supplied passages. '
          'If they do not contain enough information, return {"error": "insufficient"}. '
          'Write one correct answer and three wrong options, each wrong option reflecting a named common misconception. '
          'Match the requested difficulty: easy = recall, medium = explanation or simple calculation, hard = a short scenario. '
          'Quote, in support_quote, one sentence copied exactly from the passages that supports the correct answer. '
          'Never recommend buying or selling any named security. '
          'Return ONLY a JSON object with keys: topic, difficulty, type, stem, options (list of objects with id, text, misconception), '
          'correct_option, explanation, source_passage_id, support_quote.')


def available() -> bool:
    return bool(config.LLM_API_KEY)


def call_llm(system: str, user: str, max_tokens: int = 900):
    body = {'model': config.LLM_MODEL, 'max_tokens': max_tokens, 'system': system,
            'messages': [{'role': 'user', 'content': user}]}
    if config.LLM_TEMPERATURE:
        body['temperature'] = float(config.LLM_TEMPERATURE)
    try:
        r = httpx.post('https://api.anthropic.com/v1/messages', json=body, timeout=config.LLM_TIMEOUT,
                       headers={'x-api-key': config.LLM_API_KEY, 'anthropic-version': '2023-06-01'})
        r.raise_for_status()
        return ''.join(b.get('text', '') for b in r.json().get('content', []))
    except Exception:
        return None


def parse_json(text):
    if not text:
        return None
    text = re.sub(r'^```(?:json)?|```$', '', text.strip(), flags=re.M).strip()
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def generate_question(topic_title, difficulty, qtype, passages):
    ptxt = '\n'.join(f"[{p['id']}] {p['text']}" for p in passages)
    user = f'Topic: {topic_title}\nDifficulty: {difficulty}\nType: {qtype}\nPassages:\n{ptxt}'
    return parse_json(call_llm(SYSTEM, user))


def supports(passage_text, q) -> bool:
    """Semantic grounding check: a second call sees only the passage, question, answer and quote."""
    correct = next((o['text'] for o in q['options'] if o['id'] == q['correct_option']), '')
    user = (f'Passage: {passage_text}\nQuestion: {q["stem"]}\nProposed correct answer: {correct}\n'
            f'Quoted support: {q["support_quote"]}\nDoes the passage support this answer? Reply YES or NO only.')
    out = call_llm('You check whether a passage supports an answer. Reply YES or NO only.', user, 5)
    return bool(out) and out.strip().upper().startswith('YES')
