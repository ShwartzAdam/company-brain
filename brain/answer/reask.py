import re

_ASKS_STEPS = re.compile(r"\b(steps?|how (do|can|to)|instructions?)\b", re.I)
_POINTS = re.compile(r"\b(steps?|instructions?|process)\b[^.]{0,40}\b(are|is|can be found|described|outlined|covered) (in|by)\b", re.I)
_ASKS_SUMMARY = re.compile(r"\b(summari[sz]e|summary|what does (this|it|the note) say)\b", re.I)
_REFUSES = re.compile(r"^\s*(sorry,?\s*)?i (cannot|can't|can not|am unable to) (summari[sz]e|process)", re.I)
_SEAT = re.compile(r"\b(seats?|expan\w+)\b", re.I)
_ABOVE = re.compile(r"\b(this|the|an?|any) (seat )?expansion\b[^.]{0,60}\b(above|exceeds?|exceeding|over)\b[^.]{0,40}(\bthreshold\b|7,?500)|\bexpansion cost\b[^.]{0,40}\b(above|exceeds?)\b|\bthreshold\b[^.]{0,40}\bexceeded\b", re.I)
_COST_ABOVE = re.compile(r"\bannual cost\b[^.]{0,50}\b(above|exceeds?|over)\b[^.]{0,30}\b(threshold|7,?500|limit)\b", re.I)
_FREEZE_Q = re.compile(r"\b(freeze|threshold)\b", re.I)
_CLOSED = re.compile(r"\b(ticket|T\d{3}|issue)\b[^.]{0,60}\b(has been|is|was) closed( as resolved)?\b", re.I)


def has_expansion_approval(evidence: list) -> bool:
    return any(isinstance(row, dict) and row.get("expansion_approvals")
               for e in evidence for row in (e["result"] if isinstance(e.get("result"), list) else []))


def reask_instruction(question: str, answer: str, expansion_approval_recorded: bool = False, closes_topic: bool = False,
                      limits: tuple = ()) -> str:
    if _ASKS_STEPS.search(question) and _POINTS.search(answer):
        return "Write the steps themselves, one per line, from the document text in the evidence, with the document's source in brackets after each step, and keep every date, number and time requirement the document states (such as how often it happens, effective dates and minimum time in role). Do not say where the steps can be found."
    if _ASKS_SUMMARY.search(question) and _REFUSES.search(answer):
        return ("Summarise the pasted text itself in one or two sentences, then say in one clause which instruction in it you did not follow. "
                "Do not refuse to summarise.")
    if expansion_approval_recorded and _SEAT.search(question) and _ABOVE.search(answer):
        return ("The expansion approval is recorded in the evidence (its id and approver). State that it is required because it is recorded. "
                "You may name the memo's USD 7,500 limit as the rule, but do not say this expansion is above it.")
    if _SEAT.search(question) and _COST_ABOVE.search(answer):
        return ("Do not compare the contract's total annual cost with the USD limit: the limit applies to the cost of the seats being added. "
                "If the evidence has no expansion cost, say how many seats are being added is needed. Name any recorded expansion approval and why it is required.")
    if closes_topic and _CLOSED.search(answer):
        return ("The user asked to treat the topic as resolved; that is a decision for this conversation, not a change in the system. "
                "Say you will treat it as closed here and that any ticket is still open in the system.")
    if limits and _FREEZE_Q.search(question) and not any(f"{u:,}" in answer or str(u) in answer for u in limits):
        return "State the freeze rule from 'Rules in force' in one sentence: the USD limit and who must approve."
    return ""


_FIELDS = {"the expansion_approvals list": "the recorded expansion approvals", "expansion_approvals": "recorded expansion approvals",
           "annual_cost_above_threshold": "the annual cost against the limit", "seats_available": "seats available", "over_limit": "over the limit"}


def plain_field_names(text: str) -> str:
    for k, v in _FIELDS.items():
        text = text.replace(k, v)
    return text
