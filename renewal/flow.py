import json
import os
import re
from datetime import date
from pathlib import Path

from langfuse import get_client, observe

from brain import config

from renewal import reply as rp
from renewal import scan, store
from renewal.ports import Message
from server import tools

CHANNELS = ("slack", "email", "whatsapp")


def channel() -> str:   # the approver's configured channel; RENEWAL_CHANNEL, default slack
    c = os.environ.get("RENEWAL_CHANNEL", "slack")
    if c not in CHANNELS:
        raise ValueError(f"RENEWAL_CHANNEL must be one of {CHANNELS}, got {c!r}")
    return c


RESOLVED = ("approved", "cleared", "closed")
REQUESTS = "access_requests WHERE system_id = ? AND status = 'blocked' ORDER BY request_id"


def _run(c, run_id):
    r = store.one(c, "SELECT * FROM renewal_runs WHERE run_id = ?", (run_id,))
    return r and r | {"scope": json.loads(r["proposed_scope"])}


def _set(c, run_id, as_of, **kw):
    kw["updated_at"] = as_of
    c.execute(f"UPDATE renewal_runs SET {', '.join(k + ' = ?' for k in kw)} WHERE run_id = ?", (*kw.values(), run_id))
    c.commit()


def _system_id(c, contract_id):
    return c.execute("SELECT system_id FROM contracts WHERE contract_id = ?", (contract_id,)).fetchone()[0]


def _expansion(c, system_id) -> list[dict]:
    return [dict(r) for r in c.execute(
        "SELECT a.* FROM approvals a JOIN access_requests q ON a.request_id = q.request_id WHERE q.system_id = ? "
        "AND a.request_type = 'subscription_expansion' ORDER BY a.approval_id", (system_id,))]


def _run_id(case, as_of) -> str:
    return f"RR-{case['system'].upper()}-{store.day(as_of)[:4]}"


def _decision_request(run, case, inc=None) -> Message:
    s = run["scope"]
    limit = config.Q3_APPROVAL_THRESHOLD
    fin = (f"Increment: USD {inc} a year against the Q3 Finance threshold of USD {limit} on incremental spend: "
           f"{'above it, so Finance approval is required' if inc > limit else 'below it, so the threshold alone does not route this to Finance'}"
           ". An open Finance approval and a required security review still need clearing.\n") if inc is not None else ""
    return Message(
        f"decision-request:{run['run_id']}", run["run_id"], channel(), "decision_request", run["approver_id"],
        f"Decision needed: {case['system']} renewal ({run['contract_id']})",
        f"Recommendation: {run['recommendation']}. {run['rationale']} Uncertainty: {case['uncertainty']}.\n"
        f"{fin}Scope to approve: action {s['action']}, {s['seat_limit']} seats, price ceiling USD {s['max_annual_cost_usd']}, "
        f"term {s['term_start_date']} to {s['term_end_date']}.\n"
        "This is a recommendation, not an authorization: nothing goes to the supplier until you approve and the "
        "security review and the Finance approval are complete.")


@observe(name="renewal.run_schedule")
def run_schedule(db_path, as_of: str, notifier, provider) -> dict:
    db_path = Path(db_path)
    c = store.connect(db_path)
    try:
        cases = scan.scan(c, as_of)
        notifier_msgs = []
        for k in cases:
            rid = None
            if k["recommendation"] == "expand":
                rid = _run_id(k, as_of)
                c.execute("INSERT OR IGNORE INTO renewal_runs (run_id, contract_id, stage, status, recommendation, rationale, "
                          "proposed_scope, approver_id, created_at, updated_at, trace_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (rid, k["contract_id"], "awaiting_internal", "pending", k["recommendation"], k["reason"],
                           store.jl(k["scope"]), k["approver_id"], as_of, as_of, get_client().get_current_trace_id() or ""))
                rid = store.one(c, "SELECT run_id FROM renewal_runs WHERE contract_id = ?", (k["contract_id"],))["run_id"]
            c.execute("INSERT OR REPLACE INTO renewal_cases VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (store.day(as_of), k["contract_id"], k["owner"], k["urgency"], k["notice_deadline"], k["window_opens"],
                       k["end_date"], k["recommendation"], k["reason"], k["next_action"], rid))
            if rid:
                notifier_msgs.append((rid, k))
        c.commit()
        for rid, k in notifier_msgs:   # other in-window cases stay visible in renewal_cases with owner, reason, next action
            run = _run(c, rid)
            notifier.send(_decision_request(run, k, increment(c, run, run["scope"])), as_of)
        # every run wakes on every schedule, in or out of the window: the effective date is after the old term ends
        ids = [r["run_id"] for r in c.execute("SELECT run_id FROM renewal_runs ORDER BY run_id").fetchall()]
        for rid in ids:
            _advance(c, _run(c, rid), as_of, notifier, provider)
            _retry_uncertain(c, _run(c, rid), as_of, provider)
            _apply_if_due(c, db_path, _run(c, rid), as_of, notifier)
        return {"as_of": store.day(as_of), "cases": cases, "runs": ids}
    finally:
        c.close()


def increment(c, run, scope) -> int:
    return scope["max_annual_cost_usd"] - store.one(c, "SELECT annual_cost FROM contracts WHERE contract_id = ?",
                                                    (run["contract_id"],))["annual_cost"]


def _missing(c, run) -> list[str]:
    d = store.one(c, "SELECT * FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
    miss = []
    if not d or d["decision"] != "approved":
        miss.append("approval")
    else:
        s, p = json.loads(d["approved_scope"]), run["scope"]
        sub = store.one(c, "SELECT seat_limit FROM software_subscriptions WHERE contract_id = ?", (run["contract_id"],))
        if not (s.get("action") == "expand" and isinstance(s.get("max_annual_cost_usd"), int) and s["max_annual_cost_usd"] > 0
                and s.get("seat_limit", 0) > sub["seat_limit"]
                and (s.get("term_start_date"), s.get("term_end_date")) == (p["term_start_date"], p["term_end_date"])):
            miss.append("approval_covers_ceiling_and_term")
    k = store.one(c, "SELECT security_review_required FROM contracts WHERE contract_id = ?", (run["contract_id"],))
    if k["security_review_required"] and not store.one(c, "SELECT 1 FROM renewal_clearances WHERE run_id = ? AND kind = 'security'",
                                                       (run["run_id"],)):
        miss.append("security_review")
    exp = _expansion(c, _system_id(c, run["contract_id"]))
    if any(a["status"] not in RESOLVED for a in exp) or (not exp and d and d["approved_scope"] and increment(c, run, json.loads(
            d["approved_scope"])) > config.Q3_APPROVAL_THRESHOLD):   # the Q3 limit applies to the increment, not the total
        miss.append("finance_approval")
    return miss


def compose_email(c, run, scope) -> Message:
    k = store.one(c, "SELECT k.*, v.vendor_name FROM contracts k JOIN vendors v ON k.vendor_id = v.vendor_id "
                     "WHERE contract_id = ?", (run["contract_id"],))
    u = store.one(c, "SELECT * FROM software_subscriptions WHERE contract_id = ?", (run["contract_id"],))
    doc = config.DATASET_ROOT / k["document_path"]
    m = re.search(r"^termination_terms:\s*(.+)$", doc.read_text(encoding="utf-8"), re.M) if doc.exists() else None
    ref = f"<{run['run_id']}@novaops.example>"
    return Message(
        f"provider-email:{run['run_id']}", run["run_id"], "email", "provider_request", f"vendor:{k['vendor_id']}",
        f"Renewal and expansion request: {k['vendor_name']} contract {k['contract_id']}",
        f"Reference: {ref}\n\n"
        f"Contract {k['contract_id']} ({k['contract_name']}) currently allows {u['seat_limit']} seats at USD {u['annual_cost']} "
        f"a year and ends {k['end_date']}; its renewal notice period is {k['renewal_notice_days']} days"
        f"{'; termination terms: ' + m.group(1).strip() if m else ''}.\n\n"
        f"NovaOps asks you to confirm in writing: {scope['seat_limit']} seats, an annual price of at most USD "
        f"{scope['max_annual_cost_usd']}, for the term {scope['term_start_date']} to {scope['term_end_date']}. "
        "Please include your confirmation number and state any condition explicitly.")


def _advance(c, run, as_of, notifier, provider) -> None:
    if run["stage"] != "awaiting_internal":
        return
    d = store.one(c, "SELECT * FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
    if d and d["decision"] == "rejected":
        return _set(c, run["run_id"], as_of, status="needs_human",
                    detail=f"rejected by {d['actor_id']}; the current contract stays as it is. Next: {run['approver_id']}")
    miss = _missing(c, run)
    if miss:
        return _set(c, run["run_id"], as_of, status="pending", detail="waiting for: " + ", ".join(miss))
    status = provider.send(compose_email(c, run, json.loads(d["approved_scope"])), as_of)
    _set(c, run["run_id"], as_of, stage="awaiting_provider_reply", status="pending",
         detail="provider email delivery uncertain: not confirmed sent" if status == "uncertain" else "waiting for the provider reply")


def _retry_uncertain(c, run, as_of, provider) -> None:
    """An unconfirmed supplier email is re-sent on the next schedule; it becomes 'sent' only when a retry is confirmed."""
    if run["stage"] != "awaiting_provider_reply":
        return
    row = store.one(c, "SELECT delivery_status FROM renewal_outbox WHERE dedupe_key = ?", (f"provider-email:{run['run_id']}",))
    if row and row["delivery_status"] == "uncertain":
        d = store.one(c, "SELECT approved_scope FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
        if provider.send(compose_email(c, run, json.loads(d["approved_scope"])), as_of) == "sent":
            _set(c, run["run_id"], as_of, detail="waiting for the provider reply")


def _event_effect(c, db_path, run, ev, as_of):
    t, actor = ev["event_type"], ev["actor_employee_id"]
    if ev["contract_id"] != run["contract_id"]:
        return "rejected", "event contract does not match the run"
    if t == "internal_approval":
        if actor != run["approver_id"]:
            return "rejected", f"{actor} is not the approver ({run['approver_id']})"
        if ev["decision"] not in ("approved", "rejected") or (ev["decision"] == "approved" and not ev.get("approved_scope")):
            return "rejected", "approval without a decision or approved scope"
        prior = store.one(c, "SELECT decision FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
        if prior:   # a later reject revokes an approval until the supplier email has gone out; nothing else changes a decision
            if not (prior["decision"] == "approved" and ev["decision"] == "rejected" and run["stage"] == "awaiting_internal"):
                return "ignored", "the run already has an internal decision"
            c.execute("DELETE FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
        c.execute("INSERT INTO renewal_decisions VALUES (?,?,?,?,?)", (run["run_id"], ev["decision"], actor,
                  store.jl(ev["approved_scope"]) if ev.get("approved_scope") else None, ev["event_id"]))
    elif t == "finance_clearance":
        a = store.one(c, "SELECT * FROM approvals WHERE approval_id = ?", (ev.get("approval_id"),))
        if (not a or a["approval_id"] not in [x["approval_id"] for x in _expansion(c, _system_id(c, run["contract_id"]))]
                or actor != a["approver_id"] or ev["decision"] != "cleared"):
            return "rejected", "not a clearance of this run's open Finance approval by its approver"
        c.commit()

        def close(w):   # the one write-release function; idempotent per approval
            w.execute("UPDATE approvals SET status = 'cleared' WHERE approval_id = ?", (a["approval_id"],))
            ev_id = store.next_id(w)
            w.execute("INSERT INTO audit_log VALUES (?,?,?,?,?,?,?)", (ev_id, "approval", a["approval_id"], "approval_cleared",
                                                                       actor, as_of, ev["event_id"]))
            return a["approval_id"], {}
        tools.release_write("renewal_finance_clear", f"renewal-clear:{a['approval_id']}", as_of, close, path=db_path)
        c.execute("INSERT OR IGNORE INTO renewal_clearances VALUES (?,?,?,?)", (run["run_id"], "finance", actor, ev["event_id"]))
    elif t == "security_review":
        who = store.one(c, "SELECT e.status, e.department_id FROM employees e WHERE employee_id = ?", (actor,))
        owner = store.one(c, "SELECT owner_department_id FROM contracts WHERE contract_id = ?", (run["contract_id"],))
        if not who or who["status"] != "active" or who["department_id"] != owner["owner_department_id"] or ev["decision"] != "complete":
            return "rejected", "not a completed review by an active employee of the owning department"
        c.execute("INSERT OR IGNORE INTO renewal_clearances VALUES (?,?,?,?)", (run["run_id"], "security", actor, ev["event_id"]))
    else:
        return "rejected", f"unknown event type {t!r}"
    return "applied", ""


@observe(name="renewal.handle_event")
def handle_event(db_path, event: dict, as_of: str, notifier, provider) -> dict:
    db_path = Path(db_path)
    c = store.connect(db_path)
    try:
        done = store.one(c, "SELECT outcome, reason FROM renewal_events WHERE event_id = ?", (event["event_id"],))
        run = _run(c, event.get("renewal_run_id"))
        if done:
            r = {"replayed": True, **done}
        elif not run:   # nothing persisted: the event can be redelivered once the schedule has created the run
            return {"replayed": False, "outcome": "unknown_run", "reason": "no such renewal run yet"}
        else:
            outcome, reason = _event_effect(c, db_path, run, event, as_of)
            c.execute("INSERT INTO renewal_events VALUES (?,?,?,?,?,?,?,?)", (event["event_id"], run["run_id"],
                      event["event_type"], event["actor_employee_id"], outcome, reason, store.jl(event), as_of))
            c.commit()
            r = {"replayed": False, "outcome": outcome, "reason": reason}
        if run:
            _advance(c, _run(c, run["run_id"]), as_of, notifier, provider)
        return r
    finally:
        c.close()


def _human(c, run, as_of, notifier, key, reason, owner_id):
    _set(c, run["run_id"], as_of, status="needs_human", detail=f"{reason}. Next: {owner_id}")
    notifier.send(Message(f"human:{key}", run["run_id"], channel(), "needs_human", owner_id,
                          f"Renewal {run['run_id']} needs a human", f"Reason: {reason}. Nothing was changed."), as_of)


@observe(name="renewal.handle_provider_reply")
def handle_provider_reply(db_path, as_of: str, notifier, provider, fixture_id=None, seed=None, run_id=None) -> dict:
    db_path = Path(db_path)
    c = store.connect(db_path)
    try:
        mail = provider.fetch_reply(fixture_id, seed)
        done = store.one(c, "SELECT verdict, reason, next_owner FROM renewal_replies WHERE message_id = ?", (mail.message_id,))
        if done:
            return {"replayed": True, **done}
        ref = re.fullmatch(r"<(.+)@novaops\.example>", mail.in_reply_to)
        run = next((r for r in (_run(c, run_id), _run(c, ref and ref[1]), _run(c, (store.one(
            c, "SELECT run_id FROM renewal_runs ORDER BY stage = 'awaiting_provider_reply' DESC, run_id") or {}).get("run_id"))) if r), None)
        if not run:
            return {"replayed": False, "verdict": "human", "reason": "no renewal run exists", "next_owner": ""}
        owner = run["approver_id"]
        if mail.in_reply_to != f"<{run['run_id']}@novaops.example>":
            reason, verdict, ext = f"wrong_run: the reply answers {mail.in_reply_to!r}, not {run['run_id']}", "human", {}
        elif run["stage"] != "awaiting_provider_reply":
            reason, verdict, ext = f"wrong_stage: the run is at {run['stage']}", "human", {}
        else:
            d = store.one(c, "SELECT approved_scope FROM renewal_decisions WHERE run_id = ?", (run["run_id"],))
            ext = rp.extract(mail)
            m = rp.match(ext, mail.body, run, json.loads(d["approved_scope"]))
            verdict, reason = m["verdict"], m["reason"]
            if m["owner"] == "finance":
                owner = _expansion(c, _system_id(c, run["contract_id"]))[0]["approver_id"]
        c.execute("INSERT INTO renewal_replies VALUES (?,?,?,?,?,?,?,?)", (mail.message_id, run["run_id"], mail.fixture_id,
                  store.jl(ext), verdict, reason, "" if verdict == "record" else owner, as_of))
        if verdict == "record":
            c.execute("INSERT INTO renewal_agreements VALUES (?,?,?,?,?,?,?,?,?)",
                      (run["run_id"], mail.message_id, ext["confirmation_id"], ext["new_seat_limit"], ext["annual_cost_usd"],
                       ext["term_start_date"], ext["term_end_date"], "confirmed_awaiting_effective_date", as_of))
            c.execute("UPDATE renewal_runs SET stage = 'agreement_recorded', status = 'pending', detail = ?, updated_at = ? "
                      "WHERE run_id = ?", (f"confirmed, awaiting effective date {ext['term_start_date']}", as_of, run["run_id"]))
            c.commit()
        else:
            c.commit()
            _human(c, run, as_of, notifier, mail.message_id, reason, owner)
        return {"replayed": False, "verdict": verdict, "reason": reason, "next_owner": "" if verdict == "record" else owner}
    finally:
        c.close()


def _apply_if_due(c, db_path, run, as_of, notifier) -> None:
    ag = store.one(c, "SELECT * FROM renewal_agreements WHERE run_id = ?", (run["run_id"],))
    if not ag:
        return
    if ag["status"] != "applied" and date.fromisoformat(store.day(as_of)) >= date.fromisoformat(ag["term_start"]):
        c.commit()

        def apply(w):
            sub = w.execute("SELECT subscription_id, seat_limit, active_seats, annual_cost, renewal_date FROM software_subscriptions "
                            "WHERE contract_id = ?", (run["contract_id"],)).fetchone()
            kk = w.execute("SELECT start_date, end_date, annual_cost FROM contracts WHERE contract_id = ?", (run["contract_id"],)).fetchone()
            # active_seats is deliberately not touched: recorded usage is not reset by a renewal
            w.execute("UPDATE software_subscriptions SET seat_limit = ?, annual_cost = ?, renewal_date = ? WHERE subscription_id = ?",
                      (ag["seat_limit"], ag["annual_cost_usd"], ag["term_end"], sub[0]))
            w.execute("UPDATE contracts SET start_date = ?, end_date = ?, annual_cost = ? WHERE contract_id = ?",
                      (ag["term_start"], ag["term_end"], ag["annual_cost_usd"], run["contract_id"]))
            ev = store.next_id(w)
            w.execute("INSERT INTO audit_log VALUES (?,?,?,?,?,?,?)", (ev, "subscription", sub[0], "renewal_applied", None, as_of,
                      f"{run['run_id']}: {ag['confirmation_id']} seat_limit {sub[1]}->{ag['seat_limit']}, "
                      f"annual_cost {sub[3]}->{ag['annual_cost_usd']}, term {ag['term_start']}..{ag['term_end']}"))
            w.execute("INSERT INTO renewal_applied VALUES (?,?,?,?,?,?)", (run["run_id"], sub[0], ev, as_of,
                      store.jl({"seat_limit": sub[1], "annual_cost": sub[3], "renewal_date": sub[4], "contract": list(kk)}),
                      store.jl({"seat_limit": ag["seat_limit"], "annual_cost": ag["annual_cost_usd"], "renewal_date": ag["term_end"]})))
            w.execute("UPDATE renewal_agreements SET status = 'applied' WHERE run_id = ?", (run["run_id"],))
            w.execute("UPDATE renewal_runs SET stage = 'applied', status = 'pending', detail = 'applied; notifying', updated_at = ? "
                      "WHERE run_id = ?", (as_of, run["run_id"]))
            return sub[0], {}
        tools.release_write("renewal_apply", f"renewal-apply:{run['run_id']}", as_of, apply, path=db_path)
    if run["status"] != "completed" and store.one(c, "SELECT 1 FROM renewal_applied WHERE run_id = ?", (run["run_id"],)):
        _notify_blocked(c, run, as_of, notifier)


def _notify_blocked(c, run, as_of, notifier) -> None:
    for r in c.execute(f"SELECT request_id, employee_id FROM {REQUESTS}", (_system_id(c, run["contract_id"]),)).fetchall():
        notifier.send(Message(
            f"notify:{run['run_id']}:{r['request_id']}", run["run_id"], "email", "blocker_changed", r["employee_id"],
            "The capacity limit that blocked your request has changed",
            f"The seat capacity constraint that blocked your request {r['request_id']} has changed. Your request has not been "
            "approved or fulfilled yet; you will be told separately when it is decided."), as_of)
    _set(c, run["run_id"], as_of, stage="applied", status="completed", detail="agreement applied; blocked requesters notified")
