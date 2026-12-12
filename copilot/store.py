"""Persistence (SQLite) – cases, audit trail, IT tickets, reviewer feedback, KB candidates.

SQLite keeps the demo zero-install. Production target: Azure SQL / PostgreSQL with the
same schema, plus immutable audit logging (MAS AI risk guidelines expect traceability of
AI-assisted outputs and human decisions).
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT, updated_at TEXT,
  requester TEXT, channel TEXT, subject TEXT, message TEXT, masked_message TEXT,
  inbound_flags TEXT,
  l1 TEXT, l2 TEXT, l3 TEXT, boundary TEXT, risk TEXT, team TEXT,
  confidence REAL, method TEXT,
  status TEXT,
  snapshot_json TEXT, identity_verified TEXT,
  draft_text TEXT, draft_mode TEXT, draft_latency_ms INTEGER, sources_json TEXT,
  findings_json TEXT, prompt_version TEXT, model TEXT,
  final_text TEXT, drafter TEXT, reviewer TEXT, outcome TEXT, reject_reason TEXT,
  ticket_number TEXT, approved_at TEXT,
  intent TEXT, override_intent TEXT, risk_tier TEXT, atomic_json TEXT,
  mail_message_id TEXT, mail_conversation_id TEXT, mail_item_id TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, ts TEXT, actor TEXT, action TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS tickets (
  number TEXT PRIMARY KEY, case_id INTEGER, created_at TEXT, priority TEXT, state TEXT, payload_json TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, ts TEXT, reviewer TEXT, outcome TEXT,
  reason_code TEXT, comment TEXT, corrected_l3 TEXT, edit_ratio REAL
);
CREATE TABLE IF NOT EXISTS kb_candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, ts TEXT, l3 TEXT, requester TEXT,
  question TEXT, answer TEXT, proposed_by TEXT, status TEXT, reviewed_by TEXT, reviewed_at TEXT, note TEXT
);
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(cases)")}
        for col in ("intent", "override_intent", "risk_tier", "atomic_json",   # migrate older demo DBs
                    "mail_message_id", "mail_conversation_id", "mail_item_id"):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE cases ADD COLUMN {col} TEXT")
        self.conn.commit()

    # ------------------------------------------------------------------ generic
    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    def query(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def log(self, case_id: int | None, actor: str, action: str, detail: dict | str = "") -> None:
        if not isinstance(detail, str):
            detail = json.dumps(detail, ensure_ascii=False, default=str)
        self._exec("INSERT INTO events(case_id, ts, actor, action, detail) VALUES (?,?,?,?,?)",
                   (case_id, now(), actor, action, detail))

    # ------------------------------------------------------------------ cases
    def create_case(self, **fields) -> int:
        fields.setdefault("created_at", now())
        fields["updated_at"] = fields["created_at"]
        cols = ", ".join(fields)
        q = ", ".join("?" for _ in fields)
        return self._exec(f"INSERT INTO cases({cols}) VALUES ({q})", tuple(fields.values())).lastrowid

    def update_case(self, case_id: int, **fields) -> None:
        fields["updated_at"] = now()
        sets = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE cases SET {sets} WHERE id=?", (*fields.values(), case_id))

    def get_case(self, case_id: int) -> dict | None:
        rows = self.query("SELECT * FROM cases WHERE id=?", (case_id,))
        return rows[0] if rows else None

    # ------------------------------------------------------------------ mail linkage (Outlook add-in)
    def case_for_message(self, internet_message_id: str) -> dict | None:
        """The case already opened for this email, if any (internetMessageId is globally unique)."""
        rows = self.query("SELECT * FROM cases WHERE mail_message_id=? ORDER BY id LIMIT 1", (internet_message_id,))
        return rows[0] if rows else None

    def cases_in_conversation(self, conversation_id: str, exclude: int | None = None) -> list[dict]:
        """Earlier cases in the same email thread, newest first."""
        return self.query("SELECT id, l3, status, created_at FROM cases WHERE mail_conversation_id=? AND id<>? "
                          "ORDER BY id DESC", (conversation_id, exclude or -1))

    def cases(self, status: str | None = None, limit: int = 500) -> list[dict]:
        if status:
            return self.query("SELECT * FROM cases WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit))
        return self.query("SELECT * FROM cases ORDER BY id DESC LIMIT ?", (limit,))

    def events(self, case_id: int) -> list[dict]:
        return self.query("SELECT * FROM events WHERE case_id=? ORDER BY id", (case_id,))

    # ------------------------------------------------------------------ tickets
    def next_ticket_seq(self) -> int:
        n = self.query("SELECT COUNT(*) AS n FROM tickets")[0]["n"]
        return 12000 + n + 1

    def add_ticket(self, payload: dict) -> None:
        self._exec("INSERT INTO tickets(number, case_id, created_at, priority, state, payload_json) "
                   "VALUES (?,?,?,?,?,?)", (payload["number"], payload["u_source_case"], payload["opened_at"],
                                            payload["priority"], payload["state"], json.dumps(payload)))

    def tickets(self) -> list[dict]:
        return self.query("SELECT * FROM tickets ORDER BY created_at DESC")

    def set_ticket_state(self, number: str, state: str) -> None:
        self._exec("UPDATE tickets SET state=? WHERE number=?", (state, number))

    # ------------------------------------------------------------------ feedback & KB candidates
    def add_feedback(self, **f) -> None:
        f["ts"] = now()
        self._exec(f"INSERT INTO feedback({', '.join(f)}) VALUES ({', '.join('?' for _ in f)})",
                   tuple(f.values()))

    def add_kb_candidate(self, **f) -> int:
        f["ts"], f["status"] = now(), "PENDING"
        return self._exec(f"INSERT INTO kb_candidates({', '.join(f)}) VALUES ({', '.join('?' for _ in f)})",
                          tuple(f.values())).lastrowid

    def kb_candidates(self, status: str | None = None) -> list[dict]:
        if status:
            return self.query("SELECT * FROM kb_candidates WHERE status=? ORDER BY id DESC", (status,))
        return self.query("SELECT * FROM kb_candidates ORDER BY id DESC")

    def review_kb_candidate(self, cid: int, status: str, reviewer: str, note: str = "") -> None:
        self._exec("UPDATE kb_candidates SET status=?, reviewed_by=?, reviewed_at=?, note=? WHERE id=?",
                   (status, reviewer, now(), note, cid))
