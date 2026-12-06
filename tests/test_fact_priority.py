"""Memory cap: below it nothing changes; at it, user words, decisions and the freeze note are never dropped."""
from brain.graph.graph import FREEZE_NOTE, MAX_FACTS, _union


def db(i, topic="employee_lookup"):
    return f"{topic}: [db:employees/E{i}] name=P{i}"


def doc(i, topic="policy_question"):
    return f"{topic}: [documents/p{i}.md] sec: text {i}"


def test_below_cap_is_old_then_new_deduped_and_unreordered():
    old = ["user says x", db(1), "user says x", doc(1)]
    assert _union(old, [db(2), db(1)], closed=["employee_lookup"], current="other") == [
        "user says x", db(1), doc(1), db(2)]
    assert _union(["a", "b"], ["b", "c"], cap=None) == ["a", "b", "c"]


def test_exactly_at_cap_nothing_dropped():
    facts = [db(i) for i in range(MAX_FACTS)]
    assert _union(facts, []) == facts


def test_protected_never_dropped_and_result_exactly_cap():
    prot = ["start date is 2026-08-01", "decision: closed - laptop", FREEZE_NOTE]
    rows = [db(i) for i in range(MAX_FACTS)]
    out = _union([*prot, *rows], [db(900), db(901)], current="employee_lookup")
    assert len(out) == MAX_FACTS and all(p in out for p in prot)
    assert out == [*prot, *rows[5:], db(900), db(901)]  # oldest rows went, order kept


def test_drop_order_closed_or_other_topic_rows_then_current_rows_then_docs():
    closed_row, other_row, cur_old, cur_new = db(1, "ticket_status"), db(2, "policy_question"), db(3), db(4)
    d = doc(5)
    fill = [f"user fact {i}" for i in range(MAX_FACTS - 4)]
    base = [d, cur_old, closed_row, other_row, *fill, cur_new]  # MAX_FACTS + 1
    kw = dict(closed=["ticket_status"], current="employee_lookup")
    out = _union(base, [], **kw)
    assert closed_row not in out and len(out) == MAX_FACTS and cur_old in out and d in out
    out = _union(base, [db(6), db(7)], **kw)  # drop 3: closed, other, then oldest current row
    assert [f for f in (closed_row, other_row, cur_old, d) if f in out] == [d]
    assert len(out) == MAX_FACTS
    out = _union([d, doc(6), *[f"user fact {i}" for i in range(MAX_FACTS - 1)]], [], **kw)  # no rows left: oldest doc
    assert d not in out and doc(6) in out and len(out) == MAX_FACTS


def test_deterministic():
    old = [f"u{i}" for i in range(30)] + [db(i) for i in range(40)]
    kw = dict(closed=[], current="employee_lookup")
    assert _union(old, [db(99)], **kw) == _union(old, [db(99)], **kw)


def test_twelve_turn_turn1_facts_survive_the_cap():
    turn1 = ["Maya Cohen starts 2026-08-01", "location is Israel", "constraint: Q3 SaaS freeze applies", FREEZE_NOTE]
    facts = list(turn1)
    for t in range(2, 13):
        topic = "onboarding_status" if t % 2 else "equipment_request"
        facts = _union(facts, [f"{topic}: [db:t/{t}-{k}] v={k}" for k in range(8)], closed=["equipment_request"], current=topic)
        assert len(facts) <= MAX_FACTS
    assert len(facts) == MAX_FACTS and all(f in facts for f in turn1)


def test_row_facts_with_employee_id_prefix_sort_like_other_rows():
    rows = [f"employee_lookup: [db:employees/E001] employee_id=E001, name=P{i}" for i in range(MAX_FACTS)]
    out = _union(["user says x", doc(1), *rows], [], current="employee_lookup")
    assert len(out) == MAX_FACTS and "user says x" in out and doc(1) in out and rows[0] not in out
