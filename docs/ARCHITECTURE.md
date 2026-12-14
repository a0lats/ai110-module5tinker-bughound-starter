# BugHound: Design Plan and Architecture

BugHound is an AI-assisted Python debugging tool with two modes. **Learning Mode** (the default) guides you to fix a bug yourself with explanations, progressive hints, questions and tests. **Developer Mode** proposes targeted patches, tests them in a sandbox, scores risk and confidence, and records every decision with full rollback.

Core philosophy: *BugHound teaches developers to solve bugs, not simply solve bugs for developers.*

## 1. Design goals

| Goal | How it is met |
| --- | --- |
| Explain before fixing | Every issue gets 8 explanation fields before any code changes (`explainer.py`) |
| Learn by doing | 5 hint levels, questions, test predictions and user attempts (`hints.py`, `attempt_evaluator.py`) |
| Never fake results | Tests really run; confidence is a documented formula; offline mode says what it cannot do |
| Small, reviewable changes | Line-level patches applied by our code, never by the model (`patcher.py`) |
| Safe execution | User code runs in a separate, resource-limited process (`sandbox.py`) |
| Nothing is lost | Append-only SQLite history; restoring adds a version (`history.py`) |
| Works without AI | AST-based rules, rule library, offline tests and patches; Gemini is an upgrade |
| Keep what worked | `BugHoundAgent.run()`, the risk scorer and the auto-fix policy are unchanged |

## 2. Component architecture

```mermaid
flowchart TB
    UI["bughound_app.py<br/>Streamlit UI (presentation only)"]
    WF["workflow.py<br/>Pipeline orchestration"]

    subgraph Analysis
        AG["bughound_agent.py<br/>BugHoundAgent (original)"]
        OR["offline_rules.py<br/>AST rules"]
        SC["schemas.py<br/>AI output validation"]
    end

    subgraph Learning
        EX["explainer.py"]
        HI["hints.py<br/>HintSession"]
        AE["attempt_evaluator.py"]
        RL["rule_library.py<br/>explanations, hints, questions"]
    end

    subgraph Repair_and_Validation["Repair and validation"]
        PA["patcher.py<br/>targeted edits"]
        TG["test_generator.py"]
        SB["sandbox.py<br/>isolated subprocess"]
        CO["confidence.py"]
        RA["reliability/risk_assessor.py<br/>(unchanged)"]
    end

    HS["history.py<br/>SQLite version store"]
    AI["ai_utils.py + llm_client.py<br/>Gemini (optional)"]
    PR["prompts/*.txt"]

    UI --> WF
    WF --> AG & EX & HI & AE & PA & TG & CO & RA & HS
    AG --> OR & SC & AI
    EX --> RL & AI
    HI --> RL & AI
    AE --> TG & CO
    PA --> AI
    TG --> SB & AI
    CO --> OR
    AI --> PR
```

**Layers.** The UI only displays results and collects input. All decisions live in `workflow.py` and the modules below it, so every feature can be tested without the UI.

## 3. The extended pipeline

| Stage | What happens | Module |
| --- | --- | --- |
| PLAN | Start a session in the chosen mode; save the original as version 1 | `workflow.start` |
| ANALYZE | Offline rules or Gemini (with fallback); every issue gets a line number and evidence | `bughound_agent`, `offline_rules`, `schemas` |
| EXPLAIN | 8 explanation fields per issue, plus "explain more" on request | `explainer` |
| GUIDE | Learning Mode: hints 1-4, questions, predictions, user attempts; level 5 only on request | `hints`, `attempt_evaluator` |
| PROPOSE | Developer Mode: targeted line edits with a reason for each | `patcher` |
| TEST | Generate tests, run them on original and proposed code, compare; compute risk and confidence | `test_generator`, `sandbox`, `risk_assessor`, `confidence` |
| REFLECT | Decide: meets auto-fix policy, needs review, or no fix possible | `workflow.validate` |
| HISTORY | Record proposals, attempts, approvals, rejections and restores | `history` |

## 4. Sequence diagrams

### 4.1 Learning Mode

```mermaid
sequenceDiagram
    actor L as Learner
    participant UI as Streamlit UI
    participant WF as Workflow
    participant AN as Analyzer (rules / Gemini)
    participant EX as Explainer
    participant HI as Hint session
    participant AE as Attempt evaluator
    participant SB as Sandbox
    participant H as History (SQLite)

    L->>UI: Paste code, press Analyze
    UI->>WF: start(code, learning)
    WF->>H: create session, save original (v1)
    WF->>AN: analyze(code)
    AN-->>WF: issues (type, severity, line, evidence)
    WF->>EX: explain each issue
    EX-->>WF: explanations (no corrected code)
    WF-->>UI: issues + explanations + issue confidence

    L->>UI: Start guided debugging
    UI->>WF: start_guide(issue)
    WF->>HI: new session (hint plan, questions)
    loop Until the learner fixes it or asks for the answer
        L->>UI: Next hint / answer a question / predict a test
        UI->>HI: next_hint() or evaluate_answer()
        HI-->>UI: hint level 1-4 or feedback
    end
    L->>UI: Submit own fix
    UI->>WF: submit_attempt(attempt)
    WF->>AE: evaluate(original, attempt, issue)
    AE->>AN: re-analyze attempt
    AE->>SB: run tests on original and attempt
    SB-->>AE: results per test
    AE-->>WF: resolved?, what's right, what remains
    WF->>H: save attempt version
    WF-->>UI: feedback (no AI solution if the fix already works)
    opt Learner explicitly asks for level 5
        UI->>WF: build_solution(issue)
        WF-->>UI: targeted patch + full explanation
    end
```

### 4.2 Developer Mode

```mermaid
sequenceDiagram
    actor D as Developer
    participant UI as Streamlit UI
    participant WF as Workflow
    participant PA as Patcher
    participant TG as Test generator
    participant SB as Sandbox
    participant RC as Risk + Confidence
    participant H as History (SQLite)

    D->>UI: Analyze (same as Learning Mode)
    D->>UI: Propose targeted patch
    UI->>WF: propose(code, issues)
    WF->>PA: Gemini edits (validated) or offline generators
    PA-->>WF: edits, patched code, diff, flags, unpatched reasons
    WF-->>UI: per-edit removed/added lines and reasons

    D->>UI: Generate tests (review them)
    UI->>WF: generate_tests(code, issues)
    WF->>TG: offline tests + Gemini tests (as data)
    D->>UI: Run tests and assess
    UI->>WF: validate(code, issues, patch, tests)
    WF->>SB: run tests on original and proposed code
    SB-->>WF: results
    WF->>RC: risk score (unchanged policy) + fix confidence
    RC-->>WF: scores with reasons, decision
    WF->>H: save ai_patch version
    WF-->>UI: test results, risk, confidence, decision

    alt Approve
        D->>UI: Approve and apply
        UI->>WF: decide(approve=True)
        WF->>H: save applied version
    else Reject
        D->>UI: Reject (with reason)
        UI->>WF: decide(approve=False)
        WF->>H: save rejected version
    end
    opt Roll back
        D->>UI: Restore version N
        UI->>H: restore(N) adds a new "restored" version
    end
```

## 5. Data model (history)

```mermaid
erDiagram
    SESSIONS ||--o{ VERSIONS : has
    SESSIONS {
        int id PK
        text created_at
        text mode
        text title
    }
    VERSIONS {
        int id PK
        int session_id FK
        int number
        text created_at
        text kind "original | attempt | ai_patch | applied | rejected | restored"
        text author "user | ai | system"
        text code
        text description
        json issue
        json risk
        json confidence
        json tests
        text decision_reason
        int parent_number "set for restored versions"
    }
```

Rows are only ever inserted. The current code is the newest `original`, `attempt`, `applied` or `restored` version. The database lives at `data/bughound_history.db` (git-ignored), or at the path in `BUGHOUND_DB`.

## 6. Scoring

**Risk** (unchanged, `reliability/risk_assessor.py`): how dangerous is it to apply the change? Starts at 100 and loses points for issue severity and structural changes. Auto-fix requires level "low" and score 90 or more. BugHound additionally blocks auto-fix when any test fails.

**Confidence** (`confidence.py`): how strongly does the evidence support the diagnosis and the fix? Never used to auto-apply. Capped at 99.

| Issue confidence | Points |
| --- | --- |
| Start: deterministic rule / AI model | 85 / 60 |
| Quoted evidence appears on the reported line | +10 |
| AI issue without matching evidence | -15 |
| AI issue also found by an offline rule | +15 |
| Code does not parse (non-syntax issues) | -20 |

| Fix confidence | Points |
| --- | --- |
| No change produced | score = 0 |
| Start | 50 |
| New code parses (if not: capped at 5) | +10 |
| Diagnosed issues no longer detected | +15 |
| Each diagnosed issue still detected (max -50) | -25 |
| Introduces new issues | -15 |
| Patch flagged as larger than needed | -10 |
| All bug-targeted tests pass / any fails | +15 / -20 |
| All behavior-preservation tests pass / any fails | +10 / -15 |
| No tests run | no bonus; marked "not yet validated" |

## 7. Tests the system generates

| Kind | Example | Passes when |
| --- | --- | --- |
| regression | `average([1, 2, 3])` | the fix returns the same as the original |
| issue | `average([])` for a division issue | the fix does not raise ZeroDivisionError |
| repeat | `add_item(4)` called twice | both calls return the same result |
| explore | `average(None)` | never graded; shown for information |
| ai | Gemini-designed case with an expected value or exception | the expectation is met |

AI tests are data (function name, JSON arguments, expectation). No AI-written code is executed. A passing suite is evidence, not proof.

## 8. Sandbox and safety

- User code never runs in the app process. Each run uses a fresh temp folder, `python -I`, a minimal environment, and a new namespace per test.
- Linux/macOS limits: CPU time, 256 MB memory, 1 MB max file write, 64 open files; 2 s per test; 15 s per run.
- Known limits: a subprocess is not a full security sandbox. On Windows the resource limits are unavailable, and code can read the user's files or use the network. Run BugHound locally on code you are willing to execute; use a container before exposing it publicly.

## 9. Offline vs Gemini

| Capability | Offline | With Gemini |
| --- | --- | --- |
| Detection | 3 original rules + 7 AST rules + syntax check | AI analysis, validated; falls back to rules |
| Explanations and hints | Full, for every rule | Also for issues the rules cannot see |
| Answer feedback | Concept checklist (wording-independent) | AI judges the reasoning |
| Patches | 5 rule fixers; others explain why a person must decide | Structured AI edits, validated; rewrite fallback flagged |
| Tests | Generated from function signatures | Plus AI-designed cases |
| Confidence, risk, history, rollback | Yes | Yes |

## 10. File map

| File | Responsibility |
| --- | --- |
| `bughound_app.py` | Streamlit UI for both modes and history |
| `workflow.py` | Pipeline orchestration (business logic) |
| `bughound_agent.py` | Original agent: analysis and full rewrite, with fallback |
| `offline_rules.py` | AST-based detection rules |
| `rule_library.py` | Explanations, hints, questions and solutions per rule |
| `schemas.py`, `ai_utils.py` | AI response validation and prompt helpers |
| `explainer.py`, `hints.py`, `attempt_evaluator.py` | Learning Mode |
| `patcher.py`, `test_generator.py`, `sandbox.py`, `confidence.py` | Repair and validation |
| `history.py` | SQLite version history |
| `reliability/risk_assessor.py` | Risk scoring and auto-fix policy (unchanged) |
| `prompts/` | Prompt templates for each AI task |
| `tests/` | 50 tests, all offline, including end-to-end UI tests |
