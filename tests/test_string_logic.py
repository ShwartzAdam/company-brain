from brain.answer.claims import ground
from brain.answer.claims import clean_citations
from brain.graph.evidence import ambiguous_first_name
from brain.answer.status import claims_done

E = "db:employees/E010"


def test_negation_across_commas_is_honest():
    assert claims_done("Nothing, including the Webex request, has been filed.") == []
    assert claims_done("No Webex access for Maya (E010, Engineering) is active.") == []
    assert claims_done("Nothing is pending, but access has been granted.")


def _emp(q, *rows):
    return {"tool": "get_employee", "args": {"query": q},
            "result": [{"employee_id": i, "full_name": n, "source": f"db:employees/{i}"} for i, n in rows]}


def test_ambiguous_first_name_resolution():
    dans = _emp("Dan", ("E001", "Dan Levi"), ("E002", "Dan Cohen"))
    assert ambiguous_first_name([dans, _emp("Jordan Smith", ("E009", "Jordan Smith"))])
    assert ambiguous_first_name([dans, _emp("E002", ("E002", "Dan Cohen"))]) is None
    assert ambiguous_first_name([dans, _emp("Dan Cohen", ("E002", "Dan Cohen"))]) is None


def test_ground_keeps_layout():
    text = "Status:\n- AR001 pending\n- T001 open\n\nNext steps follow."
    out, _ = ground(text, {"db:access_requests/AR001", "db:tickets/T001"})
    assert out == "Status:\n- AR001 pending [db:access_requests/AR001]\n- T001 open [db:tickets/T001]\n\nNext steps follow."


def test_ground_no_duplicate_trailing_citation():
    out, typed = ground(f"Maya Cohen is E010. [{E}] She starts Monday.", {E})
    assert out == f"Maya Cohen is E010. [{E}] She starts Monday."
    assert not any(c.added_by_code for c in typed.claims)


def test_ground_accepts_fragment_citations():
    doc = "documents/policies/byod_policy.md"
    out, typed = ground(f"E010 must enrol MFA [{doc}#mfa].", {doc, E})
    assert E not in out and not typed.uncited


def test_none_is_not_a_source():
    out, dropped = clean_citations("X [None].", {E})
    assert dropped == ["None"]


def test_without_quotes_drops_quoted_lines_only():
    from brain.webex.gate import without_quotes
    m = "mine?\n> Datadog renewal\n>> nested\nso: sign the form"
    assert without_quotes(m) == "mine?\nso: sign the form"


def test_upcoming_start_date_needs_one_future_date():
    from brain.graph.evidence import upcoming_start_date
    new = "[db:employees/E001] full_name=Maya, start_date=2026-08-01"
    old = "[db:employees/E018] full_name=Amir, start_date=2020-01-05"
    assert upcoming_start_date([new, old], "2026-07-01") == "2026-08-01"
    assert upcoming_start_date([old], "2026-07-01") is None
    assert upcoming_start_date([new, "[db:employees/E002] start_date=2026-09-01"], "2026-07-01") is None


def test_row_fact_keeps_start_date_of_a_full_employee_row():
    from brain.graph.evidence import row_facts, upcoming_start_date
    row = {"employee_id": "E001", "full_name": "Maya Cohen", "email": "maya.cohen@novaops.example", "role": "Customer Success Manager",
           "department_id": "D_CS", "manager_id": "E018", "location": "Israel", "employment_type": "Full-time",
           "status": "preboarding", "start_date": "2026-08-01", "user_group_id": "UG_REGULAR", "source": "db:employees/E001"}
    assert upcoming_start_date(row_facts([{"result": [row]}]), "2026-07-01") == "2026-08-01"

