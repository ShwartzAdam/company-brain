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
