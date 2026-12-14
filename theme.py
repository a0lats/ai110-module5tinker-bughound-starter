"""Y2K chrome theme for the Streamlit UI: black and grey, silver chrome type, cursive chrome logo."""

import html
from contextlib import contextmanager
from typing import Iterable, Iterator, Optional

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&family=Yellowtail&display=swap');

:root {
  --bh-black: #0a0a0b;
  --bh-panel: #141416;
  --bh-line: #3a3a3f;
  --bh-grey: #a9a9b0;
  --bh-silver: #ececf0;
  --bh-chrome: linear-gradient(180deg, #ffffff 0%, #d9d9de 22%, #6f6f76 48%, #f2f2f5 62%, #9a9aa1 82%, #ffffff 100%);
}

html, body, [class*="css"], .stMarkdown, p, li, label, input {
  font-family: 'Inter', -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif !important;
}
.stMarkdown p, .stMarkdown li { font-size: 1.02rem; line-height: 1.65; color: #ececf0; }
textarea, pre, code, .bh-code table { font-family: 'JetBrains Mono', ui-monospace, Menlo, monospace !important; }
.stApp {
  background:
    radial-gradient(circle at 85% 10%, rgba(255,255,255,0.05) 0, transparent 35%),
    repeating-linear-gradient(0deg, rgba(255,255,255,0.015) 0 1px, transparent 1px 4px),
    var(--bh-black);
}
header[data-testid="stHeader"] { background: transparent; }

/* Headings: solid and readable; chrome is kept for the logo and main buttons */
h1, h2, h3 {
  font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif !important;
  font-weight: 700 !important;
  letter-spacing: 0.01em;
  color: #f4f4f6 !important;
}

/* Top strip and hero */
.bh-strip {
  display: flex; align-items: center; justify-content: space-between; gap: 1rem;
  border-top: 1px solid var(--bh-line); border-bottom: 1px solid var(--bh-line);
  padding: 6px 0; margin-bottom: 1.2rem;
  font-size: 0.75rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--bh-grey);
}
.bh-hero { text-align: center; margin: 0.2rem 0 0.4rem; }
.bh-title {
  font-family: 'Yellowtail', 'Brush Script MT', cursive; font-weight: 400;
  font-size: clamp(4rem, 11vw, 8rem); line-height: 1.05; padding: 0 0.15em 0.1em;
  background: var(--bh-chrome); -webkit-background-clip: text; background-clip: text; color: transparent;
  -webkit-text-stroke: 1px rgba(255,255,255,0.35);
  filter: drop-shadow(0 3px 0 #000) drop-shadow(0 0 18px rgba(255,255,255,0.18));
}
.bh-tagline { margin-top: 0.1rem; font-weight: 500; letter-spacing: 0.12em; color: var(--bh-grey); text-transform: uppercase; font-size: 0.85rem; }

/* Pipeline stepper */
.bh-steps { display: flex; gap: 0; margin: 1.2rem 0 1.6rem; border: 1px solid var(--bh-line); border-radius: 2px; overflow: hidden; }
.bh-step { flex: 1; text-align: center; padding: 0.6rem 0.3rem; font-size: 0.82rem; letter-spacing: 0.02em;
  color: #85858c; border-right: 1px solid var(--bh-line); background: #0f0f11; }
.bh-step:last-child { border-right: none; }
.bh-step.done { color: var(--bh-silver); background: #17171a; }
.bh-step.now { color: #0a0a0b; background: var(--bh-chrome); font-weight: 700; }

/* Sidebar */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #121214 0%, #0a0a0b 100%);
  border-right: 1px solid var(--bh-line);
}

/* Buttons: chrome pills */
.stButton > button, .stDownloadButton > button {
  font-family: 'Inter', sans-serif !important; font-weight: 600;
  letter-spacing: 0.02em; font-size: 0.9rem;
  border-radius: 999px; border: 1px solid #5b5b62;
  background: linear-gradient(180deg, #2a2a2e 0%, #141416 100%); color: var(--bh-silver);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.18), 0 0 0 1px #000;
  transition: all 0.15s ease;
}
.stButton > button:hover { border-color: var(--bh-silver); color: #fff; box-shadow: inset 0 1px 0 rgba(255,255,255,0.3), 0 0 12px rgba(255,255,255,0.15); }
.stButton > button[kind="primary"] {
  background: var(--bh-chrome); color: #0a0a0b; border: 1px solid #fff;
  text-shadow: 0 1px 0 rgba(255,255,255,0.6);
}
.stButton > button:disabled { opacity: 0.35; }

/* Panels, expanders, metrics */
[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 2px !important; border-color: var(--bh-line) !important; background: var(--bh-panel); }
[data-testid="stExpander"] details { border-radius: 2px; border: 1px solid var(--bh-line); background: var(--bh-panel); }
[data-testid="stMetric"] {
  border: 1px solid var(--bh-line); border-radius: 2px; padding: 0.6rem 0.8rem; background: var(--bh-panel);
  position: relative;
}
[data-testid="stMetricLabel"] p { font-size: 0.85rem !important; color: var(--bh-grey); }
[data-testid="stMetricValue"] { font-family: 'Inter', sans-serif !important; font-weight: 700; color: #ffffff; }

/* Inputs and code */
textarea, input, [data-baseweb="select"] > div { border-radius: 2px !important; background: #0f0f11 !important; border-color: var(--bh-line) !important; }
pre, code { border-radius: 2px !important; }
:not(pre) > code { color: var(--bh-silver) !important; background: #1d1d21 !important; }
hr { border-color: var(--bh-line) !important; }

/* Alerts: greyscale instead of blue / yellow / green */
[data-testid="stAlert"] > div, [data-testid="stAlertContainer"] {
  background: #17171a !important; border: 1px solid var(--bh-line) !important; border-left: 3px solid var(--bh-silver) !important;
  border-radius: 2px !important; color: var(--bh-silver) !important;
}
[data-testid="stAlert"] p, [data-testid="stAlertContainer"] p { color: var(--bh-silver) !important; }
[data-testid="stAlertContentWarning"], [data-testid="stAlertContentError"] { color: #ffffff !important; }

/* Radio and checkbox accents */
[data-baseweb="radio"] div:first-child, [data-baseweb="checkbox"] span { border-color: var(--bh-silver) !important; }

/* Code view with highlighted lines */
.bh-code { border: 1px solid var(--bh-line); border-radius: 2px; background: #0d0d0f; overflow-x: auto; margin: 0.3rem 0 0.8rem; }
.bh-code-title { font-size: 0.8rem; letter-spacing: 0.02em; color: var(--bh-grey);
  padding: 0.35rem 0.7rem; border-bottom: 1px solid var(--bh-line); background: #121214; }
.bh-code table { border-collapse: collapse; width: 100%; margin: 0 !important; font-size: 0.88rem; }
.bh-code td { padding: 0 0.7rem; white-space: pre; line-height: 1.6; color: #e2e2e6; border: none; }
.bh-code td.n { width: 1%; text-align: right; color: #55555c; user-select: none; border-right: 1px solid #222226; }
.bh-code tr.hl td { background: linear-gradient(90deg, rgba(230,230,235,0.20), rgba(230,230,235,0.04)); color: #ffffff; }
.bh-code tr.hl td.n { color: #0a0a0b; background: var(--bh-chrome); font-weight: 700; }
.bh-code tr.add td { background: rgba(255,255,255,0.10); color: #ffffff; }
.bh-code tr.add td.n::before { content: "+"; margin-right: 4px; color: var(--bh-silver); }
.bh-code tr.del td { background: rgba(0,0,0,0.55); color: #6f6f76; text-decoration: line-through; }
.bh-code tr.del td.n::before { content: "-"; margin-right: 4px; }

/* Remaining code blocks (e.g. history diffs) in greyscale */
[data-testid="stCode"] pre, [data-testid="stCode"] code, [data-testid="stCode"] span { color: #c8c8ce !important; }

/* Badges */
.bh-badges { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0.2rem 0 0.4rem; }
.bh-badge { border: 1px solid var(--bh-line); background: #17171a; padding: 0.3rem 0.7rem; border-radius: 999px; font-size: 0.88rem; color: #ffffff; }
.bh-badge small { color: var(--bh-grey); margin-right: 0.35rem; font-size: 0.8rem; }
.bh-why { color: var(--bh-grey); font-size: 0.88rem; margin-bottom: 0.4rem; }

/* What's next card */
.bh-next { border: 1px solid var(--bh-line); border-left: 3px solid var(--bh-silver); background: #121214; padding: 0.7rem 1rem; margin: -0.6rem 0 1.4rem; }
.bh-next b { display: block; font-size: 0.75rem; letter-spacing: 0.1em; text-transform: uppercase; color: var(--bh-grey); margin-bottom: 0.2rem; }
.bh-next span { color: #ffffff; font-size: 1rem; }

/* Loader: a chrome bar sweeping across a track */
.bh-loader { margin: 0.8rem 0; }
.bh-loader-text { font-size: 0.85rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--bh-silver); margin-bottom: 0.4rem; }
.bh-loader-text::after { content: ""; animation: bh-dots 1.2s steps(4, end) infinite; }
.bh-track { position: relative; height: 6px; border: 1px solid var(--bh-line); background: #0f0f11; overflow: hidden; border-radius: 999px; }
.bh-track::before { content: ""; position: absolute; top: 0; bottom: 0; width: 35%; left: -35%;
  background: var(--bh-chrome); border-radius: 999px; animation: bh-sweep 1.1s ease-in-out infinite; }
@keyframes bh-sweep { 0% { left: -35%; } 100% { left: 100%; } }
@keyframes bh-dots { 0% { content: ""; } 25% { content: "."; } 50% { content: ".."; } 75% { content: "..."; } }

/* Footer */
.bh-footer { display: flex; justify-content: space-between; margin-top: 2.5rem; padding-top: 0.6rem; border-top: 1px solid var(--bh-line);
  font-size: 0.75rem; letter-spacing: 0.08em; color: var(--bh-grey); text-transform: uppercase; }
</style>
"""

HEADER = """
<div class="bh-strip">
  <span>BugHound&trade;</span>
  <span>{mode}</span>
  <span>{engine}</span>
</div>
<div class="bh-hero">
  <div class="bh-title">BugHound</div>
  <div class="bh-tagline">Teach the fix. Then ship the fix.</div>
</div>
"""

STEPS = {
    "learning": ["Analyze", "Explain", "Hints", "Your fix", "Fixed"],
    "developer": ["Analyze", "Review", "Fix and test", "Decide", "Done"],
}

FOOTER = """
<div class="bh-footer"><span>BugHound</span><span>No silent bugs.</span><span>Debug is learned</span></div>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def render_header(mode_label: str = "", engine_label: str = "") -> None:
    st.markdown(HEADER.replace("{mode}", mode_label).replace("{engine}", engine_label), unsafe_allow_html=True)


def render_steps(mode: str, current: int) -> None:
    """Show where the user is in the pipeline. `current` is the index of the active step."""
    cells = []
    for index, name in enumerate(STEPS[mode]):
        state = "done" if index < current else ("now" if index == current else "")
        cells.append(f'<div class="bh-step {state}">{index + 1:02d} {name}</div>')
    st.markdown(f'<div class="bh-steps">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_footer() -> None:
    st.markdown(FOOTER, unsafe_allow_html=True)


def render_code(code: str, highlight: Iterable[int] = (), title: str = "", added: Iterable[int] = (), removed: Iterable[int] = ()) -> None:
    """Code with line numbers. `highlight` marks flagged lines; `added`/`removed` mark patch changes."""
    hl, add, rem = set(highlight), set(added), set(removed)
    rows = []
    for number, text in enumerate(code.splitlines() or [""], start=1):
        cls = "hl" if number in hl else "add" if number in add else "del" if number in rem else ""
        rows.append(f'<tr class="{cls}"><td class="n">{number}</td><td>{html.escape(text) or " "}</td></tr>')
    head = f'<div class="bh-code-title">{html.escape(title)}</div>' if title else ""
    st.markdown(f'<div class="bh-code">{head}<table>{"".join(rows)}</table></div>', unsafe_allow_html=True)


def render_next(text: str) -> None:
    st.markdown(f'<div class="bh-next"><b>What\'s next</b><span>{html.escape(text)}</span></div>', unsafe_allow_html=True)


@contextmanager
def loading(text: str) -> Iterator[None]:
    """Show the chrome loader while the block runs."""
    slot = st.empty()
    slot.markdown(f'<div class="bh-loader"><div class="bh-loader-text">{html.escape(text)}</div><div class="bh-track"></div></div>', unsafe_allow_html=True)
    try:
        yield
    finally:
        slot.empty()


def changed_lines(original: str, revised: str) -> tuple:
    """(removed line numbers in original, added line numbers in revised) for highlighting a patch."""
    import difflib

    removed, added = [], []
    a, b = original.splitlines(), revised.splitlines()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            removed.extend(range(i1 + 1, i2 + 1))
        if tag in ("replace", "insert"):
            added.extend(range(j1 + 1, j2 + 1))
    return removed, added


def render_edit(removed: list, added: list) -> None:
    """One patch edit: removed lines struck through, added lines highlighted, in grey tones."""
    rows = [f'<tr class="del"><td class="n"></td><td>{html.escape(t) or " "}</td></tr>' for t in removed]
    rows += [f'<tr class="add"><td class="n"></td><td>{html.escape(t) or " "}</td></tr>' for t in added]
    if not rows:
        rows = ['<tr><td class="n"></td><td>(no change)</td></tr>']
    st.markdown(f'<div class="bh-code"><table>{"".join(rows)}</table></div>', unsafe_allow_html=True)


def render_badges(items: list, why: str = "") -> None:
    """Small labeled pills, e.g. [("Severity", "Medium"), ("Issue confidence", "95%")]."""
    pills = "".join(f'<span class="bh-badge"><small>{html.escape(k)}</small>{html.escape(v)}</span>' for k, v in items)
    note = f'<div class="bh-why">{html.escape(why)}</div>' if why else ""
    st.markdown(f'<div class="bh-badges">{pills}</div>{note}', unsafe_allow_html=True)
