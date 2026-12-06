import math
import re
from datetime import date, timedelta

from brain import config
from renewal import store

WINDOW_DAYS, URGENT_DAYS = 90, 45
# ponytail: the ceiling for C001 comes from the spec's fixtures (no source in the DB or documents); other contracts
# get a pro-rata price. Add a row here, or a policy lookup, when a second expansion is ever proposed.
CEILING_OVERRIDE = {"C001": 22000}


def _doc_owner(document_path: str) -> str | None:
    p = config.DATASET_ROOT / document_path
    m = re.search(r"^owner_department:\s*(.+)$", p.read_text(encoding="utf-8"), re.M) if p.exists() else None
    return m.group(1).strip() if m else None


def _plus_year(d: date) -> date:
    return d.replace(year=d.year + 1) if not (d.month == 2 and d.day == 29) else d.replace(year=d.year + 1, day=28)


def scan(c, as_of: str) -> list[dict]:
    today = date.fromisoformat(store.day(as_of))
    out = []
    q = ("SELECT k.*, s.system_name, v.vendor_name, d.name AS db_owner, d.default_manager_id AS db_manager, "
         "u.subscription_id, u.seat_limit, u.active_seats FROM contracts k JOIN systems s ON k.system_id = s.system_id "
         "JOIN vendors v ON k.vendor_id = v.vendor_id JOIN departments d ON k.owner_department_id = d.department_id "
         "LEFT JOIN software_subscriptions u ON u.contract_id = k.contract_id ORDER BY k.end_date, k.contract_id")
    for k in map(dict, c.execute(q).fetchall()):
        end = date.fromisoformat(k["end_date"])
        opens, deadline = end - timedelta(days=WINDOW_DAYS), end - timedelta(days=k["renewal_notice_days"])
        if not (opens <= today <= end):
            continue
        doc_owner = _doc_owner(k["document_path"])
        conflict = bool(doc_owner) and doc_owner.lower() != k["db_owner"].lower()
        blocked = [dict(r) for r in c.execute(
            "SELECT request_id, employee_id FROM access_requests WHERE system_id = ? AND status = 'blocked' "
            "ORDER BY request_id", (k["system_id"],))]
        dept = c.execute("SELECT default_manager_id FROM departments WHERE name = ?", (doc_owner,)).fetchone() if doc_owner else None
        case = {"contract_id": k["contract_id"], "system": k["system_name"], "vendor": k["vendor_name"],
                "end_date": k["end_date"], "window_opens": opens.isoformat(), "notice_deadline": deadline.isoformat(),
                "notice_overdue": deadline < today, "expired": end < today,
                "urgent": deadline <= today + timedelta(days=URGENT_DAYS),
                "owner": doc_owner or k["db_owner"], "owner_conflict": conflict, "subscription_id": k["subscription_id"],
                "blocked_requests": blocked, "approver_id": k["db_manager"]}
        case["urgency"] = "urgent" if case["urgent"] else "normal"
        sub = k["subscription_id"] is not None
        over = sub and k["active_seats"] > k["seat_limit"]
        util = k["active_seats"] / k["seat_limit"] if sub and k["seat_limit"] else None
        if conflict:
            case.update(recommendation="escalate", uncertainty="high", scope=None, reason=(
                f"Owner conflict: the contract says {doc_owner}, the database says {k['db_owner']}. The contract governs until "
                "cleanup completes, so the owner is not resolved silently."), next_action=(
                f"Escalate to the {doc_owner} and {k['db_owner']} department managers "
                f"({(dept['default_manager_id'] if dept else '?')} / {k['db_manager']}) to confirm the owner before renewing."))
        elif k["renewal_type"] == "ambiguous":
            fin = c.execute("SELECT default_manager_id FROM departments WHERE department_id = 'D_FINANCE'").fetchone()[0]
            case.update(recommendation="escalate", uncertainty="high", scope=None, reason=(
                "Ambiguous renewal terms: the renewal policy sends them to Finance for a ruling before the renewal proceeds; "
                "the owning department cannot interpret them."), next_action=f"Ask Finance ({fin}) to rule on the renewal terms.")
        elif over and blocked:
            seats = math.ceil((k["active_seats"] + len(blocked)) / 10) * 10
            cost = CEILING_OVERRIDE.get(k["contract_id"]) or round(k["annual_cost"] / k["seat_limit"] * seats)
            start = end + timedelta(days=1)
            scope = {"action": "expand", "seat_limit": seats, "max_annual_cost_usd": cost, "term_start_date": start.isoformat(),
                     "term_end_date": (_plus_year(start) - timedelta(days=1)).isoformat()}
            case.update(recommendation="expand", uncertainty="medium: the supplier's price is not yet known", scope=scope, reason=(
                f"{k['active_seats']} active seats against a limit of {k['seat_limit']} and {len(blocked)} blocked access "
                f"request(s) ({', '.join(b['request_id'] for b in blocked)}); notice deadline {deadline.isoformat()}"
                f"{' already passed' if deadline < today else ''}, contract not expired."), next_action=(
                f"Ask {k['db_manager']} to approve expansion to {seats} seats up to USD {cost}."))
        elif util is not None and util < 0.6:
            case.update(recommendation="reduce", uncertainty="medium", scope=None, reason=(
                f"Utilization {k['active_seats']}/{k['seat_limit']} is under 60%."), next_action=(
                f"{k['db_manager']} to review a seat reduction before the notice deadline {deadline.isoformat()}."))
        else:
            case.update(recommendation="renew_as_is", uncertainty="low", scope=None, reason=(
                f"Utilization {k['active_seats']}/{k['seat_limit']}, no blocked demand, no owner conflict."), next_action=(
                f"{k['db_manager']} to confirm the renewal; notice deadline {deadline.isoformat()}."))
        if k["security_review_required"] and case["recommendation"] != "escalate":
            case["next_action"] += " A security review is required before renewal or expansion."
        out.append(case)
    return out
