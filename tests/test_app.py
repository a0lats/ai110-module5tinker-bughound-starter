"""End-to-end UI checks with Streamlit's AppTest (offline mode, temporary database)."""
import os

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bughound_app.py")
DIV = "def average(nums):\n    total = sum(nums)\n    return total / len(nums)\n"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("BUGHOUND_DB", str(tmp_path / "history.db"))


def button(at, label):
    return next(b for b in at.button if b.label == label)


def start(mode="Learning Mode"):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(mode).run()
    at.text_area(key="code_input").set_value(DIV).run()
    button(at, "Analyze").click().run()
    assert not at.exception, at.exception
    return at


def all_text(at):
    return " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.code)


def test_learning_mode_hints_without_revealing_solution():
    at = start()
    assert "divides by a value that could be zero" in all_text(at)
    button(at, "Start guided debugging").click().run()
    for _ in range(4):
        button(at, "Next hint").click().run()
    assert button(at, "Next hint").disabled  # level 5 is never automatic
    assert button(at, "Show full solution").disabled  # needs the checkbox
    assert "raise ValueError" not in all_text(at)
    assert not at.exception


def test_learning_mode_user_fix_is_evaluated():
    at = start()
    button(at, "Start guided debugging").click().run()
    fixed = "def average(nums):\n    if not nums:\n        return 0.0\n    total = sum(nums)\n    return total / len(nums)\n"
    at.text_area(key="attempt_code").set_value(fixed).run()
    button(at, "Check my fix").click().run()
    assert any("you fixed it yourself" in s.value for s in at.success)
    assert not at.exception


def test_learning_mode_full_solution_after_confirmation():
    at = start()
    button(at, "Start guided debugging").click().run()
    next(c for c in at.checkbox if "full solution" in c.label).check().run()
    button(at, "Show full solution").click().run()
    assert "raise ValueError" in all_text(at)


def test_developer_mode_patch_tests_assess_approve_and_restore():
    at = start("Developer Mode")
    button(at, "Propose targeted patch").click().run()
    assert "if not nums:" in all_text(at)
    button(at, "Generate tests").click().run()
    button(at, "Run tests and assess").click().run()
    assert any(m.label == "Fix confidence" for m in at.metric)
    assert any(m.label == "Risk level" for m in at.metric)
    button(at, "✦ Approve and apply").click().run()
    assert "applied" in all_text(at)
    button(at, "Restore").click().run()
    assert "restored" in all_text(at)
    assert not at.exception
