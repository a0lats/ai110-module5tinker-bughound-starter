"""
HISTORY stage: version history and rollback, stored in SQLite (built into Python).

Rules enforced here:
- every meaningful code state becomes a new row; rows are never updated or deleted
- the original submission is always version 1 of its session and is never overwritten
- restoring a version creates a NEW "restored" version; nothing is lost

Kinds of version:
  original   the code first submitted
  attempt    the learner/developer's own edited code
  ai_patch   a patch proposed by BugHound (not applied)
  applied    a patch that was approved and applied
  rejected   a proposed patch that was rejected (kept for the record)
  restored   an earlier version brought back
"""

import difflib
import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DEFAULT_DB = os.environ.get(
    "BUGHOUND_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bughound_history.db")
)
KINDS = ("original", "attempt", "ai_patch", "applied", "rejected", "restored")
CURRENT_KINDS = ("original", "attempt", "applied", "restored")  # states that can be "the current code"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    number INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    author TEXT NOT NULL,
    code TEXT NOT NULL,
    description TEXT NOT NULL,
    issue TEXT,
    risk TEXT,
    confidence TEXT,
    tests TEXT,
    decision_reason TEXT,
    parent_number INTEGER
);
CREATE INDEX IF NOT EXISTS idx_versions_session ON versions(session_id, number);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _dump(value: Any) -> Optional[str]:
    return None if value is None else json.dumps(value, default=str)


def _load(value: Optional[str]) -> Any:
    return None if value is None else json.loads(value)


class HistoryStore:
    def __init__(self, path: str = ""):
        path = path or os.environ.get("BUGHOUND_DB") or DEFAULT_DB
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(path), exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # ---------- sessions ----------
    def create_session(self, code: str, mode: str, title: str = "") -> int:
        title = title or (code.strip().splitlines()[0][:60] if code.strip() else "Untitled")
        cur = self._conn.execute("INSERT INTO sessions (created_at, mode, title) VALUES (?, ?, ?)", (_now(), mode, title))
        session_id = int(cur.lastrowid)
        self._insert(session_id, "original", "user", code, "Original submission.")
        return session_id

    def list_sessions(self, limit: int = 20) -> List[Dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ---------- versions ----------
    def _insert(self, session_id: int, kind: str, author: str, code: str, description: str, **extra: Any) -> Dict[str, Any]:
        if kind not in KINDS:
            raise ValueError(f"Unknown version kind: {kind}")
        if author not in ("user", "ai", "system"):
            raise ValueError(f"Unknown author: {author}")
        row = self._conn.execute("SELECT COALESCE(MAX(number), 0) FROM versions WHERE session_id = ?", (session_id,)).fetchone()
        number = int(row[0]) + 1
        self._conn.execute(
            """INSERT INTO versions (session_id, number, created_at, kind, author, code, description,
                                     issue, risk, confidence, tests, decision_reason, parent_number)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id, number, _now(), kind, author, code, description,
                _dump(extra.get("issue")), _dump(extra.get("risk")), _dump(extra.get("confidence")),
                _dump(extra.get("tests")), extra.get("decision_reason"), extra.get("parent_number"),
            ),
        )
        self._conn.commit()
        return self.get_version(session_id, number)

    def add_version(self, session_id: int, kind: str, author: str, code: str, description: str, **extra: Any) -> Dict[str, Any]:
        if kind == "original":
            raise ValueError("The original is created with the session and cannot be added again.")
        if kind == "restored":
            raise ValueError("Use restore() to restore a version.")
        return self._insert(session_id, kind, author, code, description, **extra)

    def get_version(self, session_id: int, number: int) -> Optional[Dict[str, Any]]:
        row = self._conn.execute("SELECT * FROM versions WHERE session_id = ? AND number = ?", (session_id, number)).fetchone()
        if row is None:
            return None
        data = dict(row)
        for key in ("issue", "risk", "confidence", "tests"):
            data[key] = _load(data[key])
        return data

    def list_versions(self, session_id: int) -> List[Dict[str, Any]]:
        rows = self._conn.execute("SELECT number FROM versions WHERE session_id = ? ORDER BY number", (session_id,)).fetchall()
        return [self.get_version(session_id, int(r[0])) for r in rows]

    def current_version(self, session_id: int) -> Dict[str, Any]:
        placeholders = ",".join("?" for _ in CURRENT_KINDS)
        row = self._conn.execute(
            f"SELECT number FROM versions WHERE session_id = ? AND kind IN ({placeholders}) ORDER BY number DESC LIMIT 1",
            (session_id, *CURRENT_KINDS),
        ).fetchone()
        return self.get_version(session_id, int(row[0]))

    def original(self, session_id: int) -> Dict[str, Any]:
        return self.get_version(session_id, 1)

    def restore(self, session_id: int, number: int, reason: str = "") -> Dict[str, Any]:
        target = self.get_version(session_id, number)
        if target is None:
            raise ValueError(f"Version {number} does not exist.")
        description = f"Restored version {number} ({target['kind']})." + (f" {reason}" if reason else "")
        return self._insert(session_id, "restored", "user", target["code"], description, parent_number=number,
                            decision_reason=reason or None)

    def compare(self, session_id: int, a: int, b: int) -> str:
        va, vb = self.get_version(session_id, a), self.get_version(session_id, b)
        if va is None or vb is None:
            raise ValueError("Both versions must exist.")
        return "\n".join(difflib.unified_diff(
            va["code"].splitlines(), vb["code"].splitlines(),
            fromfile=f"v{a} ({va['kind']})", tofile=f"v{b} ({vb['kind']})", lineterm="",
        ))
