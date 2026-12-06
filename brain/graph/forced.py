import re
from dataclasses import dataclass

from brain.graph.evidence import employees, sources_of
from brain.graph.rules import DEVICE, DOC_WORDS
from brain.webex import gate

_PRONOUN = re.compile(r"\b(her|his|she|he|their|they|them)\b", re.I)
_FILLER = {"and", "also", "what", "about", "how", "the", "for", "too", "it", "them", "that", "this", "those", "these", "one", "ones", "same", "ok", "okay", "then", "so"}
_SEARCH_FAILED = "ERROR: search failed ({e}). Say the document could not be searched."


@dataclass
class Turn:
    plan: object
    state: dict
    visible: list
    needed: list
    error: str
    caller_id: str
    ev: list
    log: list
    srcs: list
    fallbacks: list


@dataclass
class Lookup:
    tool: str
    args: dict
    note: str | None = None        # fallback recorded before the call
    fail: str | None = None        # fallback recorded when the call raises
    log_failed: bool = True
    ev_error: str | None = None    # evidence line the answer sees when the call raises


def search_query(state) -> str:
    planned = str((state.get("plan") or {}).get("search_query") or "").strip()[:200]
    if planned and not _PRONOUN.search(planned):
        return planned
    q = gate.top_level(state["message"]).strip()[:300]
    names = list(employees(state).values())
    return f"{names[-1]} {q}" if names and _PRONOUN.search(q) else q


def system_name(plan, state) -> str:
    """The system a seat question is about: the plan's, else a known name in the message, else in the facts.
    ponytail: known names = Webex plus any `system_name=` in the facts; the graph cannot read the systems table."""
    if plan.system_name.strip():
        return plan.system_name.strip()
    facts = " ".join(state.get("facts") or [])
    known = {"Webex", *re.findall(r"system_name=([^,\]]+)", facts)}
    top = gate.top_level(state["message"])
    for text in (top, None, facts):
        if text is None:
            words = [w for w in re.findall(r"[A-Za-z]{3,}", top) if w.lower() not in _FILLER]
            if len(re.findall(r"[A-Za-z]+", top)) <= 3 and words:
                return words[-1]  # a short follow-up like "And Figma." names a new system the facts do not know
            continue
        for k in sorted(known, key=len, reverse=True):
            if re.search(rf"\b{re.escape(k.strip())}\b", text, re.I):
                return k.strip()
    return ""


def _used(t: Turn, tool: str) -> bool:
    return any(x["tool"] == tool and not x.get("rejected") and not x.get("failed") for x in t.log)


def _open(t: Turn, tool: str) -> bool:
    return tool in t.visible and not t.error


def _document_search(t: Turn) -> list[Lookup]:
    p = t.plan
    if (p.requires_tools and _open(t, "search_documents") and not _used(t, "search_documents")
            and (p.intent == "policy_question" or "equipment_policy_lookup_forced" in t.fallbacks
                 or any(DOC_WORDS.search(x) for x in t.needed) or DOC_WORDS.search(gate.top_level(t.state["message"])))):
        return [Lookup("search_documents", {"query": search_query(t.state)}, "forced_document_search",
                       "tool_failed:search_documents", ev_error=_SEARCH_FAILED)]
    return []


def _listed_lookups(t: Turn) -> list[Lookup]:
    done = {str((x.get("args") or {}).get("query", "")).strip().lower()
            for x in t.log if x["tool"] == "search_documents" and not x.get("rejected") and not x.get("failed")}
    if (t.plan.intent == "policy_question" and len(t.needed) >= 2 and done and _open(t, "search_documents")
            and "forced_document_search" not in t.fallbacks):
        return [Lookup("search_documents", {"query": q[:200]}, "listed_lookups_searched", "tool_failed:search_documents")
                for q in [x.strip() for x in t.needed[:2] if x.strip() and x.strip().lower() not in done]]
    return []


def _inventory(t: Turn) -> list[Lookup]:
    if "inventory_lookup_forced" in t.fallbacks and _open(t, "check_asset_inventory") and not _used(t, "check_asset_inventory"):
        asset = DEVICE.search(gate.top_level(t.state["message"])).group(1).lower()
        return [Lookup("check_asset_inventory", {"asset_type": asset}, fail="tool_failed:check_asset_inventory", log_failed=False)]
    return []


def _record(t: Turn) -> list[Lookup]:
    p, state = t.plan, t.state
    tool = {"onboarding_status": "list_onboarding_tasks", "ticket_status": "list_employee_tickets"}.get(p.intent)
    if not (p.requires_tools and tool and _open(t, tool)
            and not any(x["tool"] == tool and not x.get("rejected") and not x.get("failed")
                        and re.fullmatch(r"E\d+", str((x.get("args") or {}).get("employee_id", ""))) for x in t.log)):
        return []
    ids = {r["employee_id"] for e in t.ev if e["tool"] == "get_employee" and isinstance(e["result"], list)
           for r in e["result"] if isinstance(r, dict) and r.get("employee_id")}
    if not ids and re.search(r"\b(my|me|i|i'm)\b", state["message"], re.I):
        ids = {t.caller_id}
    if not ids:
        src = {"list_onboarding_tasks": "[db:onboarding_tasks/", "list_employee_tickets": "[db:tickets/"}[tool]
        known = [m.group(1) for f in state.get("facts") or [] if f.startswith(f"{p.intent}: ") and src in f
                 for m in [re.search(r"employee_id=(E\d+)", f)] if m]
        ids = {known[-1]} if known else ids
        t.fallbacks.append(f"employee_from_facts:{sorted(set(known))}")
    if len(ids) != 1:
        return []
    return [Lookup(tool, {"employee_id": ids.pop()}, f"forced_{tool}", f"tool_failed:{tool}")]


def _subscription(t: Turn) -> list[Lookup]:
    p = t.plan
    if (p.requires_tools and _open(t, "check_software_subscription")
            and (p.intent == "subscription_review" or (p.intent == "access_request" and p.system_name.strip()))
            and not _used(t, "check_software_subscription") and (software := system_name(p, t.state))):
        return [Lookup("check_software_subscription", {"software": software}, "forced_check_software_subscription",
                       "tool_failed:check_software_subscription")]
    return []


def _freeze_memo(t: Turn) -> list[Lookup]:
    if ("freeze_memo_lookup_forced" in t.fallbacks and _open(t, "search_documents")
            and not any("saas_renewal_freeze" in x for x in t.srcs)):
        return [Lookup("search_documents", {"query": "Q3 SaaS renewal freeze approval threshold", "corpus": "internal_memos"},
                       fail="tool_failed:search_documents")]
    return []


def _it_kb(t: Turn) -> list[Lookup]:
    p = t.plan
    if p.intent == "access_request" and p.system_name.strip() and _open(t, "search_documents") and not any("it_kb" in x for x in t.srcs):
        return [Lookup("search_documents", {"query": f"{p.system_name} license login account not licensed", "corpus": "it_kb"},
                       fail="tool_failed:search_documents(it_kb)")]
    return []


def _it_howto_kb(t: Turn) -> list[Lookup]:
    if ("it_howto_kb_forced" in t.fallbacks and _open(t, "search_documents")
            and not any("it_kb/okta_device_change" in x for x in t.srcs) and _used(t, "search_documents")):
        return [Lookup("search_documents", {"query": gate.top_level(t.state["message"]).strip()[:200], "corpus": "it_kb"},
                       fail="tool_failed:search_documents(it_kb)")]
    return []


def _remote_equipment_memo(t: Turn) -> list[Lookup]:
    if ("remote_equipment_memo_forced" in t.fallbacks and _open(t, "search_documents")
            and not any("remote_equipment_budget_update" in x for x in t.srcs)):
        return [Lookup("search_documents", {"query": "remote equipment budget update", "corpus": "internal_memos"},
                       fail="tool_failed:search_documents(memos)")]
    return []


# Order matters: a step reads what the earlier steps added to the turn's log and sources.
STEPS = (_document_search, _listed_lookups, _inventory, _record, _subscription, _freeze_memo, _it_kb, _it_howto_kb, _remote_equipment_memo)


async def _call(box, t: Turn, lk: Lookup) -> None:
    if lk.note:
        t.fallbacks.append(lk.note)
    try:
        res = await box.call(lk.tool, lk.args)
    except Exception as e:  # noqa: BLE001  one failed forced lookup must not fail the turn
        t.fallbacks.append(lk.fail)
        if lk.log_failed:
            t.log.append({"tool": lk.tool, "args": lk.args, "failed": True})
        if lk.ev_error:
            t.ev.append({"tool": lk.tool, "args": lk.args, "result": lk.ev_error.format(e=str(e)[:200])})
        return
    t.log.append({"tool": lk.tool, "args": lk.args})
    t.ev.append({"tool": lk.tool, "args": lk.args, "result": res})
    t.srcs += sources_of(res)


async def run_forced(box, t: Turn) -> None:
    for step in STEPS:
        for lk in step(t):
            await _call(box, t, lk)
