"""Forced rules applied to the planner's plan. Pure: no database, no clock. Each rule is named by the
fallback it records, and any of them can be switched off with FORCED_OFF=name1,name2 (brain/config.py)."""
import re

from brain import config
from brain.graph.plan import TurnPlan
from brain.graph.scope import LOADOUTS
from brain.webex import gate

FREEZE_NOTE = "note: the Q3 SaaS freeze memo was looked up for this conversation"
DOC_WORDS = re.compile(r"polic|rule|threshold|handbook|document|memo|article|eligib|guideline|procedure|contract term|"
                       r"letter|addendum|agreement|summary|statement of work|profile|\boffer\b|\bform\b", re.I)
_RECALL = re.compile(r"\b(remind\w*|recap\w*|summar(?:y|ise|ize)\w*|what did i|who was|drop it)\b", re.I)
_FREEZE = re.compile(r"\bfreeze\b", re.I)
DEVICE = re.compile(r"\b(laptop|monitor|headset|dock|keyboard)s?\b", re.I)
_PERIPHERAL = re.compile(r"\b(monitor|headset|dock|keyboard)s?\b", re.I)
_READY = re.compile(r"\b(ready|available|in stock|on hand)\b", re.I)
_SEAT = re.compile(r"\bseats?\b", re.I)
_MONEY = re.compile(r"\b(finance|approv\w*|cost\w*|budget)\b", re.I)
_NOW = re.compile(r"\b(right now|currently|at the moment|as of now|yet|still|already|ready)\b|\bbefore the \d", re.I)


def _first_turn(plan, msg, top, state, ack):
    if (not plan.requires_tools and not plan.refuse and plan.intent != "ambiguous" and not ack
            and not state.get("messages") and not state.get("facts")):
        plan.requires_tools = True
        return True


def _live_question(plan, msg, top, state, ack):
    if (not plan.requires_tools and not plan.refuse and plan.intent in ("onboarding_status", "ticket_status", "subscription_review")
            and _NOW.search(top)):
        plan.requires_tools = True
        return True


def _go_ahead(plan, msg, top, state, ack):
    if plan.intent == "access_request" and not plan.refuse and gate.consent_from_message(msg):
        plan.requires_tools, plan.lookups_needed = False, []
        return True


def _seat_question(plan, msg, top, state, ack):
    if (not plan.refuse and not plan.closes_topic and _SEAT.search(top)
            and (plan.intent == "ticket_status" or (plan.intent in ("policy_question", "subscription_review") and _MONEY.search(top)))):
        plan.intent, plan.requires_tools = "subscription_review", True
        plan.lookups_needed = [*plan.lookups_needed, "the subscription's seat limit, active seats and annual cost"]
        return True


def _equipment_intent(plan):
    return plan.intent in ("onboarding_status", "equipment_request") and not plan.refuse


def _inventory(plan, msg, top, state, ack):
    if _equipment_intent(plan) and DEVICE.search(top) and _READY.search(top):
        plan.requires_tools = True
        return True


def _equipment_policy(plan, msg, top, state, ack):
    if _equipment_intent(plan) and not (DEVICE.search(top) and _READY.search(top)) and (peripheral := _PERIPHERAL.search(top)):
        plan.requires_tools = True
        plan.search_query = f"{peripheral.group(1).lower()} equipment eligibility policy"
        return True


def _freeze_memo(plan, msg, top, state, ack):
    grounded = state.get("facts") or []
    if (_FREEZE.search(" ".join([msg, *(state.get("constraints") or []), *plan.relevant_constraints]))
            and not plan.refuse and plan.intent != "ambiguous" and not ack and "search_documents" in LOADOUTS.get(plan.intent, ("", ()))[1]
            and not state.get("rules") and not any("saas_renewal_freeze" in f or f == FREEZE_NOTE for f in grounded)):
        plan.requires_tools = True
        plan.lookups_needed = [*plan.lookups_needed, "what the Q3 SaaS renewal freeze memo says: its threshold and who must approve"]
        return True


_HOWTO = re.compile(r"\b(how (do|can|to)|steps? to)\b", re.I)
_IT_TOPIC = re.compile(r"\b(mfa|password|phone|device|vpn|okta|log ?in|locked|reset)\b", re.I)
_REMOTE_EQUIP = re.compile(r"\bremote\b", re.I)


def _it_howto(plan, msg, top, state, ack):
    if (plan.intent == "policy_question" and not plan.refuse and _HOWTO.search(top) and _IT_TOPIC.search(top)):
        plan.requires_tools = True
        return True


def _remote_equipment(plan, msg, top, state, ack):
    if (plan.intent in ("onboarding_status", "equipment_request", "policy_question") and not plan.refuse
            and _REMOTE_EQUIP.search(top) and (DEVICE.search(top) or re.search(r"\bequipment\b|\beligib", top, re.I))):
        plan.requires_tools = True
        return True


def _document_question(plan, msg, top, state, ack):  # a first turn (no messages) is left to its own rule
    nouns = {w for m in DOC_WORDS.finditer(top) for w in m.group(0).lower().split()} - {"rule"}  # "is it still the rule?" names nothing
    if (plan.requires_tools or not state.get("messages") or plan.refuse or plan.intent == "ambiguous" or plan.closes_topic or ack
            or not nouns or _RECALL.search(top)):
        return False
    stored = " ".join(re.findall(r"\[documents/([^\]]+)\]", " ".join(state.get("facts") or []))).lower()
    if any(n in stored for n in nouns):
        return False
    plan.requires_tools = True
    plan.lookups_needed = [*plan.lookups_needed, "what the document the user asked about says"]
    return True


# Order matters (later rules see earlier rules' changes). Names are the fallback names recorded on the turn.
RULES = {
    "requires_tools_forced_first_turn": _first_turn,
    "requires_tools_forced_live_question": _live_question,
    "go_ahead_needs_no_lookup": _go_ahead,
    "seat_question_is_subscription_review": _seat_question,
    "inventory_lookup_forced": _inventory,
    "equipment_policy_lookup_forced": _equipment_policy,
    "freeze_memo_lookup_forced": _freeze_memo,
    "it_howto_kb_forced": _it_howto,
    "remote_equipment_memo_forced": _remote_equipment,
    "document_question_needs_search": _document_question,
}


def apply_forced_rules(plan: TurnPlan, message: str, state: dict) -> tuple[TurnPlan, list[str]]:
    off, top = config.forced_off(), gate.top_level(message)
    ack = plan.intent == "other" and not plan.requires_tools and bool(plan.relevant_constraints)
    fired = [name for name, rule in RULES.items() if name not in off and rule(plan, message, top, state, ack)]
    return plan, fired
