import explainer
import hints
from bughound_agent import BugHoundAgent
from fakes import BrokenClient, ScriptedClient

DIV = "def avg(nums):\n    return sum(nums) / len(nums)\n"


def first_issue(code):
    return BugHoundAgent(client=None).analyze(code)[0]


def test_library_explanation_has_all_fields_and_no_code_fix():
    issue = first_issue(DIV)
    e = explainer.explain_issue(issue, DIV)
    for key in ("title", "severity", "location", "what", "why", "consequences", "concepts", "direction"):
        assert e[key]
    assert e["source"] == "library"
    assert "Line 2" in e["location"]
    assert "raise ValueError" not in e["direction"]


def test_ai_explanation_validated_and_basic_fallback():
    ai_issue = {"type": "Logic", "severity": "Medium", "msg": "off by one", "line": 2, "evidence": "", "source": "ai"}
    good = ScriptedClient({"patient programming tutor": {"title": "Off by one", "what": "w", "why": "y", "consequences": "c", "concepts": ["loops"], "direction": "d"}})
    assert explainer.explain_issue(ai_issue, DIV, good)["source"] == "ai"
    bad = ScriptedClient({"patient programming tutor": {"title": "missing fields"}})
    assert explainer.explain_issue(ai_issue, DIV, bad)["source"] == "basic"
    assert explainer.explain_issue(ai_issue, DIV, BrokenClient())["source"] == "basic"


def test_hints_progress_one_level_at_a_time_and_stop_before_solution():
    session = hints.new_session(first_issue(DIV), DIV)
    levels = [hints.next_hint(session)["level"] for _ in range(4)]
    assert levels == [1, 2, 3, 4]
    assert hints.next_hint(session) is None  # level 5 is never automatic
    assert session["solution_revealed"] is False
    assert "line 2" in session["shown"][1]["text"].lower()


def test_solution_requires_explicit_confirmation():
    session = hints.new_session(first_issue(DIV), DIV)
    assert hints.reveal_solution(session, confirm=False, solution={"patched_code": "x"}) is False
    assert session["solution_revealed"] is False
    assert hints.reveal_solution(session, confirm=True, solution={"patched_code": "x"}) is True
    assert session["level"] == 5 and session["solution"]["explanation"]


def test_offline_answer_check_accepts_different_wording():
    session = hints.new_session(first_issue(DIV), DIV)
    q = hints.current_question(session)
    assert hints.evaluate_answer(session, q, "It crashes because you can't divide by zero")["verdict"] == "correct"
    assert hints.evaluate_answer(session, q, "it returns a string")["verdict"] == "incorrect"
    assert hints.evaluate_answer(session, q, "   ")["verdict"] == "empty"


def test_ai_judge_used_when_available_with_rubric_fallback():
    session = hints.new_session(first_issue(DIV), DIV)
    q = hints.current_question(session)
    judge = ScriptedClient({"grading a learner": {"verdict": "partially_correct", "feedback": "Close."}})
    assert hints.evaluate_answer(session, q, "something", judge)["method"] == "ai"
    assert hints.evaluate_answer(session, q, "ZeroDivisionError", BrokenClient())["method"] == "offline"


def test_ai_hint_plan_needs_four_hints():
    ai_issue = {"type": "Logic", "severity": "Medium", "msg": "x", "line": 1, "evidence": "", "source": "ai"}
    ok = ScriptedClient({"guides learners": {"hints": ["a", "b", "c", "d"], "questions": ["q?"], "solution_explanation": "s"}})
    assert hints.build_hint_plan(ai_issue, DIV, ok)["source"] == "ai"
    short = ScriptedClient({"guides learners": {"hints": ["a"], "questions": [], "solution_explanation": "s"}})
    assert hints.build_hint_plan(ai_issue, DIV, short)["source"] == "unavailable"
