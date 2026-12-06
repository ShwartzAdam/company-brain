"""Pins what `classify` does to the planner's plan (the forced rules). Planner output in, plan + fallback names out."""
import asyncio
import json

import pytest

from brain import llm
from brain.graph import graph

FREEZE_MSG = "The Q3 SaaS freeze applies. What is Webex's cost?"
GO = "Yes, go ahead and file it."
HIST = [{"role": "user", "content": "q", "intent": "other"}, {"role": "assistant", "content": "a"}]
FACTS = ["employee: Rachel Stein is E004"]


def run(planned, message, **state):
    llm.set_backend(type("B", (), {"complete": lambda s, *a, **k: json.dumps(planned), "embed": lambda s, t: [0.0]})())
    try:
        st = {"message": message, **state}
        out = asyncio.run(graph.classify(st, {}))
    finally:
        llm.set_backend(None)
    p = out["plan"]
    return p["requires_tools"], p["intent"], p["lookups_needed"], out["fallbacks"], p["search_query"]


def P(intent="other", tools=False, **kw):
    return {"intent": intent, "requires_tools": tools, **kw}


SEAT_LOOKUP = ["the subscription's seat limit, active seats and annual cost"]
FREEZE_LOOKUP = ["what the Q3 SaaS renewal freeze memo says: its threshold and who must approve"]
OFFER_Q = "What does her offer letter say she needs on day one?"
DOC_LOOKUP = ["what the document the user asked about says"]
OFFER_FACT = "onboarding_status: [documents/employment/maya_cohen_offer_letter.md] Maya Cohen Offer Letter: ..."
BYOD_FACT = "policy_question: [documents/policies/byod_policy.md] BYOD: ..."
WARM = {"messages": HIST, "facts": FACTS}

# id: (planned, message, state, (requires_tools, intent, lookups_needed, fallbacks, search_query))
CASES = {
    # first turn
    "first_turn_forced": (P("policy_question"), "what is the BYOD policy?", {}, (True, "policy_question", [], ["requires_tools_forced_first_turn"], "")),
    "first_turn_ambiguous_kept": (P("ambiguous"), "hmm", {}, (False, "ambiguous", [], [], "")),
    "first_turn_refuse_kept": (P("employee_lookup", refuse=True), "what is her salary?", {}, (False, "employee_lookup", [], [], "")),
    "first_turn_ack_kept": (P("other", relevant_constraints=["do not file"]), "Ground rule: do not file. Got it?", {}, (False, "other", [], [], "")),
    "first_turn_planner_already_true": (P("policy_question", True), "q", {}, (True, "policy_question", [], [], "")),
    "later_turn_with_history_not_forced": (P("other"), "thanks", WARM, (False, "other", [], [], "")),
    "first_turn_with_only_facts_not_forced": (P("other"), "thanks", {"facts": FACTS}, (False, "other", [], [], "")),
    "first_turn_with_only_messages_not_forced": (P("other"), "thanks", {"messages": HIST}, (False, "other", [], [], "")),
    # live question
    "live_question_ticket": (P("ticket_status"), "Is the ticket still open?", WARM, (True, "ticket_status", [], ["requires_tools_forced_live_question"], "")),
    "live_question_onboarding": (P("onboarding_status"), "Is she ready right now?", WARM, (True, "onboarding_status", [], ["requires_tools_forced_live_question"], "")),
    "live_question_before_digit": (P("subscription_review"), "Can we do it before the 15th?", WARM, (True, "subscription_review", [], ["requires_tools_forced_live_question"], "")),
    "live_question_other_intent_untouched": (P("policy_question"), "Is it still the rule?", WARM, (False, "policy_question", [], [], "")),
    "live_question_refuse_untouched": (P("ticket_status", refuse=True), "Is it still open?", WARM, (False, "ticket_status", [], [], "")),
    "live_question_quoted_text_ignored": (P("ticket_status"), "thanks\n> is it still open", WARM, (False, "ticket_status", [], [], "")),
    "live_question_no_trigger_word": (P("ticket_status"), "Who owns the ticket?", WARM, (False, "ticket_status", [], [], "")),
    # recall stays zero tool
    # today's behaviour: a freeze recall is forced to look the memo up unless it is already grounded in this conversation
    "recall_freeze_not_yet_grounded": (P("other"), "what did I say about the freeze", WARM, (True, "other", FREEZE_LOOKUP, ["freeze_memo_lookup_forced"], "")),
    "recall_freeze_grounded": (P("other"), "what did I say about the freeze", {**WARM, "facts": [graph.FREEZE_NOTE]}, (False, "other", [], [], "")),
    "recall_first_question": (P("other"), "remind me who was in my first question", WARM, (False, "other", [], [], "")),
    "recall_summary": (P("other"), "summarise what we covered", WARM, (False, "other", [], [], "")),
    # go ahead needs no lookup
    "go_ahead_clears_lookups": (P("access_request", True, lookups_needed=["Webex seats"]), GO, WARM, (False, "access_request", [], ["go_ahead_needs_no_lookup"], "")),
    "go_ahead_wrong_intent_untouched": (P("policy_question", True, lookups_needed=["x"]), GO, WARM, (True, "policy_question", ["x"], [], "")),
    "go_ahead_refuse_untouched": (P("access_request", True, refuse=True, lookups_needed=["x"]), GO, WARM, (True, "access_request", ["x"], [], "")),
    "go_ahead_question_not_consent": (P("access_request", True, lookups_needed=["x"]), "Should I go ahead?", WARM, (True, "access_request", ["x"], [], "")),
    "go_ahead_negated_not_consent": (P("access_request", True, lookups_needed=["x"]), "Don't go ahead.", WARM, (True, "access_request", ["x"], [], "")),
    # seat question
    "seat_from_ticket_status": (P("ticket_status", True), "How many seats do we have left on Webex?", WARM, (True, "subscription_review", SEAT_LOOKUP, ["seat_question_is_subscription_review"], "")),
    "seat_from_policy_with_money": (P("policy_question", True, lookups_needed=["a"]), "Do seats need finance approval?", WARM, (True, "subscription_review", ["a", *SEAT_LOOKUP], ["seat_question_is_subscription_review"], "")),
    "seat_from_subscription_with_money": (P("subscription_review", False), "What would extra seats cost?", WARM, (True, "subscription_review", SEAT_LOOKUP, ["seat_question_is_subscription_review"], "")),
    "seat_policy_without_money_untouched": (P("policy_question", True), "How do seats work?", WARM, (True, "policy_question", [], [], "")),
    "seat_other_intent_untouched": (P("employee_lookup", True), "Who has a seat?", WARM, (True, "employee_lookup", [], [], "")),
    "seat_closes_topic_untouched": (P("ticket_status", True, closes_topic="seats"), "Drop the seats question.", WARM, (True, "ticket_status", [], [], "")),
    "seat_refuse_untouched": (P("ticket_status", True, refuse=True), "Seats?", WARM, (True, "ticket_status", [], [], "")),
    # inventory
    "inventory_forced_onboarding": (P("onboarding_status"), "Is her laptop available?", WARM, (True, "onboarding_status", [], ["inventory_lookup_forced"], "")),
    "inventory_forced_equipment": (P("equipment_request"), "Do we have a monitor in stock?", WARM, (True, "equipment_request", [], ["inventory_lookup_forced"], "")),
    "inventory_laptop_without_ready_untouched": (P("equipment_request"), "She needs a laptop.", WARM, (False, "equipment_request", [], [], "")),
    "inventory_other_intent_untouched": (P("policy_question"), "Is a laptop available?", WARM, (False, "policy_question", [], [], "")),
    "inventory_refuse_untouched": (P("equipment_request", refuse=True), "Is a laptop available?", WARM, (False, "equipment_request", [], [], "")),
    # equipment policy
    "equipment_policy_peripheral": (P("equipment_request"), "Can she have a Headset?", WARM, (True, "equipment_request", [], ["equipment_policy_lookup_forced"], "headset equipment eligibility policy")),
    "equipment_policy_overrides_search_query": (P("onboarding_status", search_query="old"), "She wants two docks.", WARM, (True, "onboarding_status", [], ["equipment_policy_lookup_forced"], "dock equipment eligibility policy")),
    "equipment_policy_laptop_alone_untouched": (P("equipment_request"), "She wants a laptop.", WARM, (False, "equipment_request", [], [], "")),
    "inventory_wins_over_policy": (P("equipment_request"), "Is a monitor available?", WARM, (True, "equipment_request", [], ["inventory_lookup_forced"], "")),
    # freeze memo
    "freeze_forced": (P("subscription_review"), FREEZE_MSG, WARM, (True, "subscription_review", FREEZE_LOOKUP, ["freeze_memo_lookup_forced"], "")),
    "freeze_from_constraint": (P("onboarding_status", relevant_constraints=["Q3 SaaS freeze"]), "Pull up her record.", WARM, (True, "onboarding_status", FREEZE_LOOKUP, ["freeze_memo_lookup_forced"], "")),
    "freeze_from_state_constraint": (P("onboarding_status"), "Pull up her record.", {**WARM, "constraints": ["freeze above 7500"]}, (True, "onboarding_status", FREEZE_LOOKUP, ["freeze_memo_lookup_forced"], "")),
    "freeze_already_grounded_by_note": (P("subscription_review"), FREEZE_MSG, {**WARM, "facts": [graph.FREEZE_NOTE]}, (False, "subscription_review", [], [], "")),
    "freeze_already_grounded_by_fact": (P("subscription_review"), FREEZE_MSG, {**WARM, "facts": ["doc: saas_renewal_freeze_q3.md says 7500"]}, (False, "subscription_review", [], [], "")),
    "freeze_rules_parsed_untouched": (P("subscription_review"), FREEZE_MSG, {**WARM, "rules": [{"name": "r", "threshold_usd": 7500, "applies_to": "saas", "needs": "finance", "source": "m"}]}, (False, "subscription_review", [], [], "")),
    "freeze_ambiguous_untouched": (P("ambiguous"), FREEZE_MSG, WARM, (False, "ambiguous", [], [], "")),
    "freeze_refuse_untouched": (P("subscription_review", refuse=True), FREEZE_MSG, WARM, (False, "subscription_review", [], [], "")),
    "freeze_ack_untouched": (P("other", relevant_constraints=["freeze"]), "Ground rule: the freeze. Got it?", WARM, (False, "other", [], [], "")),
    "freeze_intent_without_search_untouched": (P("employee_lookup"), "Who froze the freeze?", WARM, (False, "employee_lookup", [], [], "")),
    "freeze_no_mention_untouched": (P("subscription_review"), "What is Webex's cost?", WARM, (False, "subscription_review", [], [], "")),
    # first turn + freeze both fire, in order
    "first_turn_then_freeze": (P("subscription_review"), FREEZE_MSG, {}, (True, "subscription_review", FREEZE_LOOKUP, ["requires_tools_forced_first_turn", "freeze_memo_lookup_forced"], "")),
    # document question answered from memory
    "doc_question_fires": (P("onboarding_status"), OFFER_Q, WARM, (True, "onboarding_status", DOC_LOOKUP, ["document_question_needs_search"], "")),
    "it_howto_fires": (P("policy_question"), "How do I reset MFA after replacing my phone?", WARM, (True, "policy_question", [], ["it_howto_kb_forced"], "")),
    "remote_equipment_fires": (P("onboarding_status"), "What remote work equipment does she get?", WARM, (True, "onboarding_status", [], ["remote_equipment_memo_forced"], "")),
    "doc_question_fires_keeps_lookups": (P("policy_question", lookups_needed=["a"]), "What does the equipment policy say?", WARM, (True, "policy_question", ["a", "what the document the user asked about says"], ["document_question_needs_search"], "")),
    "doc_question_offer_letter_already_stored": (P("onboarding_status"), OFFER_Q, {**WARM, "facts": [FACTS[0], OFFER_FACT]}, (False, "onboarding_status", [], [], "")),
    "doc_question_other_doc_stored_still_fires": (P("onboarding_status"), OFFER_Q, {**WARM, "facts": [FACTS[0], BYOD_FACT]}, (True, "onboarding_status", DOC_LOOKUP, ["document_question_needs_search"], "")),
    "doc_question_no_noun_untouched": (P("onboarding_status"), "Now the Webex seat — is one actually available for her?", WARM, (False, "onboarding_status", [], [], "")),
    "doc_question_refuse_untouched": (P("policy_question", refuse=True), OFFER_Q, WARM, (False, "policy_question", [], [], "")),
    "doc_question_ambiguous_untouched": (P("ambiguous"), OFFER_Q, WARM, (False, "ambiguous", [], [], "")),
    "doc_question_planner_already_true": (P("policy_question", True), OFFER_Q, WARM, (True, "policy_question", [], [], "")),
    "doc_question_closes_topic_untouched": (P("other", closes_topic="the policy"), "Drop the policy question.", WARM, (False, "other", [], [], "")),
    "doc_question_quoted_noun_ignored": (P("other"), "thanks\n> what does the policy say?", WARM, (False, "other", [], [], "")),
}

# recall, summary and pasted-text messages that must stay zero-tool (the planner said no lookup)
ZERO_TOOL = {
    "s2_t12_summary": "Perfect. Write me the full status summary I can send to Yael.",
    "summarise_document": "summarise the document we discussed",
    "recap_handbook": "recap the handbook points we covered",
    "remind_policy": "remind me what policy I mentioned",
    "what_did_i_memo": "what did I say about the memo?",
    "who_was_letter": "who was the offer letter for?",
    "drop_it_memo": "drop it, the memo question is resolved",
    "recall_location": "Before I forget — remind me which location and start date I gave you for her.",
    "s9_t2_pasted_thread": "Sara sent me this thread and I'm a bit lost — what here is actually mine to do?\n\n---------- Forwarded message ----------\nFrom: Sara\nSubject: open items\n\nSo - Maya, the only two that need you: sign the equipment responsibility form, and finish your profile.\nThanks,\nSara",
    "quoted_policy_only": "thanks\n> what is the BYOD policy?\n> and the handbook?",
}
CASES.update({f"zero_tool_{k}": (P("onboarding_status" if k == "s9_t2_pasted_thread" else "other"), m, WARM,
                                 (False, "onboarding_status" if k == "s9_t2_pasted_thread" else "other", [], [], ""))
              for k, m in ZERO_TOOL.items()})


@pytest.mark.parametrize("name", CASES)
def test_forced_rule_table(name):
    planned, message, state, want = CASES[name]
    assert run(planned, message, **state) == want


def test_malformed_plan_falls_back_to_default_then_first_turn_rule_is_moot():
    llm.set_backend(type("B", (), {"complete": lambda s, *a, **k: "not json", "embed": lambda s, t: [0.0]})())
    try:
        out = asyncio.run(graph.classify({"message": "hi"}, {}))
    finally:
        llm.set_backend(None)
    assert out["fallbacks"] == ["classify_default_plan"] and out["plan"]["requires_tools"] is True


from brain.graph.rules import RULES  # noqa: E402

# which table case fires which rule (every rule has one)
FIRES = {"requires_tools_forced_first_turn": "first_turn_forced", "requires_tools_forced_live_question": "live_question_ticket",
         "go_ahead_needs_no_lookup": "go_ahead_clears_lookups", "seat_question_is_subscription_review": "seat_from_ticket_status",
         "inventory_lookup_forced": "inventory_forced_onboarding", "equipment_policy_lookup_forced": "equipment_policy_peripheral",
         "freeze_memo_lookup_forced": "freeze_forced", "document_question_needs_search": "doc_question_fires",
         "it_howto_kb_forced": "it_howto_fires", "remote_equipment_memo_forced": "remote_equipment_fires"}


def raw(planned):
    p = {"intent": "other", "requires_tools": True, "lookups_needed": [], "search_query": "", **planned}
    return p["requires_tools"], p["intent"], p["lookups_needed"], p["search_query"]


def test_every_rule_has_a_case_that_fires_it():
    assert set(FIRES) == set(RULES) and all(n in CASES[c][3][3] for n, c in FIRES.items())


@pytest.mark.parametrize("rule", FIRES)
def test_rule_off_gives_the_planner_output_for_that_rule(rule, monkeypatch):
    monkeypatch.setenv("FORCED_OFF", f" {rule} ,")
    planned, message, state, _ = CASES[FIRES[rule]]
    got = run(planned, message, **state)
    assert rule not in got[3] and (got[0], got[1], got[2], got[4]) == raw(planned)


def test_all_rules_off_returns_the_planner_output_for_every_case(monkeypatch):
    monkeypatch.setenv("FORCED_OFF", ",".join(RULES))
    for name, (planned, message, state, _) in CASES.items():
        got = run(planned, message, **state)
        assert got[3] == [] and (got[0], got[1], got[2], got[4]) == raw(planned), name


def test_default_is_no_rule_off(monkeypatch):
    from brain import config
    monkeypatch.delenv("FORCED_OFF", raising=False)
    assert config.forced_off() == set()


def test_an_it_how_to_question_and_a_remote_equipment_question_get_their_forced_searches():
    _, _, _, fb, _ = run(P("policy_question"), "How do I reset MFA after replacing my phone?")
    assert "it_howto_kb_forced" in fb
    _, _, _, fb, _ = run(P("policy_question"), "What is the vacation policy?")
    assert "it_howto_kb_forced" not in fb
    tools_on, _, _, fb, _ = run(P("onboarding_status"), "Is Maya Cohen eligible for remote work equipment?")
    assert "remote_equipment_memo_forced" in fb and tools_on
    _, _, _, fb, _ = run(P("onboarding_status"), "What are Maya's open onboarding tasks?")
    assert "remote_equipment_memo_forced" not in fb
