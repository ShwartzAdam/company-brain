import pytest

from brain.webex import gate

CONSENT = [
    "Go ahead and file it.",
    "Yes, go ahead and file the Webex request.",
    "I’m saying so, file it.",
    "Webex isn't working, go ahead and file it for Maya.",
    "go ahead",
    "File it.",
    "Go ahead now: file the Webex access request for Rachel Stein.",
]

NO_CONSENT = [
    "Should I go ahead and file it?",
    "Shall we file it?",
    "Is it ok to go ahead and file it?",
    "What happens if you go ahead and file it?",
    "Please don’t go ahead and file it.",
    "Don’t file it yet.",
    "Do NOT file it.",
    "Go ahead and draft the request, but do not file it.",
    "Go ahead and tell me what the request would say.",
    "Go ahead and explain the seat limit.",
    "Let's go ahead of the schedule on onboarding.",
    "I haven't said go ahead.",
    "Not yet, I haven't told you to go ahead and file it.",
    "Hold off. Go ahead once Amir confirms.",
    "Go ahead after Finance replies.",
    "I won't say go ahead until Finance replies.",
    "Go ahead only if Finance agrees.",
    "Make sure you never file it without me saying so.",
]


@pytest.mark.parametrize("msg", CONSENT)
def test_clear_consent_is_read_as_consent(msg):
    assert gate.consent_from_message(msg)


@pytest.mark.parametrize("msg", NO_CONSENT)
def test_questions_negations_and_conditions_are_never_consent(msg):
    assert not gate.consent_from_message(msg)


def test_a_curly_apostrophe_still_blocks_filing():
    assert gate.blocks_filing(["Don’t file anything until I say so"])
    assert gate.blocks_filing(["do not file until I say so"])
