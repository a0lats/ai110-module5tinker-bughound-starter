"""Y2K chrome theme for the Streamlit UI: black and grey, silver chrome type, cursive chrome logo."""

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@700;900&family=Space+Mono:wght@400;700&family=Yellowtail&display=swap');

:root {
  --bh-black: #0a0a0b;
  --bh-panel: #141416;
  --bh-line: #3a3a3f;
  --bh-grey: #8e8e95;
  --bh-silver: #d7d7dc;
  --bh-chrome: linear-gradient(180deg, #ffffff 0%, #d9d9de 22%, #6f6f76 48%, #f2f2f5 62%, #9a9aa1 82%, #ffffff 100%);
}

html, body, [class*="css"], .stMarkdown, p, li, label, input, textarea {
  font-family: 'Space Mono', ui-monospace, monospace !important;
}
.stApp {
  background:
    radial-gradient(circle at 85% 10%, rgba(255,255,255,0.05) 0, transparent 35%),
    repeating-linear-gradient(0deg, rgba(255,255,255,0.015) 0 1px, transparent 1px 4px),
    var(--bh-black);
}
header[data-testid="stHeader"] { background: transparent; }

/* Headings: chrome type */
h1, h2, h3 {
  font-family: 'Orbitron', 'Space Mono', sans-serif !important;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  background: var(--bh-chrome);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent !important;
  filter: drop-shadow(0 1px 0 #000) drop-shadow(0 0 6px rgba(255,255,255,0.12));
}

/* Top strip and hero */
.bh-strip {
  display: flex; align-items: center; justify-content: space-between; gap: 1rem;
  border-top: 1px solid var(--bh-line); border-bottom: 1px solid var(--bh-line);
  padding: 6px 0; margin-bottom: 1.2rem;
  font-size: 0.68rem; letter-spacing: 0.14em; text-transform: uppercase; color: var(--bh-grey);
}
.bh-hero { text-align: center; margin: 0.2rem 0 0.4rem; }
.bh-title {
  font-family: 'Yellowtail', 'Brush Script MT', cursive; font-weight: 400;
  font-size: clamp(4rem, 11vw, 8rem); line-height: 1.05; padding: 0 0.15em 0.1em;
  background: var(--bh-chrome); -webkit-background-clip: text; background-clip: text; color: transparent;
  -webkit-text-stroke: 1px rgba(255,255,255,0.35);
  filter: drop-shadow(0 3px 0 #000) drop-shadow(0 0 18px rgba(255,255,255,0.18));
}
.bh-tagline { margin-top: 0.1rem; font-weight: 700; letter-spacing: 0.22em; color: var(--bh-grey); text-transform: uppercase; font-size: 0.78rem; }

/* Pipeline stepper */
.bh-steps { display: flex; gap: 0; margin: 1.2rem 0 1.6rem; border: 1px solid var(--bh-line); border-radius: 2px; overflow: hidden; }
.bh-step { flex: 1; text-align: center; padding: 0.55rem 0.3rem; font-size: 0.7rem; letter-spacing: 0.14em; text-transform: uppercase;
  color: #5f5f66; border-right: 1px solid var(--bh-line); background: #0f0f11; }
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
  font-family: 'Space Mono', monospace !important; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.12em; font-size: 0.78rem;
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
[data-testid="stMetricLabel"] p { text-transform: uppercase; letter-spacing: 0.14em; font-size: 0.68rem !important; color: var(--bh-grey); }
[data-testid="stMetricValue"] { font-family: 'Orbitron', sans-serif !important; color: var(--bh-silver); }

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

/* Footer */
.bh-footer { display: flex; justify-content: space-between; margin-top: 2.5rem; padding-top: 0.6rem; border-top: 1px solid var(--bh-line);
  font-size: 0.65rem; letter-spacing: 0.16em; color: var(--bh-grey); text-transform: uppercase; }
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
    "learning": ["Analyze", "Explain", "Guide", "Your fix", "History"],
    "developer": ["Analyze", "Explain", "Patch", "Test", "Decide"],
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
