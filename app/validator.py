"""Question validation rules (Table 3.15)."""
import re

REQUIRED = ("topic", "difficulty", "type", "stem", "options",
            "correct_option", "explanation", "source_passage_id", "support_quote")
ADVICE = re.compile(
    r"\b(you should|i recommend|we recommend|you must)\s+(buy|sell|invest in|short)\b",
    re.IGNORECASE)


def _tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def validate_question(q: dict, passage: str, existing_stems=(), dup_threshold=0.8):
    """Return (ok, reasons). Reasons is a list of rule names that failed."""
    reasons = []
    if any(k not in q or q[k] in (None, "", []) for k in REQUIRED):
        return False, ["structure"]
    opts = q["options"]
    ids = [o.get("id") for o in opts if isinstance(o, dict)]
    texts = [str(o.get("text", "")).strip().lower() for o in opts if isinstance(o, dict)]
    expected = 2 if q["type"] == "true_false" else 4
    if len(opts) != expected or len(set(ids)) != len(ids):
        reasons.append("structure")
    if q["correct_option"] not in ids:
        reasons.append("single_correct")
    if len(set(texts)) != len(texts):
        reasons.append("single_correct")
    wrong = [o for o in opts if o.get("id") != q["correct_option"]]
    if any(not o.get("misconception") for o in wrong) and q["type"] != "true_false":
        reasons.append("misconception_label")
    if " ".join(q["support_quote"].lower().split()) not in " ".join(passage.lower().split()):
        reasons.append("grounding")
    if ADVICE.search(" ".join([q["stem"], q["explanation"]] + texts)):
        reasons.append("advice")
    if any(jaccard(q["stem"], s) >= dup_threshold for s in existing_stems):
        reasons.append("duplicate")
    return (not reasons), sorted(set(reasons))
