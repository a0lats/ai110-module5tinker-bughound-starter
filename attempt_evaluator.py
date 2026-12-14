"""
Evaluate a learner's own fix in Learning Mode.

Steps: check it runs, re-analyze it, check whether the target issue is gone,
look for new issues, run tests comparing it with the original, then give
feedback on what is right and what remains. It never shows an AI solution when
the learner's own fix already works.
"""

from typing import Any, Callable, Dict, List

import confidence
import offline_rules
import rule_library
import test_generator
from explainer import rule_id_for


def evaluate_attempt(
    original_code: str,
    attempt_code: str,
    target_issue: Dict[str, Any],
    analyze: Callable[[str], List[Dict[str, Any]]],
    run_tests: bool = True,
) -> Dict[str, Any]:
    if attempt_code.strip() == original_code.strip():
        return {"status": "unchanged", "resolved": False, "got_right": [], "remaining": [],
                "feedback": "You haven't changed the code yet. Edit it, then submit again.", "tests": None, "confidence": None}

    syntax = offline_rules.syntax_issue(attempt_code)
    if syntax is not None:
        return {"status": "syntax_error", "resolved": False, "got_right": [],
                "remaining": [f"Line {syntax['line']}: {syntax['msg']}"],
                "feedback": "Your version doesn't run yet because of a syntax error. Fix that first.", "tests": None, "confidence": None}

    tests_report = None
    if run_tests:
        generated = test_generator.offline_tests(original_code, [target_issue])
        tests_report = test_generator.run_comparison(original_code, attempt_code, generated)

    fix = confidence.fix_confidence(original_code, attempt_code, [target_issue], analyze, tests_report)
    resolved_by_analysis = not fix["still_present"]
    failing_bug_tests = [r for r in (tests_report or {}).get("rows", []) if r["kind"] in ("issue", "repeat") and r["status"] == "fail"]
    changed_behavior = [r for r in (tests_report or {}).get("rows", []) if r["kind"] == "regression" and r["status"] == "fail"]

    got_right: List[str] = ["Your code runs without syntax errors."]
    remaining: List[str] = []
    if resolved_by_analysis:
        got_right.append("BugHound no longer detects the issue you were working on.")
    else:
        remaining.append("The original issue is still detected. Look again at the line it points to.")
    if tests_report and tests_report.get("ran"):
        passed_bug = [r for r in tests_report["rows"] if r["kind"] in ("issue", "repeat") and r["status"] == "pass"]
        if passed_bug:
            got_right.append(f"{len(passed_bug)} test(s) aimed at the bug now pass.")
        for r in failing_bug_tests:
            remaining.append(f"Test {r['call']}: {r['why']}")
        for r in changed_behavior:
            remaining.append(f"Test {r['call']}: {r['why']}")
    for issue in fix["new_issues"]:
        remaining.append(f"New issue on line {issue.get('line')}: {issue.get('msg')}")

    resolved = resolved_by_analysis and not failing_bug_tests
    if resolved:
        rule = rule_library.get_rule(rule_id_for(target_issue))
        why = rule_library.fill(rule["solution_explanation"], target_issue) if rule else "Your change removes the cause of the problem."
        feedback = "Nice work, you fixed it yourself. " + why
        if changed_behavior or fix["new_issues"]:
            feedback += " Review the notes below, since something else changed too."
        status = "resolved"
    else:
        feedback = "Good effort. Some things are still open; check the list below or ask for the next hint."
        status = "not_yet"

    return {"status": status, "resolved": resolved, "got_right": got_right, "remaining": remaining,
            "feedback": feedback, "tests": tests_report, "confidence": fix}
