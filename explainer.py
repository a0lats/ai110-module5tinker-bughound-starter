"""
EXPLAIN stage: describe each issue before any code is changed.

Sources, in order:
1. rule_library.py, for issues found by offline rules (exact, deterministic text)
2. the AI model, for anything else (validated JSON)
3. a basic explanation built from the issue itself, clearly labeled as basic

An explanation never contains corrected code.
"""

import json
from typing import Any, Dict, Optional

import rule_library
from ai_utils import ask_json, clean_str, clean_str_list, number_lines


def _location(issue: Dict[str, Any]) -> str:
    line = issue.get("line")
    evidence = issue.get("evidence") or ""
    if line:
        return f"Line {line}" + (f": {evidence}" if evidence else "")
    return "Location not identified"


def _rule_id_for(issue: Dict[str, Any]) -> Optional[str]:
    rule_id = issue.get("rule_id")
    if rule_id:
        return str(rule_id)
    if issue.get("source") == "rule":
        return rule_library.LEGACY_TYPE_TO_RULE.get(str(issue.get("type")))
    return None


def _validate_explanation(data: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(data, dict):
        return None
    out = {}
    for key in ("title", "what", "why", "consequences", "direction"):
        value = clean_str(data.get(key))
        if value is None:
            return None
        out[key] = value
    concepts = clean_str_list(data.get("concepts"), max_items=4)
    if concepts is None:
        return None
    out["concepts"] = concepts
    return out


def explain_issue(issue: Dict[str, Any], code: str, client: Any = None) -> Dict[str, Any]:
    base = {
        "severity": issue.get("severity", "Medium"),
        "location": _location(issue),
        "line": issue.get("line"),
    }

    rule = rule_library.get_rule(_rule_id_for(issue))
    if rule is not None:
        return {
            **base,
            "title": rule_library.fill(rule["title"], issue),
            "what": rule_library.fill(rule["what"], issue),
            "why": rule_library.fill(rule["why"], issue),
            "consequences": rule_library.fill(rule["consequences"], issue),
            "concepts": list(rule["concepts"]),
            "direction": rule_library.fill(rule["direction"], issue),
            "source": "library",
            "note": "",
        }

    data, note = ask_json(
        client,
        "explain_system.txt",
        "explain_user.txt",
        {"ISSUE": json.dumps(issue), "CODE": number_lines(code)},
        _validate_explanation,
    )
    if data is not None:
        return {**base, **data, "source": "ai", "note": ""}

    return {
        **base,
        "title": str(issue.get("type", "Issue")),
        "what": str(issue.get("msg") or "An issue was detected."),
        "why": "A detailed explanation for this issue type needs the AI model.",
        "consequences": "Review the flagged line to judge the impact.",
        "concepts": [],
        "direction": "Start by reading the flagged line and asking what input could make it misbehave.",
        "source": "basic",
        "note": note,
    }


def explain_more(issue: Dict[str, Any], code: str, client: Any = None) -> Dict[str, str]:
    """A deeper explanation, on request."""
    rule = rule_library.get_rule(_rule_id_for(issue))
    if rule is not None and rule.get("more"):
        return {"text": rule_library.fill(rule["more"], issue), "source": "library"}

    def validate(data: Any) -> Optional[str]:
        return clean_str(data.get("more")) if isinstance(data, dict) else None

    text, note = ask_json(
        client,
        "explain_more_system.txt",
        "explain_more_user.txt",
        {"ISSUE": json.dumps(issue), "CODE": number_lines(code)},
        validate,
    )
    if text is not None:
        return {"text": text, "source": "ai"}
    return {"text": f"No deeper explanation is available offline for this issue. ({note})", "source": "unavailable"}


def rule_id_for(issue: Dict[str, Any]) -> Optional[str]:
    """Public accessor used by hints and patching."""
    return _rule_id_for(issue)
