"""Feedback engine: explanation, misconception and source (Section 3.4.6)."""


def build_feedback(question: dict, selected_id: str, passage_text: str):
    options = {o['id']: o for o in question['options']}
    correct = selected_id == question['correct_option']
    return {
        'correct': correct,
        'correct_option': question['correct_option'],
        'correct_text': options[question['correct_option']]['text'],
        'explanation': question['explanation'],
        'misconception': None if correct else options[selected_id].get('misconception'),
        'source': passage_text,
    }
