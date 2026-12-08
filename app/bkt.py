"""Learner model: Bayesian Knowledge Tracing (Corbett & Anderson, 1995)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class BKTParams:
    p_init: float = 0.30      # P(L0)
    p_learn: float = 0.15     # P(T)
    p_slip: float = 0.10      # P(S)
    p_guess: float = 0.25     # P(G) for a four-option multiple-choice item
    p_guess_tf: float = 0.50  # P(G) for a true/false item (two options, chance level 0.50)
    mastery_threshold: float = 0.95


DEFAULT = BKTParams()


def guess_for(qtype: str, params: BKTParams = DEFAULT) -> float:
    """Chance-level guess probability depends on the item format."""
    return params.p_guess_tf if qtype == "true_false" else params.p_guess


def update_mastery(p_known: float, correct: bool, params: BKTParams = DEFAULT, qtype: str = "mcq") -> float:
    """Return the new mastery probability after one answer."""
    g = guess_for(qtype, params)
    if correct:
        num = p_known * (1 - params.p_slip)
        den = num + (1 - p_known) * g
    else:
        num = p_known * params.p_slip
        den = num + (1 - p_known) * (1 - g)
    posterior = num / den
    return posterior + (1 - posterior) * params.p_learn


def difficulty_for(p_known: float) -> str:
    """Map mastery to the difficulty level served next (Table 3.13)."""
    if p_known < 0.40:
        return "easy"
    if p_known <= 0.75:
        return "medium"
    return "hard"


def is_mastered(p_known: float, params: BKTParams = DEFAULT) -> bool:
    return p_known >= params.mastery_threshold
