"""
Offline bug detection using Python's built-in `ast` module (no AI, no network).

Each rule returns issues in BugHound's normal issue shape, plus a `rule_id`
that links the issue to its explanation and hints in rule_library.py.

These rules are deterministic: the same code always produces the same issues.
They are deliberately conservative. A rule only fires when the code shows
clear evidence of the pattern, which is why rule-based issues get a higher
starting confidence than AI-detected ones (see confidence.py).
"""

import ast
import builtins
from typing import Dict, List, Optional, Set

Issue = Dict[str, object]

MUTABLE_LITERALS = (ast.List, ast.Dict, ast.Set)
SHADOW_CANDIDATES = {
    "list", "dict", "str", "int", "float", "set", "tuple", "sum", "max", "min",
    "len", "id", "type", "input", "open", "filter", "map", "range", "sorted", "any", "all",
}


def _line_text(lines: List[str], lineno: Optional[int]) -> str:
    if lineno is None or lineno < 1 or lineno > len(lines):
        return ""
    return lines[lineno - 1].strip()


def _issue(rule_id: str, issue_type: str, severity: str, msg: str, lineno: int, lines: List[str]) -> Issue:
    return {
        "type": issue_type,
        "severity": severity,
        "msg": msg,
        "line": lineno,
        "evidence": _line_text(lines, lineno),
        "source": "rule",
        "rule_id": rule_id,
    }


def syntax_issue(code: str) -> Optional[Issue]:
    """Return a High severity issue if the code does not parse, else None."""
    try:
        ast.parse(code)
        return None
    except SyntaxError as e:
        lines = code.splitlines()
        lineno = e.lineno if e.lineno and 1 <= e.lineno <= max(len(lines), 1) else 1
        return _issue(
            "syntax_error",
            "Syntax",
            "High",
            f"The code does not run: {e.msg}.",
            lineno,
            lines,
        )


# ----------------------------
# Individual rules
# ----------------------------
def _subject_name(node: ast.AST) -> Optional[str]:
    """`y` -> "y"; `len(items)` -> "items". Anything else -> None."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len" and node.args:
        inner = node.args[0]
        if isinstance(inner, ast.Name):
            return inner.id
    return None


def _guards_in_test(test: ast.AST, guarded: Set[str]) -> None:
    """Collect names that a condition checks against zero or emptiness."""
    if isinstance(test, ast.BoolOp):
        for value in test.values:
            _guards_in_test(value, guarded)
        return
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        _guards_in_test(test.operand, guarded)
        return
    name = _subject_name(test)
    if name:  # `if y:` / `if len(items):` checks truthiness, which covers zero and empty
        guarded.add(name)
        return
    if isinstance(test, ast.Compare):
        parts = [test.left] + list(test.comparators)
        has_zero = any(isinstance(p, ast.Constant) and p.value == 0 and not isinstance(p.value, bool) for p in parts)
        ordering = any(isinstance(op, (ast.Gt, ast.GtE, ast.Lt, ast.LtE)) for op in test.ops)
        if has_zero or ordering:
            for p in parts:
                n = _subject_name(p)
                if n:
                    guarded.add(n)


def _guarded_names(func: ast.AST) -> Set[str]:
    """
    Names that the function visibly checks against zero or emptiness before
    dividing, e.g. `if y == 0`, `if not items`, `if len(items) > 0`.
    A mention like `if items == None` does NOT count, because it does not rule out zero.
    """
    guarded: Set[str] = set()
    for node in ast.walk(func):
        if isinstance(node, (ast.If, ast.While, ast.Assert, ast.IfExp)):
            _guards_in_test(node.test, guarded)
    return guarded


def _catches_zero_division(func: ast.AST) -> bool:
    for node in ast.walk(func):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                return True
            names = [n.id for n in ast.walk(node.type) if isinstance(n, ast.Name)]
            if any(n in ("ZeroDivisionError", "ArithmeticError", "Exception", "BaseException") for n in names):
                return True
    return False


def _denominator_name(node: ast.AST) -> Optional[str]:
    """Return a readable name for a denominator that could be zero, or None if it is a safe constant."""
    if isinstance(node, ast.Constant):
        return None  # a literal like 2 or 0.5 (a literal 0 is caught by Python itself)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len":
        return "len(...)"
    if isinstance(node, ast.Attribute):
        return ast.unparse(node) if hasattr(ast, "unparse") else node.attr
    return None


def rule_possible_zero_division(tree: ast.AST, lines: List[str]) -> List[Issue]:
    issues: List[Issue] = []
    seen_lines: Set[int] = set()
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if _catches_zero_division(func):
            continue
        guarded = _guarded_names(func)
        for node in ast.walk(func):
            if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                name = _denominator_name(node.right)
                if name is None:
                    continue
                if _subject_name(node.right) in guarded:
                    continue
                if node.lineno in seen_lines:
                    continue
                seen_lines.add(node.lineno)
                issues.append(
                    _issue(
                        "possible_zero_division",
                        "Correctness",
                        "Medium",
                        f"Dividing by `{name}` without checking whether it can be zero.",
                        node.lineno,
                        lines,
                    )
                )
    return issues


def rule_mutable_default(tree: ast.AST, lines: List[str]) -> List[Issue]:
    issues: List[Issue] = []
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        defaults = list(func.args.defaults) + [d for d in func.args.kw_defaults if d is not None]
        for default in defaults:
            if isinstance(default, MUTABLE_LITERALS):
                issues.append(
                    _issue(
                        "mutable_default",
                        "Correctness",
                        "Medium",
                        f"Function `{func.name}` uses a mutable default argument, which is shared between calls.",
                        default.lineno,
                        lines,
                    )
                )
    return issues


def rule_none_comparison(tree: ast.AST, lines: List[str]) -> List[Issue]:
    issues: List[Issue] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op, comparator in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comparator, ast.Constant) and comparator.value is None:
                    issues.append(
                        _issue(
                            "none_comparison",
                            "Code Quality",
                            "Low",
                            "Comparing to None with `==` or `!=`. Use `is None` or `is not None`.",
                            node.lineno,
                            lines,
                        )
                    )
                    break
    return issues


def _unreachable_in_body(body: List[ast.stmt], lines: List[str], issues: List[Issue]) -> None:
    for index, stmt in enumerate(body):
        if isinstance(stmt, (ast.Return, ast.Raise, ast.Continue, ast.Break)) and index < len(body) - 1:
            nxt = body[index + 1]
            issues.append(
                _issue(
                    "unreachable_code",
                    "Correctness",
                    "Medium",
                    "This code can never run because it comes after a return, raise, break or continue.",
                    nxt.lineno,
                    lines,
                )
            )
            break


def rule_unreachable_code(tree: ast.AST, lines: List[str]) -> List[Issue]:
    issues: List[Issue] = []
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            body = getattr(node, field, None)
            if isinstance(body, list) and body and isinstance(body[0], ast.stmt):
                _unreachable_in_body(body, lines, issues)
        if isinstance(node, ast.Try):
            for handler in node.handlers:
                _unreachable_in_body(handler.body, lines, issues)
    return issues


def rule_swallowed_exception(tree: ast.AST, lines: List[str]) -> List[Issue]:
    """`except SomeError: pass` silently hides the error. (Bare `except:` is handled by the original rule.)"""
    issues: List[Issue] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is not None:
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                issues.append(
                    _issue(
                        "swallowed_exception",
                        "Reliability",
                        "Medium",
                        "This except block only says `pass`, so the error disappears without a trace.",
                        node.lineno,
                        lines,
                    )
                )
    return issues


def rule_shadowed_builtin(tree: ast.AST, lines: List[str]) -> List[Issue]:
    issues: List[Issue] = []
    reported: Set[str] = set()
    builtin_names = set(dir(builtins)) & SHADOW_CANDIDATES
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Assign):
            names = [(t.id, t.lineno) for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = [(a.arg, a.lineno) for a in node.args.args]
        for name, lineno in names:
            if name in builtin_names and name not in reported:
                reported.add(name)
                issues.append(
                    _issue(
                        "shadowed_builtin",
                        "Maintainability",
                        "Low",
                        f"The name `{name}` hides Python's built-in `{name}()` in this scope.",
                        lineno,
                        lines,
                    )
                )
    return issues


def rule_open_without_with(tree: ast.AST, lines: List[str]) -> List[Issue]:
    """`f = open(...)` outside a `with` block can leave the file open if an error happens."""
    issues: List[Issue] = []
    with_calls: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                for sub in ast.walk(item.context_expr):
                    with_calls.add(id(sub))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "open"
            and id(node) not in with_calls
        ):
            issues.append(
                _issue(
                    "open_without_with",
                    "Reliability",
                    "Low",
                    "A file is opened without `with`, so it may not be closed if an error happens.",
                    node.lineno,
                    lines,
                )
            )
    return issues


AST_RULES = [
    rule_possible_zero_division,
    rule_mutable_default,
    rule_none_comparison,
    rule_unreachable_code,
    rule_swallowed_exception,
    rule_shadowed_builtin,
    rule_open_without_with,
]


def detect(code: str) -> List[Issue]:
    """
    Run all AST rules. If the code does not parse, return only the syntax issue,
    since the other rules cannot run on broken code.
    """
    broken = syntax_issue(code)
    if broken is not None:
        return [broken]
    tree = ast.parse(code)
    lines = code.splitlines()
    issues: List[Issue] = []
    for rule in AST_RULES:
        issues.extend(rule(tree, lines))
    issues.sort(key=lambda i: (i["line"] or 0))
    return issues


def parses(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False
