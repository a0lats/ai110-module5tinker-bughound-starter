"""
Validation for structured data coming back from an AI model.

Every structured AI response goes through a function in this module before the
rest of BugHound uses it. Anything malformed is dropped or repaired to a safe
default, so a bad response can never crash the app or skew a score.
"""

from typing import Any, Dict, List, Optional

VALID_SEVERITIES = {"low": "Low", "medium": "Medium", "high": "High"}


def normalize_severity(value: Any) -> str:
    """Map a severity to Low/Medium/High. Unknown values become Medium (safer than zero risk)."""
    key = str(value or "").strip().lower()
    return VALID_SEVERITIES.get(key, "Medium")


def _coerce_line(value: Any, max_line: Optional[int]) -> Optional[int]:
    """Turn a line value into a valid 1-based line number, or None if it isn't one."""
    try:
        line = int(value)
    except (TypeError, ValueError):
        return None
    if line < 1:
        return None
    if max_line is not None and line > max_line:
        return None
    return line


def find_evidence_line(code: str, evidence: str) -> Optional[int]:
    """Return the first line number whose text contains the evidence snippet."""
    snippet = (evidence or "").strip()
    if not snippet:
        return None
    for number, text in enumerate(code.splitlines(), start=1):
        if snippet in text:
            return number
    return None


def validate_issue(item: Any, code: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Validate one issue object. Returns a normalized dict, or None if it is unusable.

    Normalized shape:
      type (str), severity (Low|Medium|High), msg (str),
      line (int or None), evidence (str), source ("rule" | "ai")
    """
    if not isinstance(item, dict):
        return None

    msg = str(item.get("msg", "")).strip()
    issue_type = str(item.get("type", "Issue")).strip() or "Issue"
    if not msg and issue_type == "Issue":
        return None  # nothing meaningful to show

    max_line = len(code.splitlines()) if code is not None else None
    evidence = str(item.get("evidence", "")).strip()
    line = _coerce_line(item.get("line"), max_line)

    # If the model named the code but not a valid line, locate it ourselves.
    if line is None and code is not None and evidence:
        line = find_evidence_line(code, evidence)

    # If the model gave a line but no evidence, take the evidence from the code.
    if line is not None and not evidence and code is not None:
        evidence = code.splitlines()[line - 1].strip()

    source = str(item.get("source", "ai")).strip().lower()
    if source not in ("rule", "ai"):
        source = "ai"

    issue = {
        "type": issue_type,
        "severity": normalize_severity(item.get("severity")),
        "msg": msg,
        "line": line,
        "evidence": evidence,
        "source": source,
    }
    rule_id = item.get("rule_id")
    if isinstance(rule_id, str) and rule_id.strip():
        issue["rule_id"] = rule_id.strip()
    return issue


def validate_issue_list(arr: Any, code: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    """Validate a list of issues. Returns None if the input is not a list at all."""
    if not isinstance(arr, list):
        return None
    issues = []
    for item in arr:
        issue = validate_issue(item, code)
        if issue is not None:
            issues.append(issue)
    return issues
