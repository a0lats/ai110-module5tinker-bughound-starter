"""
Teaching content for every offline rule.

For each rule_id this library holds the explanation fields, the four guided
hints (levels 1 to 4), the level 5 solution explanation, and practice
questions. Questions carry a small rubric of concepts so offline mode can give
basic feedback on a learner's answer without an AI model.

Text may include {line} and {evidence} placeholders, filled from the issue.
"""

from typing import Dict, List, Optional

RULES: Dict[str, Dict[str, object]] = {
    "print_statement": {
        "title": "Print statement used for output",
        "what": "The code uses print() to report what it is doing.",
        "why": "print() writes straight to the console. It has no levels (info, warning, error), cannot be turned off, and is easy to forget in finished code.",
        "consequences": "In a real application, prints clutter output, can leak information, and cannot be filtered or saved the way log messages can.",
        "concepts": ["logging", "separating debug output from program behavior"],
        "direction": "Think about a tool that lets you report messages at different importance levels and switch them on or off.",
        "more": "Python's logging module sends messages through handlers, so the same message can go to the console, a file or a monitoring system. Libraries in particular should never print, because the program using them cannot silence it.",
        "hints": [
            "Python has a built-in module for reporting what a program is doing, with levels like INFO and ERROR.",
            "Look at line {line}: `{evidence}`. Is this message part of the program's real output, or is it a status update?",
            "Status messages like this belong in a logger, which can be configured or silenced, instead of print().",
            "Import the logging module at the top of the file and replace the print call with a logging call at a suitable level, such as logging.info.",
        ],
        "solution_explanation": "The fix imports logging and replaces print(...) with logging.info(...). The message is now a log record with a level, so it can be shown, hidden or saved without changing the code. The original worked, but mixed status messages into normal output.",
        "questions": [
            {"q": "Why might print() be a problem in a larger application?", "concepts": [["control", "turn off", "silence", "disable", "configure"], ["level", "severity", "info", "debug", "error"], ["file", "save", "record", "monitor"]]},
            {"q": "What would you use instead of print() for status messages?", "concepts": [["logging", "logger", "log"]]},
        ],
    },
    "bare_except": {
        "title": "Bare except catches every error",
        "what": "An `except:` with no exception type catches every possible error.",
        "why": "A bare except also catches errors you never expected, such as typos (NameError), KeyboardInterrupt, and real bugs, then handles them all the same way.",
        "consequences": "Real problems get hidden. The program keeps running with a wrong result, and debugging becomes much harder because the original error disappears.",
        "concepts": ["exception handling", "specific exception types", "failing loudly"],
        "direction": "Ask yourself which specific error this try block is actually expecting.",
        "more": "Good exception handling catches only the errors you can do something about. Everything else should be allowed to surface so it can be fixed. At minimum, catching `Exception` instead of a bare except lets Ctrl+C and system exits through, and naming the error (`as e`) lets you log it.",
        "hints": [
            "Not all errors are the same. Python lets you choose which kinds of errors a try block handles.",
            "Look at line {line}: `{evidence}`. Which errors could actually happen in the try block above it?",
            "This handler catches everything, including bugs and Ctrl+C. You probably only want to catch the specific error you expect.",
            "Replace the bare except with the specific exception the code can raise (for example ZeroDivisionError or FileNotFoundError), and consider logging the error instead of silently returning.",
        ],
        "solution_explanation": "The fix replaces `except:` with a specific exception type, or at least `except Exception as e:`, and gives the handler a name so the error can be logged. Now unexpected errors are no longer silently swallowed, which keeps real bugs visible.",
        "questions": [
            {"q": "What kinds of errors does a bare `except:` catch?", "concepts": [["all", "every", "any", "everything"], ["keyboardinterrupt", "ctrl", "unexpected", "bug", "typo", "nameerror"]]},
            {"q": "Which specific exception would you catch here instead?", "concepts": [["zerodivisionerror", "filenotfounderror", "valueerror", "typeerror", "keyerror", "oserror", "ioerror", "exception"]]},
        ],
    },
    "todo_comment": {
        "title": "Unfinished TODO left in code",
        "what": "A TODO comment marks logic that was never finished.",
        "why": "TODOs are reminders, but they often survive into finished code, along with whatever shortcut they were standing in for.",
        "consequences": "Missing validation or unfinished cases can cause bugs that nobody notices because the code still runs.",
        "concepts": ["technical debt", "input validation", "tracking work"],
        "direction": "Read the TODO and decide whether the missing work matters for this code to behave correctly.",
        "more": "Teams usually track TODOs as tickets so they are not forgotten. Before shipping, either finish the work, or replace the comment with a clear note explaining the limitation.",
        "hints": [
            "Comments that say TODO describe work someone planned to do later.",
            "Look at line {line}: `{evidence}`. What part of the code is this comment talking about?",
            "Decide whether the code is safe without the missing piece. If not, that missing piece is a real bug waiting to happen.",
            "Either implement what the TODO describes (for example, real input validation), or track it outside the code and replace the comment with a clear explanation of the current limitation.",
        ],
        "solution_explanation": "There is no automatic fix for a TODO, because only a person knows what the missing work should be. The resolution is to implement the described logic, or to track it and document the limitation clearly.",
        "questions": [
            {"q": "Why can a TODO comment be risky in finished code?", "concepts": [["unfinished", "missing", "incomplete", "never done", "forgot"], ["bug", "error", "wrong", "validation", "edge"]]},
        ],
    },
    "possible_zero_division": {
        "title": "Possible division by zero",
        "what": "The code divides by a value that could be zero, and nothing checks for that first.",
        "why": "Dividing by zero is undefined, so Python raises ZeroDivisionError. Values like counts, lengths and user inputs are often zero in real use, for example an empty list.",
        "consequences": "The program crashes on an input that is easy to hit, or, if the error is caught too broadly, quietly returns a misleading result.",
        "concepts": ["edge cases", "input validation", "guard clauses", "ZeroDivisionError"],
        "direction": "Think about the smallest or emptiest input this function could receive.",
        "more": "A guard clause checks for the problem case at the top of a function and handles it explicitly, for example by returning a default, raising a clear ValueError, or skipping the calculation. Which choice is right depends on what the caller expects, which is why BugHound does not pick one automatically.",
        "hints": [
            "Think about what happens when a value is zero, or when a list contains zero elements.",
            "Look at the division on line {line}: `{evidence}`. What happens if the value you divide by is 0?",
            "You may need to check whether the denominator is zero before dividing.",
            "Add a guard before the division that handles the zero case explicitly. Decide what the function should do then: return a default value, return None, or raise a clear ValueError.",
        ],
        "solution_explanation": "The fix adds a check before the division, so the zero case is handled on purpose instead of crashing. Which value to return in that case is a design decision, so the suggested fix raises a clear ValueError that explains the problem. The original failed because it assumed the denominator could never be zero.",
        "questions": [
            {"q": "What happens if this function is called with a denominator of 0, or an empty list?", "concepts": [["zerodivisionerror", "crash", "error", "exception", "fail"]]},
            {"q": "What condition could prevent this problem?", "concepts": [["== 0", "!= 0", "is zero", "not zero", "if not", "check", "guard", "empty", "len"]]},
        ],
    },
    "mutable_default": {
        "title": "Mutable default argument",
        "what": "A function uses a list, dict or set as a default argument value.",
        "why": "Default values are created once, when the function is defined, not each time it is called. Every call that uses the default shares the same object.",
        "consequences": "Data from one call leaks into the next. For example, items appended in one call show up in later calls, which causes confusing bugs.",
        "concepts": ["default arguments", "mutable vs immutable objects", "None as a sentinel"],
        "direction": "Think about when Python creates the default value: once, or every time the function runs?",
        "more": "The common pattern is to default to None and create a fresh object inside the function: `def f(items=None): if items is None: items = []`. Immutable defaults like numbers, strings and tuples are safe because they cannot be changed in place.",
        "hints": [
            "Some Python objects can be changed in place (lists, dicts, sets) and some cannot (numbers, strings, tuples).",
            "Look at line {line}: `{evidence}`. When is that default value created?",
            "The default object is created once and shared by every call, so changes from one call stay for the next.",
            "Use None as the default, then create a new empty list or dict inside the function when the argument is None.",
        ],
        "solution_explanation": "The fix changes the default to None and creates a new object inside the function when no value is given. Each call now gets its own fresh list or dict, so calls no longer affect each other.",
        "questions": [
            {"q": "When does Python create a default argument's value?", "concepts": [["once", "definition", "defined", "def", "shared"]]},
            {"q": "What safer default could you use instead?", "concepts": [["none"]]},
        ],
    },
    "none_comparison": {
        "title": "Comparing to None with ==",
        "what": "The code checks for None using == or != instead of `is` or `is not`.",
        "why": "None is a single special object. `==` can be overridden by a class to mean something else, while `is` checks that it really is the None object.",
        "consequences": "Usually it works, but it can give wrong answers with some objects (for example NumPy arrays or custom classes), and it is not the standard Python style.",
        "concepts": ["identity vs equality", "the None singleton", "PEP 8 style"],
        "direction": "Python has two kinds of comparison: same value, and same object. Which one fits None?",
        "more": "`is` compares identity (same object in memory). `==` compares equality, which each class can define for itself. Since there is only one None, identity is both faster and more reliable.",
        "hints": [
            "Python can compare whether two things are equal, or whether they are the exact same object.",
            "Look at line {line}: `{evidence}`. Which comparison operator is being used with None?",
            "For None, Python style is to check identity, not equality.",
            "Replace `== None` with `is None`, and `!= None` with `is not None`.",
        ],
        "solution_explanation": "The fix replaces `== None` with `is None` (and `!= None` with `is not None`). This checks for the one real None object, which cannot be fooled by a class that redefines equality.",
        "questions": [
            {"q": "What is the difference between `==` and `is`?", "concepts": [["equal", "value", "equality"], ["same object", "identity", "memory", "same thing"]]},
        ],
    },
    "unreachable_code": {
        "title": "Unreachable code",
        "what": "Some code comes after a return, raise, break or continue, so it can never run.",
        "why": "Those statements end the current block immediately. Anything after them in the same block is skipped every time.",
        "consequences": "Logic the author expected to run silently never does. It often signals a misplaced return or an indentation mistake.",
        "concepts": ["control flow", "return statements", "indentation"],
        "direction": "Trace the function line by line and notice where it stops.",
        "more": "Unreachable code is usually a symptom, not the problem itself. Ask what the author meant: should the line run before the return, or belong to a different block? Deleting it is only right if it truly is leftover code.",
        "hints": [
            "Some statements end a function or loop immediately when they run.",
            "Look at line {line}: `{evidence}`. What runs just before this line?",
            "This line comes after a statement that always leaves the block, so it never runs.",
            "Decide what was intended: move this line above the return or raise, fix the indentation so it belongs to another block, or remove it if it is leftover code.",
        ],
        "solution_explanation": "There is no single automatic fix, because the right change depends on intent. Either move the line before the statement that exits, fix its indentation, or delete it if it is leftover. The original bug is that the code assumes this line runs when it never does.",
        "questions": [
            {"q": "Why will this line never run?", "concepts": [["return", "raise", "break", "continue"], ["before", "after", "exits", "ends", "stops", "leaves"]]},
        ],
    },
    "swallowed_exception": {
        "title": "Exception silently swallowed",
        "what": "An except block catches an error and does nothing with it (`pass`).",
        "why": "The error is caught and thrown away, so nobody finds out it happened.",
        "consequences": "Failures go unnoticed, and the program continues in a broken state that shows up later as a confusing bug somewhere else.",
        "concepts": ["exception handling", "logging errors", "failing loudly"],
        "direction": "Think about who should find out when this error happens.",
        "more": "If an error truly can be ignored, leave a comment explaining why. Otherwise log it, return a clear value, or let it propagate so the caller can decide.",
        "hints": [
            "Catching an error is only useful if something happens afterwards.",
            "Look at line {line}: `{evidence}`. What happens to the error after it is caught?",
            "The handler only contains `pass`, so the error is hidden completely.",
            "Log the error, return a clear fallback value, or re-raise it. If ignoring it is truly intended, add a comment explaining why.",
        ],
        "solution_explanation": "The fix replaces `pass` with handling that makes the error visible, such as logging it. The original hid every failure in that block, which makes bugs very hard to trace.",
        "questions": [
            {"q": "What is the risk of an except block that only says pass?", "concepts": [["hidden", "hide", "silent", "nobody knows", "ignored", "unnoticed", "disappear"]]},
        ],
    },
    "shadowed_builtin": {
        "title": "Built-in name hidden",
        "what": "A variable or parameter reuses the name of one of Python's built-in functions.",
        "why": "Inside that scope, the name now refers to your variable, so the built-in function is no longer reachable by that name.",
        "consequences": "Later code that tries to call the built-in (for example list() or sum()) fails with a confusing error such as 'list object is not callable'.",
        "concepts": ["scope", "naming", "built-in functions"],
        "direction": "Check whether this name is already used by Python for something else.",
        "more": "Descriptive names avoid this naturally: items instead of list, total instead of sum. Linters flag shadowed built-ins because the resulting errors are hard to understand.",
        "hints": [
            "Python has built-in functions that are always available, like list(), sum() and max().",
            "Look at line {line}: `{evidence}`. Is this name also the name of a built-in function?",
            "Using this name hides the built-in for the rest of this scope.",
            "Rename the variable to something descriptive that is not a built-in, and update every place it is used.",
        ],
        "solution_explanation": "The fix renames the variable to a descriptive name that does not clash with a built-in, and updates every use. The built-in function becomes available again in that scope.",
        "questions": [
            {"q": "What could go wrong after you name a variable `list`?", "concepts": [["not callable", "can't call", "cannot use", "hides", "built-in", "builtin", "overwrite", "shadow"]]},
        ],
    },
    "open_without_with": {
        "title": "File opened without with",
        "what": "A file is opened with open() outside a `with` block.",
        "why": "Without `with`, the file is only closed if close() is reached. If an error happens first, the file stays open.",
        "consequences": "Open files can leak, writes may not be saved, and on some systems other programs cannot use the file.",
        "concepts": ["context managers", "resource cleanup", "the with statement"],
        "direction": "Think about what happens to the open file if an error occurs before close() runs.",
        "more": "A context manager (`with open(path) as f:`) guarantees the file is closed when the block ends, even if an error happens inside it. The same pattern is used for locks, network connections and database sessions.",
        "hints": [
            "Files are a resource that should always be closed after use, even when something goes wrong.",
            "Look at line {line}: `{evidence}`. What closes this file if an error happens on the next line?",
            "Python has a statement that closes the file automatically when a block finishes, even after an error.",
            "Open the file with `with open(...) as f:` and move the code that reads or writes it inside that block.",
        ],
        "solution_explanation": "The fix opens the file in a `with` block, which closes it automatically when the block ends, even if an error occurs. The original could leave the file open whenever an error happened before close().",
        "questions": [
            {"q": "What does `with open(...)` guarantee?", "concepts": [["close", "closed", "cleanup", "released"]]},
        ],
    },
    "syntax_error": {
        "title": "Syntax error",
        "what": "Python cannot parse this code, so none of it can run.",
        "why": "Something on or just before line {line} does not follow Python's grammar, such as a missing colon, bracket, quote or a wrong indent.",
        "consequences": "The program will not start at all until this is fixed.",
        "concepts": ["Python syntax", "indentation", "matching brackets and quotes"],
        "direction": "Look closely at line {line} and the line just before it.",
        "more": "Python reports the place where it got confused, which is sometimes one line after the real mistake. Unclosed brackets and quotes are the most common cause of confusing locations.",
        "hints": [
            "Python needs code to follow exact rules for colons, brackets, quotes and indentation.",
            "Look at line {line}: `{evidence}`, and the line above it.",
            "Check that every bracket and quote is closed, and that lines starting a block (if, for, def) end with a colon.",
            "Fix the character Python is complaining about, then run the analysis again to find any further problems.",
        ],
        "solution_explanation": "Syntax errors need a person to fix the exact character, because there are many possible intended meanings. Once the code parses, BugHound can analyze it fully.",
        "questions": [
            {"q": "What is the first thing you would check on that line?", "concepts": [["colon", ":", "bracket", "parenthes", "quote", "indent", "spelling"]]},
        ],
    },
}

# The three original heuristic issue types map onto rule ids here.
LEGACY_TYPE_TO_RULE = {
    "Code Quality": "print_statement",
    "Reliability": "bare_except",
    "Maintainability": "todo_comment",
}


def get_rule(rule_id: Optional[str]) -> Optional[Dict[str, object]]:
    if not rule_id:
        return None
    return RULES.get(rule_id)


def fill(text: str, issue: Dict[str, object]) -> str:
    """Fill {line} and {evidence} placeholders from an issue."""
    line = issue.get("line") or "?"
    evidence = issue.get("evidence") or "this line"
    return text.replace("{line}", str(line)).replace("{evidence}", str(evidence))


def fill_all(items: List[str], issue: Dict[str, object]) -> List[str]:
    return [fill(t, issue) for t in items]
