import hashlib
import hmac
import os
import re
import sqlite3

DDL = """CREATE TABLE IF NOT EXISTS consents (
  message_id TEXT PRIMARY KEY, caller_id TEXT NOT NULL, employee_id TEXT NOT NULL, system TEXT NOT NULL,
  draft_hash TEXT NOT NULL, created_at TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0)"""

_CUT = re.compile(r"^\s*(-{2,}\s*(forwarded|copied|original)|from:|on .{0,80} wrote:|sent from|"
                  r"old template|confidential)", re.I)
_YES = re.compile(r"go ahead\b(?!\s+of\b)(?!\s+(?:and\s+)?(?:tell|explain|draft|show|summari[sz]e|list|check|look|write|give|find|read|describe)\b)|file it|i'?m saying so|i am saying so|you may file|"
                  r"file (?:the |her |his |\w+'?s? ).{0,40}request", re.I)
_NO = re.compile(r"\b(unless|until|till|if|when|once|after|before|wait|hold|not|don'?t|dont|never|later|text only|only)\b", re.I)
_NT = re.compile(r"n't\b", re.I)


def _plain(text: str) -> str:
    return text.replace("\u2019", "'").replace("\u2018", "'")


def consent_token(caller_id: str, employee_id: str, system: str, message_id: str, draft: str) -> str:
    key = os.environ.get("CONSENT_SECRET", "")
    if not key:
        raise RuntimeError("CONSENT_SECRET is not set: consent cannot be recorded (fail closed)")
    msg = "\x1f".join([caller_id, employee_id, system.lower(), message_id, hashlib.sha256(draft.encode()).hexdigest()])
    return hmac.new(key.encode(), msg.encode(), hashlib.sha256).hexdigest()


def check_consent_token(token: str, *args) -> None:
    if not token or not hmac.compare_digest(token, consent_token(*args)):
        raise PermissionError("consent token missing or invalid: only the application can record consent")


def top_level(message: str) -> str:
    keep = []
    for line in message.splitlines():
        if _CUT.match(line):
            break
        if not line.lstrip().startswith(">"):
            keep.append(line)
    return "\n".join(keep)


def without_quotes(message: str) -> str:
    return "\n".join(l for l in message.splitlines() if not l.lstrip().startswith(">"))


def consent_from_message(message: str) -> bool:
    for s in re.findall(r"[^.!?\n]+[.!?]*", _plain(top_level(message))):
        if s.rstrip().endswith("?"):
            continue
        if (_YES.search(s) and not _NO.search(s)
                and not any(_YES.search(c) and _NT.search(c) for c in re.split(r"[,;:]", s))):
            return True
    return False


_BLOCK = re.compile(r"(do not|don'?t|dont|never|not)\b.{0,30}\b(file|create|submit|execute)|\bno filing\b|until i (say|write|tell)", re.I)


_SELF = re.compile(r"\b(i need|i want|i'?d like|i require|please (?:get|request|give|set)|can you (?:get|request|give|set)|"
                   r"need[^.]{0,30} access)\b", re.I)


def self_request(message: str) -> bool:
    return bool(_SELF.search(top_level(message)))


def blocks_filing(constraints) -> bool:
    return any(_BLOCK.search(_plain(c)) for c in constraints or [])


def insert_consent(c, message_id: str, caller_id: str, employee_id: str, system: str, draft: str, as_of: str) -> None:
    c.execute(DDL)
    c.execute("INSERT OR IGNORE INTO consents VALUES (?,?,?,?,?,?,0)",
              (message_id, caller_id, employee_id, system.lower(), hashlib.sha256(draft.encode()).hexdigest(), as_of))


def record_consent(path, message_id: str, caller_id: str, employee_id: str, system: str,
                   draft: str, as_of: str) -> None:
    c = sqlite3.connect(path)
    try:
        insert_consent(c, message_id, caller_id, employee_id, system, draft, as_of)
        c.commit()
    finally:
        c.close()


def check_consent(c, consent_id: str, caller_id: str, employee_id: str, system: str, draft: str | None = None) -> None:
    r = c.execute("SELECT caller_id, employee_id, system, draft_hash, consumed FROM consents WHERE message_id = ?",
                  (consent_id,)).fetchone()
    if r is None or (r[0], r[1], r[2]) != (caller_id, employee_id, system.lower()):
        raise PermissionError("no recorded consent for this caller, employee and system")
    if r[4]:
        raise PermissionError("this consent was already used: a new go-ahead is needed")
    if draft is not None and hashlib.sha256(draft.encode()).hexdigest() != r[3]:
        raise PermissionError("this consent was given for a different draft")


def approvals_recorded(c, request_id: str) -> tuple[bool, list]:
    rows = [tuple(r) for r in c.execute("SELECT approval_id, status FROM approvals WHERE request_id = ? "
                                        "ORDER BY approval_id", (request_id,)).fetchall()]
    return bool(rows) and all(st == "approved" for _, st in rows), rows
