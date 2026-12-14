"""
Confidence scoring, kept separate from risk.

Risk (reliability/risk_assessor.py) asks: how dangerous is it to apply this change?
Confidence (this module) asks: how strongly does the evidence support the
diagnosis and the fix?

Confidence is NEVER used to decide auto-fixing; that stays with the risk policy.
Every score is built from explicit, documented point rules, and every rule that
fires adds a plain-language reason. Scores are capped at 99: BugHound never
claims certainty.

ISSUE CONFIDENCE (per issue)
  start: 85 if found by a deterministic rule, 60 if found by the AI model
  +10  the quoted evidence really appears on the reported line
  -15  AI issue with no line or no evidence that matches the code
  +15  AI issue that an offline rule also found (same line or same rule type)
  -20  the code does not parse, so non-syntax diagnoses are less reliable

FIX CONFIDENCE (for a proposed patch or attempt)
  0    no change was produced
  start: 50
  +10  the new code parses           (if it does not parse: capped at 5)
  +15  the diagnosed issues are no longer detected
  -25  for each diagnosed issue still detected (max -50)
  -15  the change introduces new issues
  -10  the patch is flagged as larger than needed
  tests (only when tests were actually run):
  +15  every bug-targeted test passes      -20  any bug-targeted test fails
  +10  every behavior-preservation test passes   -15  any of them fails
  no tests run: no bonus, and the explanation says the fix is not yet validated
"""

from typing import Any, Callable, Dict, List, Optional

import offline_rules

MAX_CONFIDENCE = 99


def _clamp(value: int) -> int:
    return max(0, min(MAX_CONFIDENCE, value))


def _evidence_matches(issue: Dict[str, Any], code: str) -> bool:
    line, evidence = issue.get("line"), (issue.get("evidence") or "").strip()
    lines = code.splitlines()
    if not line or not evidence or line > len(lines):
        return False
    return evidence in lines[line - 1]


def _same_finding(ai_issue: Dict[str, Any], rule_issue: Dict[str, Any]) -> bool:
    if ai_issue.get("line") and ai_issue.get("line") == rule_issue.get("line"):
        return True
    return str(ai_issue.get("type", "")).lower() == str(rule_issue.get("type", "")).lower()


def issue_confidence(issue: Dict[str, Any], code: str, rule_issues: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    reasons: List[str] = []
    from_rule = issue.get("source") == "rule"
    score = 85 if from_rule else 60
    reasons.append("Found by a deterministic rule." if from_rule else "Found by the AI model, which can be wrong.")

    if _evidence_matches(issue, code):
        score += 10
        reasons.append("The quoted code appears on the reported line.")
    elif not from_rule:
        score -= 15
        reasons.append("The AI did not point to code that matches the reported line.")

    if not from_rule and rule_issues:
        if any(_same_finding(issue, r) for r in rule_issues):
            score += 15
            reasons.append("An offline rule found the same problem independently.")

    if issue.get("rule_id") != "syntax_error" and not offline_rules.parses(code):
        score -= 20
        reasons.append("The code does not parse, which makes other diagnoses less reliable.")

    return {"score": _clamp(score), "reasons": reasons}


def _still_present(target: Dict[str, Any], issues_after: List[Dict[str, Any]]) -> bool:
    rid = target.get("rule_id")
    for issue in issues_after:
        if rid and issue.get("rule_id") == rid:
            return True
        if not rid and str(issue.get("type", "")).lower() == str(target.get("type", "")).lower():
            return True
    return False


def _signature(issue: Dict[str, Any]) -> str:
    return str(issue.get("rule_id") or issue.get("type", "")).lower()


def fix_confidence(
    original_code: str,
    new_code: str,
    target_issues: List[Dict[str, Any]],
    analyze: Callable[[str], List[Dict[str, Any]]],
    test_report: Optional[Dict[str, Any]] = None,
    patch_flags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    reasons: List[str] = []
    if not new_code.strip() or new_code.strip() == original_code.strip():
        return {"score": 0, "reasons": ["No change was produced."], "validated": False, "still_present": target_issues, "new_issues": []}

    score = 50
    parses = offline_rules.parses(new_code)
    if parses:
        score += 10
        reasons.append("The new code parses as valid Python.")
    else:
        reasons.append("The new code does not parse, so it cannot run.")

    issues_after = analyze(new_code)
    still = [t for t in target_issues if _still_present(t, issues_after)]
    if not still:
        score += 15
        reasons.append("The diagnosed issues are no longer detected.")
    else:
        score -= min(50, 25 * len(still))
        reasons.append(f"{len(still)} diagnosed issue(s) are still detected.")

    before_sigs = {_signature(i) for i in analyze(original_code)}
    new_issues = [i for i in issues_after if _signature(i) not in before_sigs]
    if new_issues:
        score -= 15
        reasons.append(f"The change introduces {len(new_issues)} new issue(s).")

    if patch_flags:
        score -= 10
        reasons.append("The patch is larger than the diagnosis needs.")

    validated = False
    if test_report and test_report.get("ran"):
        rows = test_report.get("rows", [])
        bug_rows = [r for r in rows if r["kind"] in ("issue", "repeat")]
        keep_rows = [r for r in rows if r["kind"] in ("regression", "ai")]
        if bug_rows:
            validated = True
            if all(r["status"] == "pass" for r in bug_rows):
                score += 15
                reasons.append("Every bug-targeted test passes.")
            elif any(r["status"] == "fail" for r in bug_rows):
                score -= 20
                reasons.append("A bug-targeted test still fails.")
        graded = [r for r in keep_rows if r["status"] in ("pass", "fail")]
        if graded:
            validated = True
            if all(r["status"] == "pass" for r in graded):
                score += 10
                reasons.append("Normal behavior is preserved in every comparison test.")
            else:
                score -= 15
                reasons.append("Some comparison tests show the change altered normal behavior.")
    if not validated:
        reasons.append("Not yet validated by tests.")

    if not parses:
        score = min(score, 5)

    return {"score": _clamp(score), "reasons": reasons, "validated": validated, "still_present": still, "new_issues": new_issues}


def summarize(issue_scores: List[int], fix: Optional[Dict[str, Any]]) -> str:
    """One-sentence explanation for the UI."""
    if not issue_scores:
        return "No issues to score."
    issue_part = "The issues are clearly identifiable" if min(issue_scores) >= 80 else "Some diagnoses rely on the AI model and are less certain"
    if fix is None:
        return issue_part + ", and no fix has been proposed yet."
    if fix["score"] == 0:
        return issue_part + ", but no fix was produced."
    if not fix["validated"]:
        return issue_part + ", but the proposed correction has not yet been validated by tests."
    if fix["score"] >= 80:
        return issue_part + ", and the tests support the proposed correction."
    return issue_part + ", but the evidence for the proposed correction is mixed."
