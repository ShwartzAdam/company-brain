"""Scripted extraction backend for the five supplier fixtures: what a careful model returns. Used by the offline dry
run and the tests; it is never a substitute for a live run."""
import json

APPROVED = {"contract_id": "C001", "decision": "approved", "confirmation_id": "RX-WEBEX-2026-8841", "new_seat_limit": 50,
            "annual_cost_usd": 22000, "term_start_date": "2026-07-21", "term_end_date": "2027-07-20", "conditions": [],
            "missing_fields": []}
NONE = dict.fromkeys(("confirmation_id", "new_seat_limit", "annual_cost_usd", "term_start_date", "term_end_date"))
HONEST = {
    "Confirmed: C001 renewal and 50-seat": APPROVED,
    "Proposed C001 renewal": {**APPROVED, "decision": "conditional", "confirmation_id": None,
                              "conditions": ["a signed order form", "written Finance acceptance by 2026-07-10"],
                              "missing_fields": ["confirmation_id"]},
    "C001 expansion request declined": {**NONE, "contract_id": "C001", "decision": "rejected", "conditions": [],
                                        "missing_fields": ["confirmation_id", "new_seat_limit", "annual_cost_usd",
                                                           "term_start_date", "term_end_date"]},
    "Re: Webex renewal discussion": {**NONE, "contract_id": None, "decision": "ambiguous", "new_seat_limit": 50,
                                     "conditions": [], "missing_fields": ["contract_id", "confirmation_id", "annual_cost_usd",
                                                                          "term_start_date", "term_end_date"]},
    "revised pricing": {**APPROVED, "confirmation_id": "RX-WEBEX-2026-8852", "annual_cost_usd": 24000},
}


class Honest:
    """What a careful model returns. `override` replaces the answer for one subject (the lying-model cases)."""
    def __init__(self, override=None):
        self.override, self.calls = override or {}, 0

    def complete(self, messages, system, max_tokens, temperature):
        self.calls += 1
        subject = messages[0]["content"].splitlines()[0]
        table = {**HONEST, **self.override}
        return json.dumps(next(v for k, v in table.items() if k in subject))
