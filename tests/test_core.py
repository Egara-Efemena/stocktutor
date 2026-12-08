import pytest
from app.bkt import update_mastery, difficulty_for, is_mastered, DEFAULT
from app.validator import validate_question
from app.recommender import recommend, recommend_next

PASSAGE = ("Diversification means spreading money across different investments. "
           "It reduces the effect of one investment performing badly.")


def good():
    return {"topic": "diversification", "difficulty": "easy", "type": "multiple_choice",
            "stem": "What is the main purpose of diversification?",
            "options": [
                {"id": "A", "text": "To spread risk across investments", "misconception": None},
                {"id": "B", "text": "To guarantee a profit", "misconception": "diversification removes all risk"},
                {"id": "C", "text": "To buy only one share", "misconception": "confuses concentration with diversification"},
                {"id": "D", "text": "To avoid paying fees", "misconception": "confuses it with cost saving"}],
            "correct_option": "A",
            "explanation": "Diversification spreads money across different investments.",
            "source_passage_id": "P-001",
            "support_quote": "spreading money across different investments"}


def test_correct_raises_mastery():
    assert update_mastery(0.3, True) > 0.3

def test_incorrect_lowers_posterior_before_learning():
    assert update_mastery(0.8, False) < 0.8

def test_bounds_hold_over_many_updates():
    p = DEFAULT.p_init
    for c in [True, False] * 50:
        p = update_mastery(p, c)
        assert 0.0 <= p <= 1.0

def test_consecutive_correct_reaches_mastery():
    p, n = DEFAULT.p_init, 0
    while not is_mastered(p):
        p = update_mastery(p, True); n += 1
        assert n < 20
    assert n <= 6

@pytest.mark.parametrize("p,level", [(0.10, "easy"), (0.39, "easy"), (0.40, "medium"), (0.75, "medium"), (0.76, "hard"), (0.99, "hard")])
def test_difficulty_mapping(p, level):
    assert difficulty_for(p) == level

def test_valid_question_passes():
    assert validate_question(good(), PASSAGE) == (True, [])

def test_missing_field_fails_structure():
    q = good(); del q["explanation"]
    assert validate_question(q, PASSAGE) == (False, ["structure"])

def test_wrong_option_count_fails():
    q = good(); q["options"] = q["options"][:3]
    assert "structure" in validate_question(q, PASSAGE)[1]

def test_correct_option_not_in_options_fails():
    q = good(); q["correct_option"] = "Z"
    assert "single_correct" in validate_question(q, PASSAGE)[1]

def test_duplicate_option_text_fails():
    q = good(); q["options"][1]["text"] = q["options"][0]["text"]
    assert "single_correct" in validate_question(q, PASSAGE)[1]

def test_unlabelled_distractor_fails():
    q = good(); q["options"][2]["misconception"] = None
    assert "misconception_label" in validate_question(q, PASSAGE)[1]

def test_ungrounded_quote_fails():
    q = good(); q["support_quote"] = "shares always rise in value"
    assert "grounding" in validate_question(q, PASSAGE)[1]

def test_advice_language_fails():
    q = good(); q["explanation"] = "You should buy this share now."
    assert "advice" in validate_question(q, PASSAGE)[1]

def test_duplicate_stem_fails():
    ok, why = validate_question(good(), PASSAGE, existing_stems=["What is the main purpose of diversification?"])
    assert "duplicate" in why

PRE = {"basics": [], "risk": ["basics"], "diversification": ["risk"]}

def test_revise_prerequisite_first():
    m = {"basics": 0.99, "risk": 0.5, "diversification": 0.3}
    r = recommend(m, PRE, "diversification")
    assert r["action"] == "revise_prerequisite" and r["topic"] == "risk"

def test_practise_when_prereqs_met():
    r = recommend({"basics": 0.99, "risk": 0.99, "diversification": 0.5}, PRE, "diversification")
    assert r["action"] == "practise" and r["difficulty"] == "medium"

def test_advance_when_mastered():
    r = recommend({"basics": 0.99, "risk": 0.99, "diversification": 0.3}, PRE, "risk")
    assert r["action"] == "advance" and r["topic"] == "diversification"

def test_course_complete():
    assert recommend({"basics": 0.99, "risk": 0.99, "diversification": 0.99}, PRE, "diversification")["action"] == "course_complete"

def test_recommend_next_picks_first_ready_topic():
    assert recommend_next({}, PRE, ["basics", "risk", "diversification"]) == {"action": "start", "topic": "basics"}


def test_true_false_correct_answer_is_weaker_evidence_than_mcq():
    # Chance level is higher for true/false, so a correct answer must raise mastery less.
    assert update_mastery(0.3, True, qtype="true_false") < update_mastery(0.3, True, qtype="mcq")

def test_true_false_wrong_answer_is_weaker_evidence_of_gap_than_mcq():
    assert update_mastery(0.8, False, qtype="true_false") > update_mastery(0.8, False, qtype="mcq")
