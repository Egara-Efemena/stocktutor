"""Next-step recommendation rules (Section 3.4.6)."""
from .bkt import BKTParams, DEFAULT, difficulty_for


def recommend(mastery: dict, prereqs: dict, current: str, params: BKTParams = DEFAULT):
    th = params.mastery_threshold
    weak = [p for p in prereqs.get(current, []) if mastery.get(p, params.p_init) < th]
    cur = mastery.get(current, params.p_init)
    if cur < th and weak:
        return {"action": "revise_prerequisite", "topic": weak[0]}
    if cur < th:
        return {"action": "practise", "topic": current, "difficulty": difficulty_for(cur)}
    for t, pre in prereqs.items():
        if mastery.get(t, params.p_init) < th and all(mastery.get(p, params.p_init) >= th for p in pre):
            return {"action": "advance", "topic": t}
    return {"action": "course_complete", "topic": None}


def recommend_next(mastery: dict, prereqs: dict, order: list, params: BKTParams = DEFAULT):
    """With no current topic: first unmastered topic whose prerequisites are mastered."""
    th = params.mastery_threshold
    for t in order:
        if mastery.get(t, params.p_init) < th and all(mastery.get(p, params.p_init) >= th for p in prereqs.get(t, [])):
            return {"action": "start", "topic": t}
    return {"action": "course_complete", "topic": None}
