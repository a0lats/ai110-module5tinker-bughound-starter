import os

import streamlit as st
from dotenv import load_dotenv

import hints
import test_generator
from theme import apply_theme, changed_lines, loading, render_badges, render_code, render_edit, render_footer, render_header, render_next, render_steps
from history import HistoryStore
from llm_client import GeminiClient
from workflow import DEVELOPER, LEARNING, Workflow

# ----------------------------
# App setup
# ----------------------------
st.set_page_config(page_title="BugHound", page_icon="🐶", layout="wide")
apply_theme()

load_dotenv()

SAMPLE_SNIPPETS = {
    "grade_tracker.py (long, 11 issues)": """# TODO: load grades from a database instead of a file
import json


def load_grades(path):
    f = open(path)
    try:
        return json.load(f)
    except:
        return {}


def average(scores):
    total = 0
    for s in scores:
        total += s
    return total / len(scores)


def add_student(name, roster=[]):
    roster.append(name)
    return roster


def letter_grade(score):
    if score == None:
        return "N/A"
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    return "C"
    print("graded", score)


def class_report(list):
    print("Building report...")
    report = {}
    for student, scores in list.items():
        try:
            report[student] = letter_grade(average(scores))
        except KeyError:
            pass
    return report


def percent_change(old, new):
    return (new - old) / old * 100
""",
    "average.py (division)": """def average(nums):
    total = sum(nums)
    return total / len(nums)
""",
    "shopping_cart.py (shared default)": """def add_item(item, cart=[]):
    cart.append(item)
    return cart
""",
    "mixed_issues.py": """# TODO: replace with real implementation
def compute(x, y):
    print("computing...")
    try:
        return x / y
    except:
        return 0
""",
    "find_user.py (None check)": """def find_user(users, name):
    for user in users:
        if user.get("name") == name:
            return user
    result = None
    if result == None:
        return "not found"
""",
    "print_spam.py": """def greet(name):
    print("Hello", name)
    print("Welcome!")
    return True
""",
    "cleanish.py": """import logging

def add(a, b):
    logging.info("Adding numbers")
    return a + b
""",
}

SEVERITY_ICON = {"High": "◆◆◆", "Medium": "◆◆◇", "Low": "◆◇◇"}
STATUS_ICON = {"pass": "✓", "fail": "✕", "observed": "◌", "error": "!"}


@st.cache_resource
def get_history() -> HistoryStore:
    return HistoryStore()


def reset_results() -> None:
    for key in ("result", "selected", "guide", "more", "attempt_eval", "patch", "tests", "validation",
                "decision_done", "prediction", "learn_tests", "answer_feedback"):
        st.session_state.pop(key, None)


# ----------------------------
# Sidebar controls
# ----------------------------
st.sidebar.header("Settings")

mode_label = st.sidebar.radio(
    "Mode",
    ["Learning Mode", "Developer Mode"],
    help="Learning Mode guides you to fix the bug yourself. Developer Mode proposes, tests and applies patches.",
)
mode = LEARNING if mode_label == "Learning Mode" else DEVELOPER
if st.session_state.get("mode") != mode:
    st.session_state["mode"] = mode
    reset_results()

engine = st.sidebar.selectbox(
    "Analysis engine",
    ["Offline rules (no API)", "Gemini (requires API key)"],
    help="Offline rules run fully on your machine. Gemini adds AI analysis, and BugHound falls back to offline rules if it fails.",
)
if engine == "Gemini (requires API key)":
    st.sidebar.warning("⚠️ Gemini Free Tier: about 20 requests. Use offline rules for practice to save your quota.")

model_name = st.sidebar.selectbox(
    "Gemini model",
    ["gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-pro"],
    disabled=(engine != "Gemini (requires API key)"),
)
temperature = st.sidebar.slider(
    "Temperature", min_value=0.0, max_value=1.0, value=0.2, step=0.1,
    disabled=(engine != "Gemini (requires API key)"),
    help="Only used with Gemini. Controls how random the AI's answers are: 0 gives the same, focused answer each time; higher values give more varied answers. Keep it low for debugging.",
)

st.sidebar.divider()
sample_choice = st.sidebar.selectbox("Load a sample snippet", ["(none)"] + list(SAMPLE_SNIPPETS.keys()))
show_debug = st.sidebar.checkbox("Show agent trace", value=False)

client = None
if engine == "Offline rules (no API)":
    st.sidebar.info("Offline mode: built-in rules, no network calls.")
else:
    if not os.getenv("GEMINI_API_KEY", "").strip():
        st.sidebar.error("Missing GEMINI_API_KEY. Add it to your .env file to use Gemini.")
    else:
        client = GeminiClient(model_name=model_name, temperature=temperature)
        st.sidebar.info("Gemini ready, with offline fallback.")

render_header(mode_label, "Gemini + offline fallback" if client else "Offline rules")

history = get_history()
wf = Workflow(client=client, history=history)

# ----------------------------
# Code input
# ----------------------------
if sample_choice != "(none)" and st.session_state.get("loaded_sample") != sample_choice:
    st.session_state["code_input"] = SAMPLE_SNIPPETS[sample_choice]
    st.session_state["loaded_sample"] = sample_choice
    reset_results()

st.subheader("Your code")
code_input = st.text_area(
    "Paste a Python snippet", key="code_input", height=220,
    placeholder="Paste code here...", label_visibility="collapsed",
)
if st.button("Analyze", type="primary", use_container_width=True):
    if not code_input.strip():
        st.warning("Paste some code or load a sample snippet to begin.")
    elif engine == "Gemini (requires API key)" and client is None:
        st.error("Gemini is selected, but no API key is available.")
    else:
        reset_results()
        with loading("BugHound is sniffing around"):
            st.session_state["result"] = wf.start(code_input, mode)

result = st.session_state.get("result")
if not result:
    st.info("Paste code (or load a sample) and press Analyze. Nothing is changed until you decide.")
    render_footer()
    st.stop()

code = result["code"]
issues = result["issues"]
session_id = result["session_id"]

if mode == LEARNING:
    stage = 1
    g = st.session_state.get("guide")
    if g and (g["level"] > 0 or g["answers"] or st.session_state.get("prediction")):
        stage = 2
    if st.session_state.get("attempt_eval"):
        stage = 4 if st.session_state["attempt_eval"].get("resolved") else 3
else:
    stage = 1
    if st.session_state.get("validation"):
        stage = 3
    if st.session_state.get("decision_done"):
        stage = 4
render_steps(mode, stage)

NEXT_STEP = {
    LEARNING: [
        "Read the analysis below.",
        "Read the explanation, then take a hint or try your own fix below.",
        "Keep going: take another hint if you need it, then check your fix at the bottom.",
        "Some things are still open. Check the feedback, take another hint, and try again.",
        "You fixed it. Review your version in the history, or pick another issue.",
    ],
    DEVELOPER: [
        "Read the analysis below.",
        "Review the issues, then press Fix and test.",
        "Review the issues, then press Fix and test.",
        "Check the edits and scores, then approve or reject the patch.",
        "Done. Compare or restore versions in the history.",
    ],
}
if issues:
    if mode == DEVELOPER and st.session_state.get("decision_done"):
        render_next(f"Patch {st.session_state['decision_done']}. Compare or restore versions in the history.")
    else:
        render_next(NEXT_STEP[mode][stage])

if any("API Error" in log.get("message", "") for log in result["logs"]):
    st.warning("⚠️ The Gemini request failed, so BugHound used its offline rules instead.")

if not issues:
    st.success("No issues detected. Remember: no issues found is not the same as proof the code is correct.")


def issue_label(i: int) -> str:
    issue = issues[i]
    line = f"line {issue['line']}" if issue.get("line") else "line ?"
    return f"{SEVERITY_ICON.get(issue['severity'], '◇◇◇')} {result['explanations'][i]['title']} ({line})"


def render_explanation(i: int, show_code: bool = True) -> None:
    e = result["explanations"][i]
    conf = result["issue_confidence"][i]
    render_badges(
        [("Severity", e["severity"]), ("Issue confidence", f"{conf['score']}%")],
        why="Why this confidence: " + " ".join(conf["reasons"]),
    )
    if show_code:
        line = issues[i].get("line")
        render_code(code, [line] if line else [], title=e["location"])
    else:
        st.markdown(f"**Where:** {e['location']}")
    st.markdown(f"**What's wrong:** {e['what']}")
    st.markdown(f"**Why it happens:** {e['why']}")
    st.markdown(f"**If left unresolved:** {e['consequences']}")
    if e["concepts"]:
        st.markdown("**Concepts:** " + ", ".join(e["concepts"]))
    st.markdown(f"**A direction to explore:** {e['direction']}")
    if e["source"] == "basic":
        st.caption(f"Basic explanation only. {e.get('note', '')}")
    more = st.session_state.setdefault("more", {})
    if st.button("Explain this in more depth", key=f"more_{i}"):
        more[i] = wf.explain_more(issues[i], code)
    if i in more:
        st.info(more[i]["text"])


def render_test_rows(report: dict, show_original: bool = True) -> None:
    if not report or not report.get("ran"):
        st.caption("No tests were run.")
        return
    s = report["summary"]
    st.markdown(f"**Results:** ✓ {s.get('pass', 0)} passed · ✕ {s.get('fail', 0)} failed · ◌ {s.get('observed', 0)} observed")
    for err in report.get("errors", []):
        st.error(err)
    for row in report["rows"]:
        title = f"{STATUS_ICON.get(row['status'], '')} {row['id']} `{row['call']}` ({row['category']})"
        with st.expander(title, expanded=row["status"] == "fail"):
            st.write(row["explanation"])
            if show_original:
                st.markdown(f"- **Original:** {row['original']}")
            st.markdown(f"- **New version:** {row['proposed']}")
            st.markdown(f"- **Verdict:** {row['why']}")
            if row.get("reproduced_bug"):
                st.caption("This test reproduced the bug in the original code.")
    st.caption(report["disclaimer"])


# ============================
# LEARNING MODE
# ============================
if mode == LEARNING and issues:
    st.divider()
    left, right = st.columns([1, 2])
    with left:
        st.subheader("Detected issues")
        selected = st.radio("Pick an issue to work on", list(range(len(issues))), format_func=issue_label, key="selected")
    with right:
        st.subheader("Explanation")
        with st.expander("Explanation details", expanded=stage <= 1):
            render_explanation(selected)

    st.divider()
    st.subheader("Guided debugging")
    guide = st.session_state.get("guide")
    if guide is None or st.session_state.get("guide_for") != selected:
        # Picking an issue opens its hints right away; no extra start button.
        guide = wf.start_guide(issues[selected], code)
        st.session_state["guide"] = guide
        st.session_state["guide_for"] = selected
        for key in ("attempt_eval", "prediction", "answer_feedback", "learn_tests"):
            st.session_state.pop(key, None)
    st.caption("Work through it with hints, or jump straight to your own fix. The answer stays hidden until you ask for it.")
    if guide:
        plan = guide["plan"]
        if plan["source"] == "unavailable":
            st.warning(plan["note"])
        hint_col, ask_col = st.columns(2)
        with hint_col:
            st.markdown(f"**Hints** (level {guide['level']} of 5)")
            for hint in guide["shown"]:
                with st.container(border=True):
                    st.caption(f"Level {hint['level']}: {hint['name']}")
                    st.write(hint["text"])
            can_hint = guide["level"] < hints.MAX_GUIDED_LEVEL and plan["hints"]
            if st.button("Next hint", disabled=not can_hint):
                hints.next_hint(guide)
                st.rerun()
            if not guide["solution_revealed"]:
                sure = st.checkbox("I want to see the full solution (level 5)")
                if st.button("Show full solution", disabled=not sure):
                    hints.reveal_solution(guide, True, wf.build_solution(guide["issue"], code))
                    st.rerun()
            else:
                solution = guide["solution"]
                st.markdown("**Full explanation and solution**")
                st.write(solution["explanation"])
                if solution.get("patched_code") and solution["patched_code"] != code:
                    _, added_sol = changed_lines(code, solution["patched_code"])
                    render_code(solution["patched_code"], added=added_sol, title="Suggested correction · changed lines highlighted")
                for item in solution.get("unpatched", []):
                    st.info(f"No automatic code for this one: {item['reason']}")

        with ask_col:
            question = hints.current_question(guide)
            if question:
                with st.expander("Answer a question (optional)", expanded=bool(st.session_state.get("answer_feedback"))):
                    st.write(question["q"])
                    answer = st.text_area("Your answer", key=f"answer_{len(guide['answers'])}", height=90)
                    if st.button("Submit answer"):
                        st.session_state["answer_feedback"] = hints.evaluate_answer(guide, question, answer, client)
                        st.rerun()
                    fb = st.session_state.get("answer_feedback")
                    if fb:
                        icon = {"correct": "✓", "partially_correct": "◐", "incorrect": "○"}.get(fb["verdict"], "·")
                        st.markdown(f"{icon} {fb['feedback']}")
                        if fb.get("note"):
                            st.caption(fb["note"])

            with st.expander("Predict a test (optional)", expanded=bool(st.session_state.get("prediction"))):
                if "learn_tests" not in st.session_state:
                    st.session_state["learn_tests"] = test_generator.offline_tests(code, [guide["issue"]])
                ltests = [t for t in st.session_state["learn_tests"] if t["kind"] in ("issue", "regression", "repeat")]
                if not ltests:
                    st.caption("No testable functions were found for predictions.")
                else:
                    pick = st.selectbox("Choose a call", list(range(len(ltests))),
                                        format_func=lambda k: f"{ltests[k]['function']}({', '.join(repr(a) for a in ltests[k]['args'])})")
                    guess = st.radio("What will the ORIGINAL code do?", ["Return a value", "Raise an error"], horizontal=True, key=f"guess_{pick}")
                    if st.button("Reveal result"):
                        outcome = test_generator.run_single(code, ltests[pick])
                        right = (guess == "Return a value") == outcome["ok"]
                        st.session_state["prediction"] = {"right": right, "outcome": outcome["outcome"], "why": ltests[pick]["explanation"]}
                        st.rerun()
                    pred = st.session_state.get("prediction")
                    if pred:
                        st.markdown(("✓ Good prediction. " if pred["right"] else "○ Not what happened. ") + f"It {pred['outcome']}.")
                        st.caption(pred["why"])

        st.markdown("**Try your own fix**")
        attempt = st.text_area("Edit the code and check it", value=code, height=200, key="attempt_code")
        if st.button("Check my fix", type="primary", use_container_width=True):
            with loading("Running your version in the sandbox"):
                st.session_state["attempt_eval"] = wf.submit_attempt(guide, attempt, session_id)
            st.rerun()
        ev = st.session_state.get("attempt_eval")
        if ev:
            (st.success if ev["resolved"] else st.info)(ev["feedback"])
            for item in ev["got_right"]:
                st.markdown(f"- ✓ {item}")
            for item in ev["remaining"]:
                st.markdown(f"- ✕ {item}")
            if ev.get("confidence"):
                st.caption(f"Fix confidence: {ev['confidence']['score']}%. " + " ".join(ev["confidence"]["reasons"]))
            if ev.get("tests"):
                with st.expander("Test details"):
                    render_test_rows(ev["tests"])
            if not ev["resolved"] and guide["level"] < hints.MAX_GUIDED_LEVEL:
                st.caption("Stuck? Ask for the next hint above.")

# ============================
# DEVELOPER MODE
# ============================
if mode == DEVELOPER and issues:
    st.divider()
    st.subheader("Detected issues")
    render_code(code, [iss["line"] for iss in issues if iss.get("line")], title="Your code · flagged lines highlighted")
    for i in range(len(issues)):
        with st.expander(issue_label(i), expanded=(i == 0 and stage <= 1)):
            render_explanation(i, show_code=False)

    st.divider()
    if st.button("Fix and test", type="primary", use_container_width=True,
                 help="Builds a minimal patch, generates tests, runs them on both versions in the sandbox, and scores the result."):
        for key in ("patch", "tests", "validation", "decision_done"):
            st.session_state.pop(key, None)
        with loading("Building a minimal patch and running tests in the sandbox"):
            new_patch = wf.propose(code, issues, session_id)
            generated = wf.generate_tests(code, issues) if new_patch["edits"] else {"tests": [], "notes": []}
            new_validation = wf.validate(code, issues, new_patch, generated["tests"] or None)
            if session_id and new_patch["edits"]:
                wf.record_proposal(session_id, new_patch, new_validation)
        st.session_state.update({"patch": new_patch, "tests": generated, "validation": new_validation})
        st.rerun()

    patch = st.session_state.get("patch")
    if patch:
        st.subheader("Proposed patch")
        st.caption(f"Source: {patch['source']}")
        for note in patch["notes"]:
            st.caption(note)
        for flag in patch["flags"]:
            st.warning(f"Flagged for review: {flag}")
        if not patch["edits"]:
            st.info("No automatic patch was produced.")
        with st.expander(f"Edit details ({len(patch['described'])} edits)", expanded=False):
            for k, edit in enumerate(patch["described"], start=1):
                with st.container(border=True):
                    if edit["end"] < edit["start"]:
                        where = f"insert before line {edit['start']}"
                    elif edit["end"] == edit["start"]:
                        where = f"line {edit['start']}"
                    else:
                        where = f"lines {edit['start']}-{edit['end']}"
                    st.markdown(f"**Edit {k}** ({where}): {edit['reason']}")
                    render_edit(edit["removed"], edit["added"])
        for item in patch["unpatched"]:
            st.info(f"Needs a human decision ({item['issue'].get('type')}, line {item['issue'].get('line')}): {item['reason']}")
        if patch["edits"]:
            removed_lines, added_lines = changed_lines(code, patch["patched_code"])
            c1, c2 = st.columns(2)
            with c1:
                render_code(code, removed=removed_lines, title="Before · removed lines struck through")
            with c2:
                render_code(patch["patched_code"], added=added_lines, title="After · added lines highlighted")

            gen = st.session_state.get("tests") or {"tests": [], "notes": []}
            for note in gen["notes"]:
                st.caption(note)

            validation = st.session_state.get("validation")
            if validation:
                if validation.get("tests"):
                    st.divider()
                    st.subheader("Tests")
                    with st.expander(f"{len(gen['tests'])} generated tests, run on the original and the patched code", expanded=bool(validation["tests"]["summary"].get("fail"))):
                        render_test_rows(validation["tests"])
                    s_ = validation["tests"]["summary"]
                    st.markdown(f"**Results:** ✓ {s_.get('pass', 0)} passed · ✕ {s_.get('fail', 0)} failed · ◌ {s_.get('observed', 0)} observed")
                st.divider()
                st.subheader("Assessment")
                risk, fix = validation["risk"], validation["fix_confidence"]
                m = st.columns(4)
                m[0].metric("Risk level", str(risk["level"]).upper())
                m[1].metric("Risk score", risk["score"])
                m[2].metric("Issue confidence", f"{min(validation['issue_scores'])}%" if validation["issue_scores"] else "-")
                m[3].metric("Fix confidence", f"{fix['score']}%")
                st.markdown(f"**Explanation:** {validation['summary']}")
                with st.expander("Why these scores"):
                    st.markdown("**Risk** (danger of applying the change):")
                    for r in risk["reasons"]:
                        st.markdown(f"- {r}")
                    st.markdown("**Fix confidence** (how well the evidence supports the fix):")
                    for r in fix["reasons"]:
                        st.markdown(f"- {r}")
                    st.caption("Confidence never decides auto-fixing. That stays with the risk policy.")

                decision_style = {"auto_ok": st.success, "review": st.warning, "no_fix": st.info}
                decision_style.get(validation["decision"], st.info)(validation["decision_reason"])

                if session_id and not st.session_state.get("decision_done"):
                    reason = st.text_input("Reason for your decision (optional)")
                    d1, d2 = st.columns(2)
                    if d1.button("Approve and apply", type="primary"):
                        wf.decide(session_id, patch, validation, approve=True, reason=reason)
                        st.session_state["decision_done"] = "applied"
                        st.rerun()
                    if d2.button("✕ Reject"):
                        wf.decide(session_id, patch, validation, approve=False, reason=reason)
                        st.session_state["decision_done"] = "rejected"
                        st.rerun()
                elif st.session_state.get("decision_done"):
                    st.success(f"Recorded: patch {st.session_state['decision_done']}. See the history below.")

# ============================
# HISTORY (both modes)
# ============================
if session_id:
    st.divider()
    st.subheader("Version history")
    versions = history.list_versions(session_id)
    current = history.current_version(session_id)
    st.caption(f"Current code is version {current['number']} ({current['kind']}). The original (version 1) is never overwritten.")
    for v in versions:
        who = {"user": "you", "ai": "BugHound", "system": "system"}[v["author"]]
        extra = f" · reason: {v['decision_reason']}" if v.get("decision_reason") else ""
        st.markdown(f"**v{v['number']}** · {v['kind']} · by {who} · {v['created_at']} · {v['description']}{extra}")
    if len(versions) >= 2:
        numbers = [v["number"] for v in versions]
        h1, h2, h3 = st.columns(3)
        a = h1.selectbox("Compare version", numbers, index=0)
        b = h2.selectbox("with version", numbers, index=len(numbers) - 1)
        if a != b:
            st.code(history.compare(session_id, a, b) or "(identical)", language="diff")
        restore_to = h3.selectbox("Restore version", numbers, index=0)
        if h3.button("Restore"):
            history.restore(session_id, restore_to)
            st.rerun()
    with st.expander("View current code"):
        st.code(current["code"], language="python")

if show_debug:
    st.divider()
    st.subheader("Agent trace")
    for entry in result["logs"] + wf.logs:
        st.write(f"**{entry['step']}:** {entry['message']}")

render_footer()
