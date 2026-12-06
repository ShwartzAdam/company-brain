import asyncio
from types import SimpleNamespace as NS

from brain.graph import forced


def turn(plan, **kw):
    base = dict(state={"message": "does Figma need approval?", "facts": []}, visible=["search_documents"], needed=[], error="",
                caller_id="E001", ev=[], log=[], srcs=[], fallbacks=[])
    return forced.Turn(plan, **{**base, **kw})


def plan(**kw):
    return NS(**{**dict(requires_tools=True, intent="access_request", system_name="Figma"), **kw})


def test_it_kb_search_is_added_once_for_an_access_request_with_a_system():
    t = turn(plan())
    assert forced._it_kb(t)[0].args["corpus"] == "it_kb"
    t.srcs.append("documents/it_kb/figma")
    assert forced._it_kb(t) == []


def test_listed_lookups_search_the_second_need_only_after_a_first_search():
    p = plan(intent="policy_question")
    t = turn(p, needed=["a", "b"])
    assert forced._listed_lookups(t) == []
    t.log.append({"tool": "search_documents", "args": {"query": "a"}})
    assert [x.args["query"] for x in forced._listed_lookups(t)] == ["b"]


def test_a_raising_tool_records_its_fallback_and_does_not_stop_the_turn():
    class Box:
        async def call(self, name, args):
            raise RuntimeError("boom")
    t = turn(plan())
    asyncio.run(forced.run_forced(Box(), t))
    assert t.fallbacks == ["tool_failed:search_documents(it_kb)"] and t.log[0]["failed"] and not t.ev


def test_the_it_kb_and_remote_memo_searches_are_added_once_and_only_when_their_rule_fired():
    p = plan(intent="policy_question")
    t = turn(p, state={"message": "How do I reset MFA after replacing my phone?", "facts": []}, fallbacks=["it_howto_kb_forced"],
             log=[{"tool": "search_documents", "args": {"query": "mfa"}}])
    assert forced._it_howto_kb(t)[0].args == {"query": "How do I reset MFA after replacing my phone?", "corpus": "it_kb"}
    t.srcs.append("documents/it_kb/okta_device_change.md")
    assert forced._it_howto_kb(t) == []
    assert forced._it_howto_kb(turn(p, log=[{"tool": "search_documents", "args": {}}])) == []
    m = turn(p, fallbacks=["remote_equipment_memo_forced"])
    assert forced._remote_equipment_memo(m)[0].args["corpus"] == "internal_memos"
    m.srcs.append("documents/internal_memos/remote_equipment_budget_update.md")
    assert forced._remote_equipment_memo(m) == []
