"""
PROPOSE stage: targeted patches instead of full rewrites.

A patch is a list of edits. Each edit replaces an exact range of lines:
    {"start": 5, "end": 5, "replacement": ["    except ZeroDivisionError:"],
     "reason": "...", "issue_index": 0}
To insert lines without removing any, use end = start - 1 (insert before `start`).

Edits are validated (in range, no overlaps) and applied by this module, so
lines outside the edits can never change. Patches that touch much more than the
diagnosed lines are flagged for human review.

Sources:
- offline: small, rule-specific edit generators (only where the right fix is
  unambiguous; other rules explain why they need a human decision)
- AI: the model returns edits as JSON; if that fails, a full AI rewrite is
  converted into edits with difflib and flagged as such
"""

import ast
import difflib
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from ai_utils import ask_json, number_lines
from explainer import rule_id_for

NO_AUTO_FIX_REASON = {
    "todo_comment": "Only a person knows what the unfinished work should be.",
    "unreachable_code": "The right change depends on intent: move the line, fix its indentation, or delete it.",
    "swallowed_exception": "Whether to log, return a fallback, or re-raise depends on how the caller should react.",
    "shadowed_builtin": "Renaming a variable safely means choosing a new name and updating every use.",
    "open_without_with": "Moving file handling into a `with` block can change the structure of the surrounding code.",
    "syntax_error": "There are many possible intended meanings; a person must fix the exact character.",
}


# ----------------------------
# Validation and application
# ----------------------------
def validate_edits(edits: List[Dict[str, Any]], n_lines: int) -> Tuple[List[Dict[str, Any]], List[str]]:
    clean, errors = [], []
    for raw in edits:
        try:
            start, end = int(raw["start"]), int(raw["end"])
        except (KeyError, TypeError, ValueError):
            errors.append("An edit is missing valid line numbers.")
            continue
        replacement = raw.get("replacement", [])
        if isinstance(replacement, str):
            replacement = replacement.split("\n") if replacement != "" else []
        if not isinstance(replacement, list) or not all(isinstance(r, str) for r in replacement):
            errors.append(f"Edit at line {start} has an invalid replacement.")
            continue
        is_insert = end == start - 1
        if start < 1 or start > n_lines + 1 or (not is_insert and (end < start or end > n_lines)):
            errors.append(f"Edit {start}-{end} is outside the code (1-{n_lines}).")
            continue
        clean.append(
            {
                "start": start,
                "end": end,
                "replacement": replacement,
                "reason": str(raw.get("reason", "")).strip() or "No reason given.",
                "issue_index": raw.get("issue_index"),
            }
        )
    # Reject overlapping edits (inserts at the same point are allowed to stack only if they are the same edit).
    ordered = sorted(clean, key=lambda e: (e["start"], e["end"]))
    for a, b in zip(ordered, ordered[1:]):
        a_last = max(a["end"], a["start"] - 1)
        if b["start"] <= a_last:
            errors.append(f"Edits at lines {a['start']} and {b['start']} overlap.")
    if any("overlap" in e for e in errors):
        return [], errors
    return ordered, errors


def apply_edits(code: str, edits: List[Dict[str, Any]]) -> str:
    lines = code.splitlines()
    trailing_newline = code.endswith("\n")
    # Apply from the bottom up. At the same start line, a replacement (end >= start)
    # goes before an insert (end = start - 1), so the insert lands above the replaced line.
    for edit in sorted(edits, key=lambda e: (e["start"], e["end"]), reverse=True):
        start_index = edit["start"] - 1
        end_index = edit["end"]  # slice end (exclusive) for replacement; equals start_index for inserts
        lines[start_index:end_index] = edit["replacement"]
    result = "\n".join(lines)
    return result + "\n" if trailing_newline or not code else result


def unified_diff(original: str, revised: str, a: str = "original", b: str = "proposed") -> str:
    return "\n".join(
        difflib.unified_diff(original.splitlines(), revised.splitlines(), fromfile=a, tofile=b, lineterm="")
    )


def describe_edits(code: str, edits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    lines = code.splitlines()
    described = []
    for e in edits:
        removed = lines[e["start"] - 1 : e["end"]] if e["end"] >= e["start"] else []
        described.append({**e, "removed": removed, "added": e["replacement"]})
    return described


def size_flags(code: str, edits: List[Dict[str, Any]], issues: List[Dict[str, Any]]) -> List[str]:
    """Flag patches that go well beyond the diagnosed problem."""
    n_lines = max(len(code.splitlines()), 1)
    changed = sum(max(max(0, e["end"] - e["start"] + 1), len(e["replacement"])) for e in edits)
    addressed = len({e.get("issue_index") for e in edits}) or 1
    flags = []
    if changed > max(6, 3 * addressed, int(0.5 * n_lines)):
        flags.append(f"Large patch: {changed} lines changed out of {n_lines}. Review carefully.")
    issue_lines = [i["line"] for i in issues if i.get("line")]
    if issue_lines:
        far = [e for e in edits if min(abs(e["start"] - l) for l in issue_lines) > 4 and e["start"] != 1]
        if far:
            flags.append("Some edits are far from any diagnosed line, which may be unrelated refactoring.")
    return flags


# ----------------------------
# Offline edit generators
# ----------------------------
def _indent(text: str) -> str:
    return text[: len(text) - len(text.lstrip())]


def _gen_print(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    lines = code.splitlines()
    edits = []
    for number, text in enumerate(lines, start=1):
        stripped = text.lstrip()
        if "print(" in text and not stripped.startswith("#"):
            edits.append({"start": number, "end": number, "replacement": [text.replace("print(", "logging.info(")],
                          "reason": "Report the status message through logging instead of print().", "issue_index": index})
    if not edits:
        return None
    if not re.search(r"^\s*import logging\b", code, flags=re.MULTILINE):
        edits.append({"start": 1, "end": 0, "replacement": ["import logging", ""],
                      "reason": "logging must be imported before it is used.", "issue_index": index})
    return edits


def _gen_bare_except(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    line = issue.get("line")
    lines = code.splitlines()
    if not line or not re.search(r"\bexcept\s*:", lines[line - 1]):
        return None
    text = lines[line - 1]
    new = re.sub(r"\bexcept\s*:", "except Exception as e:", text, count=1)
    return [{"start": line, "end": line, "replacement": [new],
             "reason": "Catch Exception instead of everything, so Ctrl+C and system exits are not swallowed and the error has a name. Narrow it further to the exact exception if you know it.",
             "issue_index": index}]


def _gen_none_comparison(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    line = issue.get("line")
    if not line:
        return None
    text = code.splitlines()[line - 1]
    new = re.sub(r"!=\s*None\b", "is not None", text)
    new = re.sub(r"==\s*None\b", "is None", new)
    if new == text:
        return None
    return [{"start": line, "end": line, "replacement": [new],
             "reason": "Check identity with `is` / `is not` for None.", "issue_index": index}]


def _gen_mutable_default(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    line = issue.get("line")
    lines = code.splitlines()
    if not line:
        return None
    text = lines[line - 1]
    match = re.search(r"\b(\w+)\s*=\s*(\[\s*\]|\{\s*\}|set\(\s*\))", text)
    if not match or not text.lstrip().startswith(("def ", "async def ")) or not text.rstrip().endswith(":"):
        return None  # only handle single-line definitions with an empty literal default
    name, literal = match.group(1), match.group(2).replace(" ", "")
    fresh = {"[]": "[]", "{}": "{}", "set()": "set()"}[literal]
    new_def = text[: match.start()] + f"{name}=None" + text[match.end():]
    body_indent = _indent(lines[line]) if line < len(lines) and lines[line].strip() else _indent(text) + "    "
    return [
        {"start": line, "end": line, "replacement": [new_def],
         "reason": "Default to None so a new object is created on every call.", "issue_index": index},
        {"start": line + 1, "end": line, "replacement": [f"{body_indent}if {name} is None:", f"{body_indent}    {name} = {fresh}"],
         "reason": f"Create a fresh {fresh} each time the caller does not pass `{name}`.", "issue_index": index},
    ]


def _gen_zero_division(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    line = issue.get("line")
    if not line:
        return None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    target = None
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and node.lineno == line:
            target = node
            break
    if target is None:
        return None
    right = target.right
    if isinstance(right, ast.Name):
        condition, label = f"{right.id} == 0", right.id
    elif isinstance(right, ast.Call) and isinstance(right.func, ast.Name) and right.func.id == "len" and right.args and isinstance(right.args[0], ast.Name):
        name = right.args[0].id
        condition, label = f"not {name}", name
    else:
        return None
    # Insert the guard before the statement that contains the division.
    statement = None
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and node.lineno <= line <= getattr(node, "end_lineno", node.lineno):
            if statement is None or node.lineno >= statement.lineno:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If, ast.For, ast.While, ast.With, ast.Try)):
                    statement = node
    if statement is None:
        return None
    lines = code.splitlines()
    indent = _indent(lines[statement.lineno - 1])
    message = f"{label} must not be empty" if condition.startswith("not ") else f"{label} must not be zero"
    return [{"start": statement.lineno, "end": statement.lineno - 1,
             "replacement": [f"{indent}if {condition}:", f'{indent}    raise ValueError("{message}")'],
             "reason": "Handle the zero case on purpose before dividing. Raising a clear ValueError is one choice; returning a default may suit your program better.",
             "issue_index": index}]


RENAME_SUGGESTIONS = {
    "list": "items", "dict": "mapping", "str": "text", "int": "number", "float": "value",
    "set": "unique_items", "tuple": "pair", "sum": "total", "max": "largest", "min": "smallest",
    "len": "length", "id": "item_id", "type": "kind", "input": "user_input", "open": "is_open",
    "filter": "criteria", "map": "lookup", "range": "span", "sorted": "ordered", "any": "has_any", "all": "every",
}


def suggest_name(name: str, code: str) -> str:
    """A descriptive replacement that is not already used anywhere in the code."""
    candidate = RENAME_SUGGESTIONS.get(name, f"{name}_value")
    taken = set(re.findall(r"\b\w+\b", code))
    base, n = candidate, 2
    while candidate in taken:
        candidate = f"{base}{n}"
        n += 1
    return candidate


def _gen_shadowed(code: str, issue: Dict[str, Any], index: int) -> Optional[List[Dict[str, Any]]]:
    """
    Rename a variable that hides a built-in, everywhere it is used in its scope.
    Uses exact column positions from the parser, so strings, comments and
    attributes like `obj.list` are never touched.
    """
    match = re.search(r"`(\w+)`", str(issue.get("msg", "")))
    line = issue.get("line")
    if not match or not line:
        return None
    name = match.group(1)
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    scope: ast.AST = tree
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno <= line <= getattr(node, "end_lineno", node.lineno):
            if scope is tree or node.lineno >= scope.lineno:
                scope = node
    new_name = suggest_name(name, code)
    lines = code.splitlines()
    spots: Dict[int, List[Tuple[int, int]]] = {}
    for node in ast.walk(scope):
        if isinstance(node, ast.Name) and node.id == name:
            spots.setdefault(node.lineno, []).append((node.col_offset, node.end_col_offset))
        elif isinstance(node, ast.arg) and node.arg == name:
            spots.setdefault(node.lineno, []).append((node.col_offset, node.col_offset + len(name)))
    if not spots:
        return None
    used_on = ", ".join(str(n) for n in sorted(spots))
    edits = []
    for lineno, ranges in sorted(spots.items()):
        raw = lines[lineno - 1].encode("utf-8")  # parser columns count bytes
        for start, end in sorted(ranges, reverse=True):
            raw = raw[:start] + new_name.encode("utf-8") + raw[end:]
        edits.append({"start": lineno, "end": lineno, "replacement": [raw.decode("utf-8")],
                      "reason": f"Rename `{name}` to `{new_name}` so the built-in `{name}()` works again (used on lines {used_on}). Pick a different name if `{new_name}` doesn't fit.",
                      "issue_index": index})
    return edits


GENERATORS: Dict[str, Callable[[str, Dict[str, Any], int], Optional[List[Dict[str, Any]]]]] = {
    "print_statement": _gen_print,
    "bare_except": _gen_bare_except,
    "none_comparison": _gen_none_comparison,
    "mutable_default": _gen_mutable_default,
    "possible_zero_division": _gen_zero_division,
    "shadowed_builtin": _gen_shadowed,
}


def offline_patch(code: str, issues: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Return (edits, unpatched) where unpatched lists issues with the reason they need a person."""
    edits: List[Dict[str, Any]] = []
    unpatched: List[Dict[str, Any]] = []
    used_print = False
    for index, issue in enumerate(issues):
        rid = rule_id_for(issue)
        generator = GENERATORS.get(rid or "")
        if rid == "print_statement" and used_print:
            continue
        produced = generator(code, issue, index) if generator else None
        if produced and rid == "shadowed_builtin" and any(e["start"] == p["start"] and e["end"] >= e["start"] for e in edits for p in produced):
            # Two renames on the same line would overlap; apply this one after the first is reviewed.
            unpatched.append({"issue_index": index, "issue": issue, "reason": "Rename this after applying the first rename, since both touch the same line."})
            continue
        if produced:
            edits.extend(produced)
            used_print = used_print or rid == "print_statement"
        else:
            reason = NO_AUTO_FIX_REASON.get(rid or "", "No safe automatic fix exists offline for this issue.")
            unpatched.append({"issue_index": index, "issue": issue, "reason": reason})
    return edits, unpatched


# ----------------------------
# AI patches
# ----------------------------
def _validate_ai_edits(data: Any) -> Optional[List[Dict[str, Any]]]:
    if isinstance(data, dict):
        data = data.get("edits")
    if not isinstance(data, list) or not data:
        return None
    edits = []
    for item in data[:20]:
        if not isinstance(item, dict):
            return None
        edits.append(
            {
                "start": item.get("start_line"),
                "end": item.get("end_line"),
                "replacement": item.get("replacement", ""),
                "reason": item.get("reason", ""),
                "issue_index": item.get("issue_index"),
            }
        )
    return edits


def edits_from_rewrite(original: str, rewritten: str, reason: str) -> List[Dict[str, Any]]:
    """Turn a full rewrite into line edits, so it can still be shown and reviewed as a patch."""
    a, b = original.splitlines(), rewritten.splitlines()
    edits = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        start = i1 + 1
        end = i2 if i2 > i1 else i1  # pure insert -> end = start - 1
        edits.append({"start": start, "end": end, "replacement": b[j1:j2], "reason": reason, "issue_index": None})
    return edits


def propose_patch(code: str, issues: List[Dict[str, Any]], client: Any = None, rewrite_fn: Optional[Callable[[str, List[Dict[str, Any]]], str]] = None) -> Dict[str, Any]:
    """
    Build a targeted patch. Returns:
      edits, described, patched_code, diff, flags, source, unpatched, notes
    """
    n_lines = len(code.splitlines())
    notes: List[str] = []
    source = "offline"
    unpatched: List[Dict[str, Any]] = []
    raw_edits: List[Dict[str, Any]] = []

    if client is not None and issues:
        ai_edits, note = ask_json(
            client,
            "patch_system.txt",
            "patch_user.txt",
            {"ISSUES": json.dumps(issues), "CODE": number_lines(code)},
            _validate_ai_edits,
        )
        if ai_edits is not None:
            checked, errors = validate_edits(ai_edits, n_lines)
            if checked and not errors:
                raw_edits, source = checked, "ai"
            else:
                notes.append("The AI patch was rejected: " + "; ".join(errors or ["no usable edits"]))
        else:
            notes.append(f"AI patch unavailable: {note}")

        if not raw_edits and rewrite_fn is not None:
            rewritten = rewrite_fn(code, issues)
            if rewritten.strip() and rewritten.strip() != code.strip():
                raw_edits = edits_from_rewrite(code, rewritten, "Converted from a full AI rewrite; review each change.")
                source = "ai_rewrite"
                notes.append("This patch was converted from a full AI rewrite, so it may change more than needed.")

    if not raw_edits:
        raw_edits, unpatched = offline_patch(code, issues)
        source = "offline"

    edits, errors = validate_edits(raw_edits, n_lines)
    notes.extend(errors)
    patched = apply_edits(code, edits) if edits else code
    flags = size_flags(code, edits, issues) if edits else []
    if source == "ai_rewrite":
        flags.append("Converted from a full rewrite.")
    return {
        "edits": edits,
        "described": describe_edits(code, edits),
        "patched_code": patched,
        "diff": unified_diff(code, patched),
        "flags": flags,
        "source": source,
        "unpatched": unpatched,
        "notes": notes,
    }
