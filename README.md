# 🐶 BugHound

BugHound is an AI-assisted Python debugging and learning tool. It explains bugs, guides you to fix them yourself with progressive hints, and when you want it to, proposes small tested patches with separate risk and confidence scores and full version history.

---

## What BugHound Does

BugHound helps you **understand and fix** bugs in Python code instead of just fixing them for you.

**Learning Mode (default)**
- Explains each issue before anything changes: what is wrong, why, what could happen, the concepts involved, and a direction to explore
- Progressive hints: conceptual, directional, specific, suggested approach, and only on request, the full solution
- Asks questions and gives feedback on your reasoning, not your exact wording
- Lets you predict what a test will do before revealing the result
- Checks your own fix by re-analyzing it and running tests in a sandbox

**Developer Mode**
- Targeted patches that change only the lines that need it, with a reason for each edit
- Generated tests run against the original and the patched code in an isolated process
- Separate **risk** (danger of applying) and **confidence** (strength of evidence) scores, each explained
- Approve or reject patches; the existing auto-fix policy (low risk, score 90+) is unchanged

**Both modes**
- Works fully offline with 10 rules built on Python's own parser; Gemini adds AI analysis with automatic fallback
- SQLite version history: compare any two versions and restore without losing anything

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design, component diagram, sequence diagrams and scoring methodology.

---

## Setup

### 1. Create a virtual environment (recommended)

```bash
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
# or
.venv\Scripts\activate      # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

---

## Running in Offline Mode

No API key required.

```bash
streamlit run bughound_app.py
```

In the sidebar, select:

* **Analysis engine:** Offline rules (no API)

Offline mode uses 10 rules built on Python's own parser, plus a library of explanations and hints, so every feature works without network access.

---

## Running with Gemini

### 1. Set up your API key

Copy the example file:

```bash
cp .env.example .env
```

Edit `.env` and add your Gemini API key:

```text
GEMINI_API_KEY=your_real_key_here
```

### 2. Run the app

```bash
streamlit run bughound_app.py
```

In the sidebar, select:

* **Analysis engine:** Gemini (requires API key)
* Choose a Gemini model and temperature

BugHound will use Gemini for analysis, explanations, hints, answer feedback, test design and patches. Every AI response is validated, and BugHound falls back to offline rules if Gemini fails.

---

## Running Tests

```bash
pytest
```

All 50 tests run offline with fake AI clients, including end-to-end UI tests with Streamlit's AppTest. They cover offline and Gemini analysis, API failure fallback, explanations, every hint level, user attempts, confidence, sandboxed test execution, patches, rejection, history and rollback, and the existing auto-fix rules.

Version history is stored in `data/bughound_history.db` (git-ignored).
