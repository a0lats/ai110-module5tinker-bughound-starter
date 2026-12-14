"""
TEST stage: generate test cases, run them in the sandbox against the original
and the proposed code, and compare.

Two generators:
- offline: reads each function's parameters with `ast` and builds normal, edge
  and invalid inputs. Expectations are behavioral, because offline mode cannot
  know the "right" answer:
    regression  the fix should behave the same as the original on normal input
    issue       targets a detected bug, e.g. a zero denominator must not raise
                ZeroDivisionError after the fix
    repeat      calls a function twice with its defaults; results should match
                (catches shared mutable defaults)
    explore     invalid input; the result is shown, not graded
- AI: the model proposes test cases as JSON data (function name, JSON
  arguments, expectation). The data is validated; no AI-written code is run.

A passing suite is evidence, not proof, that the code is correct.
"""

import ast
import json
import re
from typing import Any, Dict, List, Optional

from ai_utils import ask_json, number_lines
from sandbox import run_tests_isolated

DISCLAIMER = "Passing tests are evidence, not proof. They only check the cases listed here."

LIST_HINTS = ("nums", "numbers", "items", "values", "data", "list", "arr", "scores", "elements", "xs", "lst")
STR_HINTS = ("name", "text", "word", "msg", "message", "s", "string", "path", "filename", "title", "label")
MAX_FUNCTIONS = 8
MAX_TESTS_PER_FUNCTION = 7


def extract_functions(code: str) -> List[Dict[str, Any]]:
    """Top-level functions with simple positional parameters."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    funcs = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or isinstance(node, ast.AsyncFunctionDef):
            continue
        if node.args.vararg or node.args.kwarg or node.args.kwonlyargs:
            continue
        params = [a.arg for a in node.args.args]
        funcs.append(
            {
                "name": node.name,
                "params": params,
                "n_defaults": len(node.args.defaults),
                "start": node.lineno,
                "end": getattr(node, "end_lineno", node.lineno),
                "mutable_default": any(isinstance(d, (ast.List, ast.Dict, ast.Set)) for d in node.args.defaults),
            }
        )
    return funcs


def _kind_of(param: str) -> str:
    p = param.lower()
    if any(h == p or p.endswith(h) for h in LIST_HINTS):
        return "list"
    if any(h == p for h in STR_HINTS):
        return "str"
    return "num"


NORMAL = {"list": [1, 2, 3], "str": "abc", "num": 4}
EDGE = {"list": [], "str": "", "num": 0}
EDGE_LABEL = {"list": "an empty list", "str": "an empty string", "num": "zero"}


def _issues_in(func: Dict[str, Any], issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [i for i in issues if i.get("line") and func["start"] <= i["line"] <= func["end"]]


def offline_tests(code: str, issues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tests: List[Dict[str, Any]] = []
    functions = extract_functions(code)
    # Test functions that contain detected issues first, so long files still cover the bugs.
    functions.sort(key=lambda f: (0 if _issues_in(f, issues) else 1, f["start"]))
    for func in functions[:MAX_FUNCTIONS]:
        name, params = func["name"], func["params"]
        required = params[: len(params) - func["n_defaults"]] if func["n_defaults"] else params
        kinds = [_kind_of(p) for p in required]
        related = _issues_in(func, issues)
        div_issues = [i for i in related if i.get("rule_id") == "possible_zero_division"]
        # Text to the right of each division, e.g. "len(scores)" or "old * 100".
        denominators = " ".join(str(i.get("evidence", "")).split("/", 1)[-1] for i in div_issues)
        normal_args = [NORMAL[k] for k in kinds]
        made = []

        made.append(
            {
                "function": name,
                "args": normal_args,
                "category": "normal",
                "kind": "regression",
                "explanation": f"Calls {name} with typical input. The fix should behave exactly like the original here.",
            }
        )
        for index, (param, kind) in enumerate(zip(required, kinds)):
            edge_args = list(normal_args)
            edge_args[index] = EDGE[kind]
            is_issue_test = bool(div_issues) and kind in ("num", "list") and re.search(rf"\b{re.escape(param)}\b", denominators) is not None
            made.append(
                {
                    "function": name,
                    "args": edge_args,
                    "category": "edge",
                    "kind": "issue" if is_issue_test else "regression",
                    "target_exception": "ZeroDivisionError" if is_issue_test else None,
                    "explanation": (
                        f"Passes {EDGE_LABEL[kind]} as `{param}`. This is the case that can divide by zero, so the fixed code must not raise ZeroDivisionError."
                        if is_issue_test
                        else f"Passes {EDGE_LABEL[kind]} as `{param}`, a common edge case. The fix should behave like the original."
                    ),
                }
            )
            if kind == "num":
                neg_args = list(normal_args)
                neg_args[index] = -3
                made.append(
                    {
                        "function": name,
                        "args": neg_args,
                        "category": "edge",
                        "kind": "regression",
                        "explanation": f"Passes a negative number as `{param}`. The fix should behave like the original.",
                    }
                )
        if required:
            made.append(
                {
                    "function": name,
                    "args": [None] + normal_args[1:],
                    "category": "invalid",
                    "kind": "explore",
                    "explanation": f"Passes None as `{required[0]}`. This shows how {name} handles invalid input; it is not graded.",
                }
            )
        if func["mutable_default"]:
            made.append(
                {
                    "function": name,
                    "args": normal_args,
                    "repeat": 2,
                    "category": "edge",
                    "kind": "repeat",
                    "explanation": f"Calls {name} twice in a row with the same input. Both calls should return the same thing; if not, a shared default is leaking between calls.",
                }
            )
        tests.extend(made[:MAX_TESTS_PER_FUNCTION])

    for number, test in enumerate(tests, start=1):
        test["id"] = f"T{number}"
        test["source"] = "offline"
        test.setdefault("repeat", 1)
    return tests


# ----------------------------
# AI-generated tests (as data)
# ----------------------------
def _is_json_literal(value: Any) -> bool:
    try:
        json.dumps(value)
        return True
    except (TypeError, ValueError):
        return False


def _validate_ai_tests(data: Any, functions: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    if isinstance(data, dict):
        data = data.get("tests")
    if not isinstance(data, list):
        return None
    by_name = {f["name"]: f for f in functions}
    tests = []
    for item in data[:12]:
        if not isinstance(item, dict):
            continue
        func = by_name.get(item.get("function"))
        args = item.get("args", [])
        if func is None or not isinstance(args, list) or not _is_json_literal(args):
            continue
        required = len(func["params"]) - func["n_defaults"]
        if not (required <= len(args) <= len(func["params"])):
            continue
        expect = item.get("expect") or {}
        kind = str(expect.get("kind", "")).strip()
        if kind not in ("returns", "raises", "no_exception", "same_as_original"):
            continue
        if kind == "returns" and ("value" not in expect or not _is_json_literal(expect["value"])):
            continue
        if kind == "raises" and not isinstance(expect.get("exception"), str):
            continue
        category = item.get("category") if item.get("category") in ("normal", "edge", "invalid") else "normal"
        explanation = str(item.get("explanation", "")).strip() or "Checks the function's behavior for this input."
        tests.append(
            {
                "function": func["name"],
                "args": args,
                "category": category,
                "kind": "ai",
                "expect": {k: v for k, v in expect.items() if k in ("kind", "value", "exception")},
                "explanation": explanation[:400],
            }
        )
    return tests or None


def ai_tests(code: str, issues: List[Dict[str, Any]], client: Any) -> Dict[str, Any]:
    functions = extract_functions(code)
    if not functions:
        return {"tests": [], "note": "No testable top-level functions were found."}
    tests, note = ask_json(
        client,
        "testgen_system.txt",
        "testgen_user.txt",
        {
            "ISSUES": json.dumps(issues),
            "FUNCTIONS": json.dumps([{"name": f["name"], "params": f["params"]} for f in functions]),
            "CODE": number_lines(code),
        },
        lambda d: _validate_ai_tests(d, functions),
    )
    if tests is None:
        return {"tests": [], "note": note}
    for number, test in enumerate(tests, start=1):
        test["id"] = f"A{number}"
        test["source"] = "ai"
        test["repeat"] = 1
    return {"tests": tests, "note": "ok"}


def generate_tests(code: str, issues: List[Dict[str, Any]], client: Any = None) -> Dict[str, Any]:
    """Offline tests always; AI tests added when a model is available."""
    tests = offline_tests(code, issues)
    notes = []
    if not tests:
        notes.append("No testable top-level functions were found, so no offline tests could be generated.")
    if client is not None:
        extra = ai_tests(code, issues, client)
        tests.extend(extra["tests"])
        if extra["note"] != "ok":
            notes.append(f"AI test generation: {extra['note']}")
    return {"tests": tests, "notes": notes}


# ----------------------------
# Running and judging
# ----------------------------
def _outcome(result: Optional[Dict[str, Any]]) -> str:
    if result is None:
        return "not run"
    if result.get("ok"):
        return f"returned {result.get('value')}"
    return f"raised {result.get('exception')}: {result.get('message', '')}".rstrip(": ")


def _judge(test: Dict[str, Any], before: Optional[Dict[str, Any]], after: Optional[Dict[str, Any]]) -> Dict[str, str]:
    kind = test["kind"]
    if after is None:
        return {"status": "error", "why": "The test did not run on the proposed code."}

    if kind == "explore":
        return {"status": "observed", "why": "Invalid input, shown for information only."}

    if kind == "issue":
        target = test.get("target_exception")
        if not after.get("ok") and after.get("exception") == target:
            return {"status": "fail", "why": f"The proposed code still raises {target} for this input, so the bug is not fixed."}
        if not after.get("ok") and after.get("exception") in ("Timeout", "LoadError", "MissingFunction"):
            return {"status": "fail", "why": f"The proposed code could not complete this test ({after.get('exception')})."}
        return {"status": "pass", "why": f"The proposed code handles this input without raising {target}."}

    if kind == "repeat":
        values = after.get("repeat_values") or []
        if len(values) == 2 and values[0] == values[1]:
            return {"status": "pass", "why": "Both calls returned the same result, so nothing leaks between calls."}
        return {"status": "fail", "why": f"The two calls returned different results ({values}), so state is leaking between calls."}

    if kind == "regression":
        if before is None:
            return {"status": "observed", "why": "No original result to compare against."}
        if not before.get("ok"):
            if after.get("ok"):
                return {"status": "pass", "why": "The original crashed on this input and the proposed code now handles it."}
            if after.get("exception") == before.get("exception"):
                return {"status": "observed", "why": "Both versions raise the same error here; behavior did not change."}
            return {"status": "observed", "why": "Both versions raise an error here, but different ones; review whether that is intended."}
        if after.get("ok") and after.get("value") == before.get("value"):
            return {"status": "pass", "why": "Same result as the original, so normal behavior is preserved."}
        return {"status": "fail", "why": f"The original {_outcome(before)}, but the proposed code {_outcome(after)}. The fix changed normal behavior."}

    if kind == "ai":
        expect = test.get("expect", {})
        ek = expect.get("kind")
        if ek == "returns":
            want = repr(expect.get("value"))
            if after.get("ok") and after.get("value") == want:
                return {"status": "pass", "why": f"Returned {want} as expected."}
            return {"status": "fail", "why": f"Expected it to return {want}, but it {_outcome(after)}."}
        if ek == "raises":
            want = expect.get("exception")
            if not after.get("ok") and after.get("exception") == want:
                return {"status": "pass", "why": f"Raised {want} as expected."}
            return {"status": "fail", "why": f"Expected {want}, but it {_outcome(after)}."}
        if ek == "no_exception":
            if after.get("ok"):
                return {"status": "pass", "why": "Completed without an error, as expected."}
            return {"status": "fail", "why": f"Expected no error, but it {_outcome(after)}."}
        if ek == "same_as_original":
            if before and before.get("ok") == after.get("ok") and before.get("value") == after.get("value") and before.get("exception") == after.get("exception"):
                return {"status": "pass", "why": "Behaves the same as the original, as expected."}
            return {"status": "fail", "why": f"The original {_outcome(before)}, but the proposed code {_outcome(after)}."}
    return {"status": "error", "why": "Unknown test type."}


def run_comparison(original_code: str, proposed_code: str, tests: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run the same tests on both versions in the sandbox and judge each one."""
    if not tests:
        return {"rows": [], "summary": {"pass": 0, "fail": 0, "observed": 0, "error": 0}, "errors": [], "disclaimer": DISCLAIMER, "ran": False}

    original_run = run_tests_isolated(original_code, tests)
    proposed_run = run_tests_isolated(proposed_code, tests)
    errors = [f"{label}: {run['error']}" for label, run in (("Original", original_run), ("Proposed", proposed_run)) if run["error"]]

    rows = []
    summary = {"pass": 0, "fail": 0, "observed": 0, "error": 0}
    for test in tests:
        before = original_run["results"].get(test["id"])
        after = proposed_run["results"].get(test["id"])
        verdict = _judge(test, before, after) if proposed_run["ok"] else {"status": "error", "why": proposed_run["error"] or "Not run."}
        summary[verdict["status"]] = summary.get(verdict["status"], 0) + 1
        rows.append(
            {
                "id": test["id"],
                "function": test["function"],
                "call": f"{test['function']}({', '.join(repr(a) for a in test['args'])})" + ("  x2" if test.get("repeat", 1) > 1 else ""),
                "category": test["category"],
                "kind": test["kind"],
                "source": test.get("source", "offline"),
                "explanation": test["explanation"],
                "original": _outcome(before),
                "proposed": _outcome(after),
                "status": verdict["status"],
                "why": verdict["why"],
                "reproduced_bug": test["kind"] == "issue" and before is not None and not before.get("ok") and before.get("exception") == test.get("target_exception"),
            }
        )
    return {"rows": rows, "summary": summary, "errors": errors, "disclaimer": DISCLAIMER, "ran": True}


def run_single(code: str, test: Dict[str, Any]) -> Dict[str, Any]:
    """Run one test on one version, used for Learning Mode predictions."""
    run = run_tests_isolated(code, [test])
    if not run["ok"]:
        return {"outcome": f"could not run: {run['error']}", "ok": False, "raised": None}
    result = run["results"].get(test["id"])
    return {"outcome": _outcome(result), "ok": bool(result and result.get("ok")), "raised": None if not result or result.get("ok") else result.get("exception")}
