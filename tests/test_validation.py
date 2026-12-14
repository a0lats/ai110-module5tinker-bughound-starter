import confidence
import patcher
import test_generator
from bughound_agent import BugHoundAgent
from fakes import ScriptedClient
from sandbox import run_tests_isolated

ORIG = "def avg(nums):\n    return sum(nums) / len(nums)\n"
FIXED = "def avg(nums):\n    if not nums:\n        raise ValueError('empty')\n    return sum(nums) / len(nums)\n"
analyze = BugHoundAgent(client=None).analyze


def test_sandbox_isolates_and_limits():
    tests = [{"id": "1", "function": "f", "args": [1]}, {"id": "2", "function": "g", "args": [1]}]
    code = "def f(n):\n    while True:\n        pass\n\ndef g(n):\n    return n + 1\n"
    run = run_tests_isolated(code, tests)
    assert run["results"]["1"]["exception"] == "Timeout"
    assert run["results"]["2"]["value"] == "2"


def test_sandbox_blocks_large_file_writes():
    code = "def f(n):\n    open('big.txt','w').write('x' * 5_000_000)\n    return 1\n"
    run = run_tests_isolated(code, [{"id": "1", "function": "f", "args": [1]}])
    assert run["results"]["1"]["ok"] is False


def test_tests_reproduce_bug_on_original_and_pass_on_fix():
    issues = analyze(ORIG)
    tests = test_generator.offline_tests(ORIG, issues)
    report = test_generator.run_comparison(ORIG, FIXED, tests)
    issue_rows = [r for r in report["rows"] if r["kind"] == "issue"]
    assert issue_rows and all(r["status"] == "pass" and r["reproduced_bug"] for r in issue_rows)
    assert report["summary"]["fail"] == 0
    assert report["disclaimer"]


def test_regression_test_catches_changed_behavior():
    broken = "def avg(nums):\n    if not nums:\n        return 0\n    return sum(nums)\n"
    report = test_generator.run_comparison(ORIG, broken, test_generator.offline_tests(ORIG, analyze(ORIG)))
    assert any(r["kind"] == "regression" and r["status"] == "fail" for r in report["rows"])


def test_repeat_test_detects_shared_default():
    code = "def add(x, items=[]):\n    items.append(x)\n    return items\n"
    fixed = "def add(x, items=None):\n    if items is None:\n        items = []\n    items.append(x)\n    return items\n"
    tests = test_generator.offline_tests(code, analyze(code))
    original_only = test_generator.run_comparison(code, code + "\n", tests)
    assert any(r["kind"] == "repeat" and r["status"] == "fail" for r in original_only["rows"])
    assert all(r["status"] != "fail" for r in test_generator.run_comparison(code, fixed, tests)["rows"])


def test_ai_tests_are_validated_as_data():
    client = ScriptedClient({"careful test designer": {"tests": [
        {"function": "avg", "args": [[2, 4]], "category": "normal", "expect": {"kind": "returns", "value": 3.0}, "explanation": "mean"},
        {"function": "nope", "args": [], "category": "normal", "expect": {"kind": "no_exception"}, "explanation": "bad function"},
        {"function": "avg", "args": [[]], "category": "edge", "expect": {"kind": "raises", "exception": "ValueError"}, "explanation": "empty"},
    ]}})
    tests = test_generator.ai_tests(ORIG, [], client)["tests"]
    assert [t["function"] for t in tests] == ["avg", "avg"]
    report = test_generator.run_comparison(ORIG, FIXED, tests)
    assert [r["status"] for r in report["rows"]] == ["pass", "pass"]


def test_patch_only_changes_intended_lines():
    code = "# keep me\ndef f(x):\n    if x == None:\n        return 0\n    return x  # keep\n"
    patch = patcher.propose_patch(code, analyze(code))
    assert patch["patched_code"] == "# keep me\ndef f(x):\n    if x is None:\n        return 0\n    return x  # keep\n"
    assert patch["described"][0]["removed"] == ["    if x == None:"]


def test_patch_validation_rejects_overlaps_and_out_of_range():
    _, errors = patcher.validate_edits([{"start": 1, "end": 2, "replacement": "a"}, {"start": 2, "end": 2, "replacement": "b"}], 3)
    assert any("overlap" in e for e in errors)
    edits, errors = patcher.validate_edits([{"start": 9, "end": 9, "replacement": "a"}], 3)
    assert not edits and errors


def test_unfixable_issue_explains_why():
    code = "def f():\n    return 1\n    x = 2\n"
    patch = patcher.propose_patch(code, analyze(code))
    assert patch["edits"] == [] and patch["unpatched"][0]["reason"]


def test_bad_ai_patch_falls_back_to_rewrite_conversion():
    client = ScriptedClient({"cautious repair agent": {"edits": [{"start_line": 99, "end_line": 99, "replacement": "x", "reason": "r"}]}})
    rewrite = lambda code, issues: FIXED
    patch = patcher.propose_patch(ORIG, analyze(ORIG), client, rewrite)
    assert patch["source"] == "ai_rewrite" and patch["patched_code"] == FIXED
    assert any("rewrite" in f.lower() for f in patch["flags"])


def test_confidence_is_independent_and_explained():
    issue = analyze(ORIG)[0]
    ic = confidence.issue_confidence(issue, ORIG)
    assert ic["score"] == 95 and ic["reasons"]
    ai_issue = {**issue, "source": "ai", "evidence": "nonsense"}
    assert confidence.issue_confidence(ai_issue, ORIG)["score"] < ic["score"]

    unvalidated = confidence.fix_confidence(ORIG, FIXED, [issue], analyze)
    assert unvalidated["validated"] is False and "Not yet validated by tests." in unvalidated["reasons"]
    report = test_generator.run_comparison(ORIG, FIXED, test_generator.offline_tests(ORIG, [issue]))
    validated = confidence.fix_confidence(ORIG, FIXED, [issue], analyze, report)
    assert validated["validated"] and validated["score"] > unvalidated["score"]
    assert confidence.fix_confidence(ORIG, ORIG, [issue], analyze)["score"] == 0
    assert confidence.fix_confidence(ORIG, "def avg(:\n", [issue], analyze)["score"] <= 5


def test_rename_touches_only_real_uses_in_scope():
    code = "def total(list):\n    s = 'list'  # list\n    return sum(list), obj.list\n\nkeep = 1\n"
    patch = patcher.propose_patch(code, analyze(code))
    assert patch["patched_code"] == "def total(items):\n    s = 'list'  # list\n    return sum(items), obj.list\n\nkeep = 1\n"
    assert "Rename `list` to `items`" in patch["described"][0]["reason"]


def test_rename_suggestion_avoids_existing_names():
    assert patcher.suggest_name("list", "items = 1\nitems2 = 2") == "items3"
