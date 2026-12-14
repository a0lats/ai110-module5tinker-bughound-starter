"""
GUIDE stage: progressive hints and interactive questions for Learning Mode.

Levels:
  1 Conceptual  2 Directional  3 Specific  4 Suggested approach
  5 Full explanation and solution (only when the learner explicitly asks)

A HintSession is a plain dict so it can live in Streamlit's session_state and
be stored in history. Functions here never apply or reveal code on their own.
"""

import json
from typing import Any, Dict, List, Optional

import rule_library
from ai_utils import ask_json, can_call, clean_str, clean_str_list, number_lines
from explainer import rule_id_for

LEVEL_NAMES = {
    1: "Conceptual hint",
    2: "Directional hint",
    3: "Specific hint",
    4: "Suggested approach",
    5: "Full explanation and solution",
}
MAX_GUIDED_LEVEL = 4


def _validate_plan(data: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(data, dict):
        return None
    hints = clean_str_list(data.get("hints"), max_items=4)
    if hints is None or len(hints) != 4:
        return None
    questions = clean_str_list(data.get("questions"), max_items=3) or []
    explanation = clean_str(data.get("solution_explanation"))
    if explanation is None:
        return None
    return {
        "hints": hints,
        "questions": [{"q": q, "concepts": []} for q in questions],
        "solution_explanation": explanation,
    }


def build_hint_plan(issue: Dict[str, Any], code: str, client: Any = None) -> Dict[str, Any]:
    rule = rule_library.get_rule(rule_id_for(issue))
    if rule is not None:
        return {
            "hints": rule_library.fill_all(list(rule["hints"]), issue),
            "questions": [
                {"q": rule_library.fill(q["q"], issue), "concepts": q["concepts"]} for q in rule["questions"]
            ],
            "solution_explanation": rule_library.fill(rule["solution_explanation"], issue),
            "source": "library",
            "note": "",
        }

    plan, note = ask_json(
        client,
        "hints_system.txt",
        "hints_user.txt",
        {"ISSUE": json.dumps(issue), "CODE": number_lines(code)},
        _validate_plan,
    )
    if plan is not None:
        return {**plan, "source": "ai", "note": ""}

    return {
        "hints": [],
        "questions": [],
        "solution_explanation": "",
        "source": "unavailable",
        "note": f"Guided hints for this issue need the AI model. ({note})",
    }


def new_session(issue: Dict[str, Any], code: str, client: Any = None) -> Dict[str, Any]:
    return {
        "issue": issue,
        "code": code,
        "plan": build_hint_plan(issue, code, client),
        "level": 0,
        "shown": [],
        "answers": [],
        "attempts": [],
        "solution_revealed": False,
        "solution": None,
        "resolved": False,
        "active": True,
    }


def next_hint(session: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Advance to the next guided hint (levels 1 to 4).
    Returns None when no further guided hint exists; level 5 needs reveal_solution().
    """
    hints = session["plan"]["hints"]
    if session["level"] >= MAX_GUIDED_LEVEL or session["level"] >= len(hints):
        return None
    session["level"] += 1
    hint = {"level": session["level"], "name": LEVEL_NAMES[session["level"]], "text": hints[session["level"] - 1]}
    session["shown"].append(hint)
    return hint


def reveal_solution(session: Dict[str, Any], confirm: bool, solution: Dict[str, Any]) -> bool:
    """
    Level 5. Only reveals when the learner explicitly confirms.
    `solution` is built by the caller (workflow.build_solution), which keeps
    patch generation out of this module.
    """
    if not confirm:
        return False
    session["solution_revealed"] = True
    session["solution"] = {**solution, "explanation": session["plan"]["solution_explanation"] or solution.get("explanation", "")}
    session["level"] = 5
    session["shown"].append({"level": 5, "name": LEVEL_NAMES[5], "text": session["solution"]["explanation"]})
    return True


def current_question(session: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Rotate through the plan's questions as the learner progresses."""
    questions = session["plan"]["questions"]
    if not questions:
        return None
    return questions[len(session["answers"]) % len(questions)]


# ----------------------------
# Answer evaluation
# ----------------------------
def _rubric_check(question: Dict[str, Any], answer: str) -> Optional[Dict[str, Any]]:
    groups: List[List[str]] = question.get("concepts") or []
    if not groups:
        return None
    text = answer.lower()
    matched = sum(1 for group in groups if any(word in text for word in group))
    if matched == len(groups):
        verdict, feedback = "correct", "Yes, that captures the key idea."
    elif matched > 0:
        verdict, feedback = "partially_correct", "You're on the right track. Can you say a little more about why it matters?"
    else:
        verdict, feedback = "incorrect", "Not quite yet. Try the next hint, then think about it again."
    return {
        "verdict": verdict,
        "feedback": feedback,
        "method": "offline",
        "note": "Offline check: it looks for the key ideas, so different wording is fine as long as the idea is there.",
    }


def _validate_judgement(data: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(data, dict):
        return None
    verdict = str(data.get("verdict", "")).strip().lower()
    if verdict not in ("correct", "partially_correct", "incorrect"):
        return None
    feedback = clean_str(data.get("feedback"))
    if feedback is None:
        return None
    return {"verdict": verdict, "feedback": feedback}


def evaluate_answer(session: Dict[str, Any], question: Dict[str, Any], answer: str, client: Any = None) -> Dict[str, Any]:
    answer = (answer or "").strip()
    if not answer:
        return {"verdict": "empty", "feedback": "Write your thinking first, even a short guess.", "method": "none", "note": ""}

    result: Optional[Dict[str, Any]] = None
    if can_call(client):
        judged, note = ask_json(
            client,
            "judge_system.txt",
            "judge_user.txt",
            {
                "ISSUE": json.dumps(session["issue"]),
                "QUESTION": question["q"],
                "ANSWER": answer,
                "CODE": number_lines(session["code"]),
            },
            _validate_judgement,
        )
        if judged is not None:
            result = {**judged, "method": "ai", "note": ""}

    if result is None:
        result = _rubric_check(question, answer)

    if result is None:
        result = {
            "verdict": "unavailable",
            "feedback": "This question needs the AI model to evaluate free-text answers.",
            "method": "none",
            "note": "",
        }

    session["answers"].append({"question": question["q"], "answer": answer, **result})
    return result
