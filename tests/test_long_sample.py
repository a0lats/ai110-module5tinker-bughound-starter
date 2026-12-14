import os

import patcher
import test_generator
from bughound_agent import BugHoundAgent

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = open(os.path.join(HERE, "sample_code", "grade_tracker.py"), encoding="utf-8").read()


def test_long_sample_end_to_end_offline():
    analyze = BugHoundAgent(client=None).analyze
    issues = analyze(CODE)
    rules = {i.get("rule_id") for i in issues}
    assert {"possible_zero_division", "mutable_default", "none_comparison", "unreachable_code",
            "swallowed_exception", "shadowed_builtin", "open_without_with", "bare_except",
            "print_statement", "todo_comment"} <= rules

    patch = patcher.propose_patch(CODE, issues)
    assert patch["edits"] and not patch["flags"]
    remaining = {i.get("rule_id") for i in analyze(patch["patched_code"])}
    assert not ({"possible_zero_division", "mutable_default", "none_comparison", "shadowed_builtin", "bare_except"} & remaining)

    tests = test_generator.offline_tests(CODE, issues)
    assert {"average", "percent_change", "add_student"} <= {t["function"] for t in tests}
    report = test_generator.run_comparison(CODE, patch["patched_code"], tests)
    assert report["summary"]["fail"] == 0
    assert any(r["reproduced_bug"] for r in report["rows"])
