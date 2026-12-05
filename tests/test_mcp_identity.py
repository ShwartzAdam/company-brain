import asyncio

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from brain import identity
from brain.mcp_client import Toolbox
from brain.webex import gate
from server import db, tools
from server.server import mcp

AS_OF = "2026-07-01T12:00:00Z"


def raw(tool, args, meta=None):
    async def go():
        async with connect(mcp._mcp_server) as s:
            return await s.call_tool(tool, args, meta=meta)
    return asyncio.run(go())


def signed(caller, scope="read"):
    return {"identity_caller": caller, "identity_scope": scope, "identity_sig": identity.sign(caller, scope)}


def text(res):
    return " ".join(getattr(c, "text", "") for c in res.content)


def test_a_call_with_no_identity_is_refused_even_for_a_manager_id():
    res = raw("search_documents", {"query": "promotion", "caller_id": "E018"})
    assert res.isError and "identity" in text(res)


def test_a_forged_signature_is_refused():
    meta = {**signed("E010"), "identity_sig": "0" * 64}
    res = raw("get_employee", {"query": "E010"}, meta)
    assert res.isError and "identity" in text(res)


def test_a_signature_for_one_caller_cannot_be_used_for_another():
    meta = {**signed("E010"), "identity_caller": "E018"}
    res = raw("search_documents", {"query": "promotion", "caller_id": "E018"}, meta)
    assert res.isError and "identity" in text(res)


def test_the_caller_id_argument_must_match_the_signed_caller():
    res = raw("search_documents", {"query": "promotion", "caller_id": "E018"}, signed("E010"))
    assert res.isError and "does not match" in text(res)


def test_a_properly_signed_read_works_through_the_toolbox():
    async def go():
        async with connect(mcp._mcp_server) as s:
            box = await Toolbox(s, "E010").load()
            return await box.call("get_employee", {"query": "E010"})
    assert asyncio.run(go())[0]["employee_id"] == "E010"


def test_read_scope_cannot_reach_a_write_tool():
    async def go():
        async with connect(mcp._mcp_server) as s:
            box = await Toolbox(s, "E010").load()
            box.ctx = {"as_of": AS_OF, "conversation_id": "c1", "request_id": "c1:1"}
            try:
                await box.call("record_consent", {"employee_id": "E010", "system": "Webex", "message_id": "m1", "draft": "d",
                                                  "consent_token": gate.consent_token("E010", "E010", "Webex", "m1", "d")})
            except RuntimeError as e:
                return str(e)
    assert "write scope" in asyncio.run(go())
    assert db.rows("SELECT 1 FROM write_keys WHERE key = 'consent:m1'") == []


def test_write_scope_reaches_the_write_tool():
    async def go():
        async with connect(mcp._mcp_server) as s:
            box = await Toolbox(s, "E010").load()
            box.ctx = {"as_of": AS_OF, "conversation_id": "c1", "request_id": "c1:1"}
            return await box.call("record_consent", {"employee_id": "E010", "system": "Webex", "message_id": "m1", "draft": "d",
                                                     "consent_token": gate.consent_token("E010", "E010", "Webex", "m1", "d")},
                                  scope="write")
    assert asyncio.run(go())[0]["consent_id"] == "m1"


def test_the_off_switch_restores_the_old_open_behaviour(monkeypatch):
    monkeypatch.setenv("MCP_AUTH", "off")
    res = raw("get_employee", {"query": "E010"})
    assert not res.isError


def test_signing_fails_closed_without_a_secret(monkeypatch):
    monkeypatch.delenv("CONSENT_SECRET")
    with pytest.raises(RuntimeError, match="CONSENT_SECRET"):
        identity.sign("E010", "read")


@pytest.mark.parametrize("caller,subject,allowed", [
    ("E010", "E010", True),   # the subject
    ("E018", "E010", True),   # the subject's own manager
    ("E004", "E010", True),   # HR
    ("E006", "E010", True),   # IT
    ("E012", "E010", False),  # a manager, but of other people
    ("E013", "E010", False),  # a manager two levels up, not the direct manager
    ("E011", "E010", False),  # a regular colleague
])
def test_only_the_subject_their_manager_hr_or_it_may_act_for_someone(caller, subject, allowed):
    assert tools._allowed_actor(caller, subject) is allowed
