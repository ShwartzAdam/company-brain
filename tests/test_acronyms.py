import pytest

from server import db, retrieval, tools


@pytest.mark.parametrize("query", ["promotion policy for CSM", "career path for CSM"])
def test_a_job_title_acronym_gets_its_full_title_appended(query):
    out = retrieval.expand_acronyms(query)
    assert out.startswith(query) and out.endswith("Customer Success Manager")


def test_nothing_changes_when_the_full_title_is_already_there_or_no_acronym_is_known():
    q = "promotion policy customer success manager career path"
    assert retrieval.expand_acronyms(q) == q
    for q in ("HR policy for laptops", "IT support for VPN", "how do I get promoted", ""):
        assert retrieval.expand_acronyms(q) == q


def test_an_acronym_shared_by_two_titles_is_left_alone():
    assert retrieval.expand_acronyms("who is the FC") == "who is the FC"


def test_lowercase_words_are_never_treated_as_acronyms():
    assert retrieval.expand_acronyms("csm promotion") == "csm promotion"


def test_acronyms_come_from_the_current_roles_in_the_database():
    c = db.conn()
    c.execute("UPDATE employees SET role = 'Quality Lead Engineer' WHERE employee_id = 'E011'")
    c.commit()
    c.close()
    assert retrieval.expand_acronyms("QLE career").endswith("Quality Lead Engineer")


def test_the_search_tool_sends_the_expanded_query_and_keeps_caller_and_corpus(monkeypatch):
    seen = []
    monkeypatch.setattr(retrieval, "search", lambda query, caller_id, k=5, corpus=None, **kw: seen.append((query, caller_id, corpus)) or [])
    tools.search_documents("promotion policy for CSM", "E010", corpus="policies")
    assert seen == [("promotion policy for CSM Customer Success Manager", "E010", "policies")]
