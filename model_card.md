# BugHound Mini Model Card (Reflection)

---

## 1) What is this system?

**Name:** BugHound  
**Purpose:** Analyze a Python snippet, propose a fix, and run reliability checks before suggesting whether the fix should be auto-applied.

**Intended users:** Developers who want a low-risk, first-pass automated code review before human review, and students learning agentic workflows and AI reliability concepts.

---

## 2) How does it work?

BugHound runs a five-step agentic loop: PLAN → ANALYZE → ACT → TEST → REFLECT.

- **PLAN** logs that it's starting a scan + fix workflow.
- **ANALYZE** detects issues in the code. If no LLM client is available, or if the LLM's output can't be parsed as valid JSON, it falls back to a heuristic analyzer that pattern-matches for things like `print()` calls, bare `except:` blocks, and `TODO` comments. If Gemini is available, it sends the code to the model using a prompt template and expects a JSON array of issues back.
- **ACT** proposes a fix. Same heuristic/Gemini split: heuristic mode does blunt regex substitutions (e.g., swapping `print(` for `logging.info(`), while Gemini mode sends the code + detected issues to the model and expects raw rewritten Python back.
- **TEST** runs the proposed fix through `assess_risk()`, which starts at a score of 100 and deducts points based on issue severity and structural changes (e.g., code getting much shorter, `return` statements disappearing).
- **REFLECT** compares the risk score against a threshold — if risk is low enough, the fix is marked safe to auto-apply; otherwise it defers to human review.

---

## 3) Inputs and outputs

**Inputs tested:**
- `mixed_issues.py` — a file with several issue types at once (TODO comment, bare except, print statement)
- `print_spam.py` — a small file with just print statements, no other issues

**Outputs observed:**
- `mixed_issues.py` (MockClient/offline): 3 issues detected, fixer failed to produce a real fix (no rewrite available offline), risk score 0, level HIGH, no auto-fix
- `mixed_issues.py` (real Gemini): 4 issues detected (Gemini split the single bare-except issue into separate Reliability and Correctness concerns), risk score 25, level HIGH, no auto-fix
- `print_spam.py` (real Gemini): 1 issue detected, risk score 95, level LOW, **auto-fix approved**

---

## 4) Reliability and safety rules

**Rule 1: High severity issue → -40 points**
- Checks whether any detected issue is flagged "High" severity, and if so subtracts a large chunk of the risk score.
- Matters because high-severity issues (like bare `except:` blocks that can mask crashes) are the ones most likely to cause real harm if auto-fixed incorrectly.
- False positive: an LLM might over-rate an issue as "High" when it's actually cosmetic, unnecessarily blocking a safe auto-fix.
- False negative: if severity comes back in an unexpected format (before my Part 2 fix), it would silently contribute zero penalty — I fixed this by validating severity strings and defaulting unknown values to "Medium" instead of letting them pass through unpenalized.

**Rule 2: Bare except modified → -5 points**
- Checks if the original code had a bare `except:` and the fixed code no longer does, and applies only a small penalty since this change is "usually good."
- Matters because rewriting exception handling changes what errors get caught — even a well-intentioned fix here can change program behavior in ways that aren't obvious from a diff.
- False positive: rarely — most bare-except rewrites genuinely are improvements.
- False negative: this is the rule I think is weakest. A 5-point deduction is small relative to other penalties (e.g., -40 for a high severity issue), even though rewriting exception handling can meaningfully change what errors get caught or silently swallowed. A fix that changes error-handling behavior in a risky way could still end up scored as low risk overall, since this check barely moves the needle.

---

## 5) Observed failure modes

**1. MockClient offline-mode trace mismatch**
When running in "Heuristic only (no API)" mode with a MockClient, the Agent Trace still logged "Using LLM analyzer" before falling back to heuristics. The UI's mode label said offline, but the agent's internal logic (`_can_call_llm()`) only checks whether a client object exists with a `.complete()` method — it doesn't distinguish a MockClient from a real one. This made the trace misleading about what was actually happening under the hood.

**2. Unvalidated severity strings (before my fix)**
Before my Part 2 change, `_normalize_issues` accepted whatever severity string the LLM returned without validation. If Gemini returned something outside "Low"/"Medium"/"High" (a typo, a synonym, an unexpected label), it would flow straight into the risk assessor's severity checks, which only match on exact lowercase "high"/"medium"/"low" — anything else silently contributed zero risk penalty, understating risk without any warning.

---

## 6) Heuristic vs Gemini comparison

Gemini's real output was consistently more specific than the heuristic fallback. On `mixed_issues.py`, Gemini split what the heuristic analyzer treats as one "Reliability" issue (bare except) into two separate findings — a Reliability issue and a Correctness issue — giving a more nuanced picture. On the fix side, Gemini replaced a bare `except:` with a specifically-typed `except ZeroDivisionError:`, while the heuristic fixer only ever produces a generic `except Exception as e:`. Heuristic mode is consistent and predictable (same input always produces the same output), but Gemini's fixes were more targeted to the actual code. The risk scorer mostly aligned with my intuition — the confident, single-issue `print_spam.py` fix scored low risk and auto-applied, while the multi-issue `mixed_issues.py` fix correctly stayed at high risk requiring human review.

---

## 7) Human-in-the-loop decision

Scenario: any fix where the risk score falls below the auto-fix threshold — for example, the `mixed_issues.py` Gemini run, which scored 25 (HIGH risk) due to multiple issues including a High-severity one. BugHound correctly refused to auto-apply and required human review.

- **Trigger:** `should_autofix` requires both `level == "low"` AND `score >= 90` (I tightened this in Part 3; it was previously just `level == "low"`, i.e. any score ≥75).
- **Where implemented:** in `risk_assessor.py`'s `assess_risk()` function, in the auto-fix policy section.
- **Message shown:** "Fix is not safe enough to auto-apply. Human review recommended." (already logged in the REFLECT step of the Agent Trace).

---

## 8) Improvement idea

Risk scoring currently weighs almost entirely on issue count and severity, not on the actual quality of the proposed fix. Two fixes addressing the same issues could get the same risk score even if one fix is minimal and precise and the other is sloppy or overly broad. A low-complexity improvement: have the risk assessor check whether a bare `except:` was replaced with a *named* exception type (like Gemini did in testing) versus a generic `except Exception:`, and give a small score bonus for more targeted, specific fixes. This would make risk assessment more sensitive to how well a fix actually addresses the problem, not just how many problems were flagged.

---

## 9) Version 2: Learning Mode and Developer Mode

BugHound was extended from a code fixer into a debugging tutor with a safer repair path. Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**What changed**
- **Learning Mode (default):** explains issues before any change, gives 5 progressive hint levels (the solution only on explicit request), asks questions, lets the learner predict test results, and evaluates the learner's own fix.
- **Developer Mode:** targeted line-level patches applied by BugHound's own code, sandboxed generated tests, a confidence score kept separate from risk, approve/reject, and SQLite history with rollback.
- **Offline mode:** 7 new rules built on Python's `ast` module (possible division by zero, mutable defaults, `== None`, unreachable code, swallowed exceptions, shadowed built-ins, files opened without `with`) plus a syntax check, each with explanations, hints and questions.

**Bugs fixed along the way**
- Gemini errors were swallowed by the client, so the "API failed" warning never appeared. The client now raises, and the agent logs and falls back.
- Offline mode passed a MockClient, so the agent took the AI path and returned a placeholder instead of the real heuristic fix (the risk score of 0 in section 3). Offline mode now uses no client.
- Issues had no line numbers; every issue now has a validated line and evidence.

**Reliability rules added**
- Every AI response is validated against a schema before use; bad output falls back cleanly.
- AI-generated tests are data, never code. User code runs in a separate, resource-limited process.
- Confidence is a documented point formula with reasons, capped at 99, and never decides auto-fixing.
- Auto-fix keeps the original policy (low risk, score 90+) and is additionally blocked when any test fails.

**Known limitations**
- The subprocess sandbox is not a full security boundary, especially on Windows.
- Offline answer feedback uses a concept checklist, so unusual but correct wording can be missed.
- Offline tests check behavior (same as original, no crash on the bug input), not the intended correct value.
- Some issues (TODOs, unreachable code, renames) need a human decision, so no automatic patch is offered for them.
