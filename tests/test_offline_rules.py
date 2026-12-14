import offline_rules


def rules(code):
    return [(i["line"], i["rule_id"]) for i in offline_rules.detect(code)]


def test_zero_division_flagged_and_guard_respected():
    assert rules("def avg(n):\n    return sum(n) / len(n)\n") == [(2, "possible_zero_division")]
    assert rules("def avg(n):\n    if not n:\n        return 0\n    return sum(n) / len(n)\n") == []
    assert rules("def r(x, y):\n    if y == 0:\n        return 0\n    return x / y\n") == []
    assert rules("def half(x):\n    return x / 2\n") == []


def test_none_mention_is_not_a_zero_guard():
    found = rules("def avg(n):\n    if n == None:\n        return 0\n    return sum(n) / len(n)\n")
    assert (4, "possible_zero_division") in found
    assert (2, "none_comparison") in found


def test_zero_division_caught_by_try_is_not_flagged():
    code = "def r(x, y):\n    try:\n        return x / y\n    except ZeroDivisionError:\n        return 0\n"
    assert rules(code) == []


def test_mutable_default_unreachable_swallowed_open_shadow():
    code = (
        "def add(x, items=[]):\n"
        "    items.append(x)\n"
        "    return items\n"
        "    print('never')\n"
        "def load(p):\n"
        "    f = open(p)\n"
        "    try:\n"
        "        return f.read()\n"
        "    except OSError:\n"
        "        pass\n"
        "def total(list):\n"
        "    return 1\n"
    )
    found = {rid for _, rid in rules(code)}
    assert {"mutable_default", "unreachable_code", "open_without_with", "swallowed_exception", "shadowed_builtin"} <= found


def test_syntax_error_returns_only_syntax_issue():
    found = offline_rules.detect("def f(:\n    pass\n")
    assert len(found) == 1 and found[0]["rule_id"] == "syntax_error" and found[0]["severity"] == "High"


def test_clean_code_has_no_issues():
    assert offline_rules.detect("def add(a, b):\n    return a + b\n") == []
