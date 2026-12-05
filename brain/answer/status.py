import re

STATUSES = ("completed", "blocked", "pending", "needs_human", "failed")
_GRANT = re.compile(r"(access|seat|license|licence|account)[^.]{0,40}\b(has been|was|is now|is)\s+(granted|provisioned|active|enabled)"
                    r"|\bi(?:'ve| have)\s+(granted|provisioned|filed|created|set up|approved|assigned|enabled|submitted|released)\b|\bhas been filed\b"
                    r"|(?<!\bbe\s)\b(approved|submitted|released|set up)\s+and\s+(filed|submitted|released)\b"
                    r"|(?<!\bbe\s)\bfiled\s+and\s+(approved|submitted|released)\b"
                    r"|\b(request|ticket|access)\b[^.]{0,30}\b(is|was|got)\s+(filed|submitted|released)\b", re.I)


def final_status(*, error: bool, clarify: bool, refuse: bool, action_unreleased: bool) -> str:
    if error:
        return "failed"
    if clarify or action_unreleased:
        return "pending"
    if refuse:
        return "blocked"
    return "completed"


_NEG = re.compile(r"\b(no|not|never|nothing|none|without|cannot|can't|hasn't|haven't|wasn't|isn't)\b|n't\b", re.I)
_CLAUSE = re.compile(r";|\b(?:but|however|although|though)\b", re.I)


def _negated(sentence: str, m: re.Match) -> bool:
    return bool(_NEG.search(_CLAUSE.split(sentence[:m.end()])[-1]))


def claims_done(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", text) if any(not _negated(x, m) for m in _GRANT.finditer(x))]


def answer_agrees(status: str, text: str) -> bool:
    return status in STATUSES and not claims_done(text)
