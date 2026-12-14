from bughound_agent import BugHoundAgent
from llm_client import LLMError
from schemas import normalize_severity, validate_issue, validate_issue_list

MIXED = (
    "# TODO: replace with real implementation\n"
    "def compute(x, y):\n"
    "    print('computing...')\n"
    "    try:\n"
    "        return x / y\n"
    "    except:\n"
    "        return 0\n"
)


class FailingClient:
    def complete(self, system_prompt, user_prompt):
        raise LLMError("quota exceeded")


class LineClient:
    """Returns a valid issue list with a line number and evidence."""

    def __init__(self, payload):
        self.payload = payload

    def complete(self, system_prompt, user_prompt):
        if "Return ONLY valid JSON" in system_prompt:
            return self.payload
        return "def compute(x, y):\n    return x / y\n"


def test_offline_issues_have_line_numbers_and_evidence():
    issues = BugHoundAgent(client=None).analyze(MIXED)
    by_type = {i["type"]: i for i in issues}
    assert by_type["Maintainability"]["line"] == 1
    assert by_type["Code Quality"]["line"] == 3
    assert by_type["Reliability"]["line"] == 6
    assert by_type["Reliability"]["evidence"] == "except:"
    assert all(i["source"] == "rule" for i in issues)


def test_offline_mode_produces_a_real_fix_not_a_placeholder():
    result = BugHoundAgent(client=None).run(MIXED)
    fixed = result["fixed_code"]
    assert "MockClient" not in fixed
    assert "except Exception as e:" in fixed
    assert "logging.info(" in fixed


def test_api_failure_is_logged_so_the_ui_can_warn():
    result = BugHoundAgent(client=FailingClient()).run(MIXED)
    messages = [log["message"] for log in result["logs"]]
    assert any("API Error" in m for m in messages)
    assert result["issues"]  # still fell back to offline rules


def test_ai_line_numbers_are_kept_when_valid():
    payload = '[{"type": "Reliability", "severity": "high", "msg": "bare except", "line": 6, "evidence": "except:"}]'
    issues = BugHoundAgent(client=LineClient(payload)).analyze(MIXED)
    assert issues[0]["line"] == 6
    assert issues[0]["severity"] == "High"
    assert issues[0]["source"] == "ai"


def test_ai_out_of_range_line_is_recovered_from_evidence():
    payload = '[{"type": "Reliability", "severity": "High", "msg": "bare except", "line": 99, "evidence": "except:"}]'
    issues = BugHoundAgent(client=LineClient(payload)).analyze(MIXED)
    assert issues[0]["line"] == 6


def test_unknown_severity_defaults_to_medium():
    assert normalize_severity("catastrophic") == "Medium"
    assert normalize_severity(None) == "Medium"


def test_validator_drops_junk_entries():
    assert validate_issue("not a dict") is None
    assert validate_issue_list("not a list") is None
    assert validate_issue_list([{"msg": "ok"}, 42, None]) == [
        {"type": "Issue", "severity": "Medium", "msg": "ok", "line": None, "evidence": "", "source": "ai"}
    ]
