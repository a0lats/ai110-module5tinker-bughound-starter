"""
The extended BugHound pipeline:

  PLAN -> ANALYZE -> EXPLAIN -> GUIDE (Learning) / PROPOSE (Developer)
       -> TEST -> REFLECT -> HISTORY

This module holds the business logic for both modes. The Streamlit app only
calls these functions and displays the results.

It reuses BugHoundAgent for analysis (offline rules or Gemini, with fallback)
and for full rewrites, and reliability/risk_assessor.py for risk, unchanged.
The original BugHoundAgent.run() still works exactly as before.
"""

from typing import Any, Dict, List, Optional

import json

import confidence
import explainer
import hints
import patcher
import test_generator
from ai_utils import can_call, load_prompt
from attempt_evaluator import evaluate_attempt
from bughound_agent import BugHoundAgent
from history import HistoryStore
from reliability.risk_assessor import assess_risk

LEARNING = "learning"
DEVELOPER = "developer"


class Workflow:
    def __init__(self, client: Any = None, history: Optional[HistoryStore] = None):
        self.client = client
        self.agent = BugHoundAgent(client=client)
        self.history = history
        self.logs: List[Dict[str, str]] = []

    def _log(self, step: str, message: str) -> None:
        self.logs.append({"step": step, "message": message})

    def _offline_issues(self, code: str) -> List[Dict[str, Any]]:
        return BugHoundAgent(client=None).analyze(code)

    def _ai_rewrite(self, code: str, issues: List[Dict[str, Any]]) -> str:
        """Full rewrite from the AI only (no heuristic substitute), used when a structured patch fails."""
        if not can_call(self.client):
            return ""
        user = load_prompt("fixer_user.txt").replace("{{ISSUES}}", json.dumps(issues)).replace("{{CODE}}", code)
        try:
            raw = self.client.complete(system_prompt=load_prompt("fixer_system.txt"), user_prompt=user)
        except Exception:
            return ""
        return self.agent._strip_code_fences(raw or "").strip() + "\n" if (raw or "").strip() else ""

    def analyze_code(self, code: str) -> List[Dict[str, Any]]:
        """Analysis used for re-checks (attempts, patches); same path as the main analysis."""
        return self.agent.analyze(code)

    # ---------- PLAN / ANALYZE / EXPLAIN ----------
    def start(self, code: str, mode: str) -> Dict[str, Any]:
        self.logs = []
        self._log("PLAN", f"Starting a {mode} session ({'Gemini' if self.client else 'offline rules'}).")
        session_id = self.history.create_session(code, mode) if self.history else None
        if session_id:
            self._log("HISTORY", f"Saved the original submission as version 1 of session {session_id}.")

        issues = self.agent.analyze(code)
        self.logs.extend(self.agent.logs)
        self._log("ANALYZE", f"Found {len(issues)} issue(s).")

        rule_issues = self._offline_issues(code) if self.client else issues
        explanations = [explainer.explain_issue(issue, code, self.client) for issue in issues]
        issue_scores = [confidence.issue_confidence(issue, code, rule_issues) for issue in issues]
        self._log("EXPLAIN", f"Explained {len(issues)} issue(s) before changing any code.")

        return {
            "session_id": session_id,
            "code": code,
            "mode": mode,
            "issues": issues,
            "explanations": explanations,
            "issue_confidence": issue_scores,
            "logs": list(self.logs),
        }

    def explain_more(self, issue: Dict[str, Any], code: str) -> Dict[str, str]:
        return explainer.explain_more(issue, code, self.client)

    # ---------- GUIDE (Learning Mode) ----------
    def start_guide(self, issue: Dict[str, Any], code: str) -> Dict[str, Any]:
        self._log("GUIDE", "Started a guided debugging session.")
        return hints.new_session(issue, code, self.client)

    def build_solution(self, issue: Dict[str, Any], code: str) -> Dict[str, Any]:
        """Level 5 only: a targeted patch for one issue, shown when the learner asks."""
        patch = patcher.propose_patch(code, [issue], self.client, self._ai_rewrite)
        return {
            "patched_code": patch["patched_code"],
            "diff": patch["diff"],
            "described": patch["described"],
            "unpatched": patch["unpatched"],
            "source": patch["source"],
        }

    def submit_attempt(self, session: Dict[str, Any], attempt_code: str, session_id: Optional[int] = None) -> Dict[str, Any]:
        result = evaluate_attempt(session["code"], attempt_code, session["issue"], self.analyze_code)
        session["attempts"].append({"code": attempt_code, "status": result["status"]})
        if result["resolved"]:
            session["resolved"] = True
        if self.history and session_id and result["status"] != "unchanged":
            self.history.add_version(
                session_id, "attempt", "user", attempt_code,
                f"Learner attempt: {'resolved the issue' if result['resolved'] else 'not resolved yet'}.",
                issue=session["issue"], confidence=result.get("confidence"),
                tests=(result.get("tests") or {}).get("summary"),
            )
        return result

    # ---------- PROPOSE (Developer Mode) ----------
    def propose(self, code: str, issues: List[Dict[str, Any]], session_id: Optional[int] = None) -> Dict[str, Any]:
        patch = patcher.propose_patch(code, issues, self.client, self._ai_rewrite)
        self._log("PROPOSE", f"Proposed {len(patch['edits'])} targeted edit(s) ({patch['source']}).")
        return patch

    # ---------- TEST / REFLECT ----------
    def generate_tests(self, code: str, issues: List[Dict[str, Any]]) -> Dict[str, Any]:
        return test_generator.generate_tests(code, issues, self.client)

    def validate(self, code: str, issues: List[Dict[str, Any]], patch: Dict[str, Any], tests: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        proposed = patch["patched_code"]
        test_report = test_generator.run_comparison(code, proposed, tests) if tests else None
        risk = assess_risk(original_code=code, fixed_code=proposed if proposed != code else "", issues=issues)
        # Score the fix against the issues this patch set out to fix; issues left for a
        # human decision are reported separately instead of counting against the patch.
        skipped = {u["issue_index"] for u in patch.get("unpatched", [])}
        targets = [issue for index, issue in enumerate(issues) if index not in skipped] or issues
        fix = confidence.fix_confidence(code, proposed, targets, self.analyze_code, test_report, patch.get("flags"))
        if skipped and patch["edits"]:
            fix["reasons"].append(f"{len(skipped)} issue(s) need a human decision and were not part of this patch.")
        rule_issues = self._offline_issues(code) if self.client else issues
        issue_scores = [confidence.issue_confidence(i, code, rule_issues)["score"] for i in issues]
        self._log("TEST", f"Risk {risk['level']} ({risk['score']}); fix confidence {fix['score']}%.")

        failing = bool(test_report and test_report["summary"].get("fail"))
        if not patch["edits"]:
            decision, why = "no_fix", "No automatic patch was produced; see the explanations for what needs a human decision."
        elif failing:
            decision, why = "review", "Some tests fail, so the patch needs human review before it can be applied."
        elif risk["should_autofix"]:
            decision, why = "auto_ok", "Meets the existing auto-fix policy (low risk, score 90+). You can still review it."
        else:
            decision, why = "review", "Does not meet the auto-fix policy, so it needs your approval."
        self._log("REFLECT", why)
        return {
            "risk": risk,
            "fix_confidence": fix,
            "issue_scores": issue_scores,
            "summary": confidence.summarize(issue_scores, fix),
            "tests": test_report,
            "decision": decision,
            "decision_reason": why,
        }

    # ---------- HISTORY ----------
    def record_proposal(self, session_id: int, patch: Dict[str, Any], validation: Dict[str, Any]) -> Dict[str, Any]:
        return self.history.add_version(
            session_id, "ai_patch", "ai", patch["patched_code"],
            f"Proposed patch with {len(patch['edits'])} edit(s) ({patch['source']}).",
            risk=validation["risk"], confidence=validation["fix_confidence"],
            tests=(validation.get("tests") or {}).get("summary"),
        )

    def decide(self, session_id: int, patch: Dict[str, Any], validation: Dict[str, Any], approve: bool, reason: str = "") -> Dict[str, Any]:
        kind = "applied" if approve else "rejected"
        description = ("Approved and applied the proposed patch." if approve else "Rejected the proposed patch.")
        self._log("HISTORY", description)
        return self.history.add_version(
            session_id, kind, "ai" if approve else "user", patch["patched_code"], description,
            risk=validation["risk"], confidence=validation["fix_confidence"],
            tests=(validation.get("tests") or {}).get("summary"),
            decision_reason=reason or validation["decision_reason"],
        )
