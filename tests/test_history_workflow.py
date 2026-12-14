import pytest

from fakes import BrokenClient
from history import HistoryStore
from workflow import DEVELOPER, LEARNING, Workflow

DIV = "def avg(nums):\n    return sum(nums) / len(nums)\n"


@pytest.fixture
def store():
    s = HistoryStore(":memory:")
    yield s
    s.close()


def test_history_preserves_original_and_restore_adds_version(store):
    sid = store.create_session("v1", "developer")
    store.add_version(sid, "ai_patch", "ai", "v2", "proposal")
    store.add_version(sid, "rejected", "user", "v2", "no", decision_reason="too broad")
    store.add_version(sid, "applied", "ai", "v3", "yes")
    assert store.current_version(sid)["code"] == "v3"
    restored = store.restore(sid, 1, "go back")
    assert restored["kind"] == "restored" and restored["code"] == "v1" and restored["number"] == 5
    assert [v["kind"] for v in store.list_versions(sid)] == ["original", "ai_patch", "rejected", "applied", "restored"]
    assert store.original(sid)["code"] == "v1"
    assert store.get_version(sid, 3)["decision_reason"] == "too broad"
    assert "-v1" in store.compare(sid, 1, 4) and "+v3" in store.compare(sid, 1, 4)


def test_history_refuses_second_original(store):
    sid = store.create_session("x", "learning")
    with pytest.raises(ValueError):
        store.add_version(sid, "original", "user", "y", "again")


def test_learning_flow_never_reveals_or_applies_code(store):
    wf = Workflow(client=None, history=store)
    result = wf.start(DIV, LEARNING)
    assert result["issues"] and result["explanations"][0]["source"] == "library"
    session = wf.start_guide(result["issues"][0], DIV)
    assert session["solution"] is None
    assert store.current_version(result["session_id"])["code"] == DIV  # nothing applied

    attempt = "def avg(nums):\n    if not nums:\n        return 0.0\n    return sum(nums) / len(nums)\n"
    evaluation = wf.submit_attempt(session, attempt, result["session_id"])
    assert evaluation["resolved"] and session["resolved"]
    assert store.current_version(result["session_id"])["kind"] == "attempt"


def test_learning_attempt_that_misses_the_bug(store):
    wf = Workflow(client=None, history=store)
    result = wf.start(DIV, LEARNING)
    session = wf.start_guide(result["issues"][0], DIV)
    evaluation = wf.submit_attempt(session, "def avg(nums):\n    total = sum(nums)\n    return total / len(nums)\n", result["session_id"])
    assert not evaluation["resolved"] and evaluation["remaining"]


def test_developer_flow_propose_validate_decide(store):
    wf = Workflow(client=None, history=store)
    result = wf.start(DIV, DEVELOPER)
    patch = wf.propose(DIV, result["issues"])
    tests = wf.generate_tests(DIV, result["issues"])["tests"]
    validation = wf.validate(DIV, result["issues"], patch, tests)
    assert validation["tests"]["summary"]["fail"] == 0
    assert 0 <= validation["fix_confidence"]["score"] <= 99
    assert validation["decision"] in ("review", "auto_ok")
    wf.record_proposal(result["session_id"], patch, validation)
    wf.decide(result["session_id"], patch, validation, approve=False, reason="prefer returning 0")
    assert store.current_version(result["session_id"])["code"] == DIV  # rejection keeps the code
    wf.decide(result["session_id"], patch, validation, approve=True)
    assert store.current_version(result["session_id"])["code"] == patch["patched_code"]


def test_gemini_failure_falls_back_everywhere(store):
    wf = Workflow(client=BrokenClient(), history=store)
    result = wf.start(DIV, DEVELOPER)
    assert result["issues"]
    assert any("API Error" in log["message"] for log in result["logs"])
    patch = wf.propose(DIV, result["issues"])
    assert patch["edits"] and patch["source"] == "offline"
    mixed = "def f(x):\n    print(x)\n    try:\n        return 1 / x\n    except:\n        return 0\n"
    patch2 = wf.propose(mixed, wf.analyze_code(mixed))
    assert patch2["source"] == "offline"  # a failed AI is never labeled as an AI rewrite
