"""Persistence contract. Renewal runs on its own DB file (seeded copy of the NovaOps world plus these tables),
so Maya/Webex data is never touched. Persisted rows, not in-memory messages, are the test oracle."""
import json
from pathlib import Path

from server import db

DDL = """
CREATE TABLE IF NOT EXISTS renewal_runs (
  run_id TEXT PRIMARY KEY, contract_id TEXT NOT NULL UNIQUE, stage TEXT NOT NULL, status TEXT NOT NULL,
  recommendation TEXT NOT NULL, rationale TEXT NOT NULL, proposed_scope TEXT NOT NULL, approver_id TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL, trace_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS renewal_cases (
  as_of TEXT NOT NULL, contract_id TEXT NOT NULL, owner TEXT NOT NULL, urgency TEXT NOT NULL, notice_deadline TEXT NOT NULL,
  window_opens TEXT NOT NULL, end_date TEXT NOT NULL, recommendation TEXT NOT NULL, reason TEXT NOT NULL,
  next_action TEXT NOT NULL, run_id TEXT, PRIMARY KEY (as_of, contract_id));
CREATE TABLE IF NOT EXISTS renewal_events (
  event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, event_type TEXT NOT NULL, actor_id TEXT NOT NULL,
  outcome TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', payload TEXT NOT NULL, processed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewal_decisions (
  run_id TEXT PRIMARY KEY, decision TEXT NOT NULL, actor_id TEXT NOT NULL, approved_scope TEXT, event_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewal_clearances (
  run_id TEXT NOT NULL, kind TEXT NOT NULL, actor_id TEXT NOT NULL, event_id TEXT NOT NULL, PRIMARY KEY (run_id, kind));
CREATE TABLE IF NOT EXISTS renewal_replies (
  message_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, fixture_id TEXT NOT NULL, extraction TEXT NOT NULL,
  verdict TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', next_owner TEXT NOT NULL DEFAULT '', received_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewal_agreements (
  run_id TEXT PRIMARY KEY, reply_message_id TEXT NOT NULL, confirmation_id TEXT NOT NULL, seat_limit INTEGER NOT NULL,
  annual_cost_usd INTEGER NOT NULL, term_start TEXT NOT NULL, term_end TEXT NOT NULL, status TEXT NOT NULL,
  recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewal_outbox (
  msg_id INTEGER PRIMARY KEY AUTOINCREMENT, dedupe_key TEXT NOT NULL UNIQUE, run_id TEXT NOT NULL, port TEXT NOT NULL,
  channel TEXT NOT NULL, kind TEXT NOT NULL, recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  delivery_status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS renewal_applied (
  run_id TEXT PRIMARY KEY, subscription_id TEXT NOT NULL, audit_event_id TEXT NOT NULL, as_of TEXT NOT NULL,
  before TEXT NOT NULL, after TEXT NOT NULL);
"""


def connect(path):
    """Open (creating and seeding if absent) the renewal DB at `path` and make sure the renewal tables exist."""
    c = db.conn(Path(path))
    c.executescript(DDL)
    c.commit()
    return c


def day(as_of: str) -> str:
    return as_of[:10]


def one(c, sql, args=()):
    r = c.execute(sql, args).fetchone()
    return dict(r) if r else None


def jl(x):
    return json.dumps(x, sort_keys=True)


def next_id(c, prefix="EV") -> str:
    n = c.execute("SELECT COALESCE(MAX(CAST(SUBSTR(event_id, ?) AS INTEGER)), 0) + 1 FROM audit_log WHERE event_id LIKE ?",
                  (len(prefix) + 1, prefix + "%")).fetchone()[0]
    return f"{prefix}{n:03d}"


def outbox_put(c, port, m, status, as_of) -> bool:
    """Append once per dedupe_key. Returns True when a row was added (False = replay)."""
    cur = c.execute("INSERT OR IGNORE INTO renewal_outbox (dedupe_key, run_id, port, channel, kind, recipient, subject, body, "
                    "delivery_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (m.dedupe_key, m.run_id, port, m.channel, m.kind, m.recipient, m.subject, m.body, status, as_of))
    c.commit()
    return cur.rowcount == 1
