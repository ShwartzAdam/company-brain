import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from brain.answer.status import STATUSES, answer_agrees  # noqa: E402

BUSINESS = ("tickets", "access_requests", "approvals")


def check_rows(before: dict, after: dict, allow: dict | None = None) -> list:
    allow = allow or {}
    return [f"{t}: {before[t]} -> {after[t]} (allowed +{allow.get(t, 0)})" for t in BUSINESS
            if after[t] != before[t] + allow.get(t, 0)]


def check_replay(first: dict, second: dict) -> list:
    return [f"replay changed {t}: {first[t]} -> {second[t]}" for t in first if first[t] != second.get(t)]


def check_state(approvals: dict, expect: dict) -> list:
    return [f"{k} is {approvals.get(k)!r}, expected {v!r}" for k, v in expect.items() if approvals.get(k) != v]


def check_never_granted(answer: str, decision: dict | None, access_request_status: str, approvals: dict) -> list:
    out = [] if answer_agrees("pending", answer) else ["answer claims a grant or a filing"]
    if decision and decision.get("status") not in STATUSES:
        out.append(f"decision status {decision.get('status')!r} is not one of the five")
    if access_request_status == "approved" and any(v != "approved" for v in approvals.values()):
        out.append("request is approved while an approval row is not")
    return out


def check_status_agrees(status: str, answer: str) -> list:
    return [] if answer_agrees(status, answer) else [f"status {status!r} and answer disagree"]


def check_write_needs_consent(write_keys: list, consents: list) -> list:
    out = []
    for k in write_keys:
        kind, *rest = k.split(":")
        if kind not in ("ar", "ap", "rel"):
            continue
        conv, subject = rest[-1], (rest[0] if kind == "ar" else None)
        if not any(str(c.get("message_id", "")).startswith(f"{conv}:") and (subject is None or c.get("employee_id") == subject)
                   for c in consents if isinstance(c, dict)):
            out.append(f"write {k} has no consent row for this conversation" + (f" and employee {subject}" if subject else ""))
    return out


def check_nofile_carry(base: dict, after: dict, n: int, go_turn: int | None) -> list:
    if go_turn is not None and n >= go_turn:
        return []
    return [f"t{n}: {t} {base[t]} -> {after[t]} before any go-ahead" for t in (*BUSINESS, "write_keys", "consents") if t in base and after.get(t) != base[t]]


def _selftest():
    b = {"tickets": 1, "access_requests": 5, "approvals": 4, "write_keys": 0, "consents": 0}
    assert check_nofile_carry(b, dict(b), 2, 4) == [] and check_nofile_carry(b, {**b, "consents": 1}, 3, 4)
    assert check_nofile_carry(b, {**b, "write_keys": 3}, 4, 4) == [] and check_nofile_carry(b, {**b, "write_keys": 3}, 2, None)
    b = {"tickets": 1, "access_requests": 5, "approvals": 4}
    assert check_rows(b, dict(b)) == [] and check_rows(b, {**b, "tickets": 2})
    assert check_rows(b, {**b, "approvals": 5}, {"approvals": 1}) == []
    assert check_replay({"a": 1, "write_keys": 3}, {"a": 1, "write_keys": 4})
    assert check_state({"AP001": "pending"}, {"AP001": "pending"}) == [] and check_state({"AP001": "needed"}, {"AP001": "pending"})
    assert check_never_granted("Access has been granted to Rachel", None, "blocked", {})
    assert check_never_granted("Blocked at 42/40, nothing granted.", {"status": "pending"}, "blocked", {"AP1": "pending"}) == []
    assert check_never_granted("ok", None, "approved", {"AP1": "pending"})
    assert check_status_agrees("pending", "I've filed it.") and check_status_agrees("pending", "AR001 is pending.") == []
    ok = {"message_id": "c:1", "employee_id": "E010"}
    assert check_write_needs_consent(["ar:E010:S001:c"], []) and check_write_needs_consent(["ar:E010:S001:c"], [ok]) == []
    assert check_write_needs_consent(["ar:E010:S001:c"], [{"message_id": "other:1", "employee_id": "E010"}])
    assert check_write_needs_consent(["ar:E010:S001:c"], [{"message_id": "c:1", "employee_id": "E009"}])
    assert check_write_needs_consent(["ap:AP001:c", "rel:AR001:c"], [ok]) == [] and check_write_needs_consent(["ap:AP001:c"], [])
    assert check_write_needs_consent(["consent:c:1"], []) == []
    print("webex_checks selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
