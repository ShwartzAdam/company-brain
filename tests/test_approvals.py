import asyncio
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from brain.graph import graph
from brain.graph.scope import READ_TOOLS, WRITE_TOOLS, select_tools
from brain.mcp_client import Toolbox
from server import db, tools
from server.server import mcp

AS_OF = "2026-07-01T12:00:00Z"


@pytest.fixture
def pending():
    c = db.conn()
    c.execute("UPDATE approvals SET status='pending' WHERE approval_id IN ('AP001','AP002')")
    c.commit()
    c.close()


def status(aid):
    return db.rows("SELECT status FROM approvals WHERE approval_id = ?", (aid,))[0]["status"]


def decide(who, aid, decision="approved"):
    return tools.decide_approval(who, aid, decision, "conv1", AS_OF)


def test_the_approver_can_approve_and_it_is_audited(pending):
    r = decide("E006", "AP001")
    assert r["replayed"] is False and status("AP001") == "approved" and status("AP002") == "pending"
    ev = db.rows("SELECT event_type, actor_employee_id FROM audit_log WHERE entity_id = 'AP001' ORDER BY event_id DESC")[0]
    assert (ev["event_type"], ev["actor_employee_id"]) == ("approval_approved", "E006")


def test_rejecting_is_audited_as_rejected(pending):
    decide("E011", "AP002", "rejected")
    assert status("AP002") == "rejected"
    assert db.rows("SELECT event_type FROM audit_log WHERE entity_id = 'AP002' ORDER BY event_id DESC")[0]["event_type"] == "approval_rejected"


@pytest.mark.parametrize("who", ["E010", "E004", "E011"])
def test_anyone_but_the_approver_is_refused(pending, who):
    with pytest.raises(PermissionError):
        decide(who, "AP001")
    assert status("AP001") == "pending"


def test_a_needed_approval_cannot_be_decided():
    with pytest.raises(ValueError, match="pending"):
        decide("E006", "AP001")
    assert status("AP001") == "needed"


def test_an_invalid_decision_or_unknown_approval_is_refused(pending):
    with pytest.raises(ValueError):
        decide("E006", "AP001", "maybe")
    with pytest.raises(ValueError):
        decide("E006", "AP999")
    assert status("AP001") == "pending"


def test_the_same_decision_twice_replays_and_writes_nothing(pending):
    decide("E006", "AP001")
    n = len(db.rows("SELECT 1 FROM audit_log"))
    r = decide("E006", "AP001")
    assert r["replayed"] is True and len(db.rows("SELECT 1 FROM audit_log")) == n


def test_a_decision_cannot_be_flipped(pending):
    decide("E006", "AP001")
    with pytest.raises(ValueError, match="already"):
        decide("E006", "AP001", "rejected")
    assert status("AP001") == "approved"


def test_read_scope_cannot_decide_through_the_mcp_identity_check(pending):
    async def go():
        async with connect(mcp._mcp_server) as s:
            box = await Toolbox(s, "E006").load()
            box.ctx = {"as_of": AS_OF, "conversation_id": "c1", "request_id": "c1:1"}
            try:
                await box.call("decide_approval", {"approval_id": "AP001", "decision": "approved"})
            except RuntimeError as e:
                return str(e)
            return ""
    assert "write scope" in asyncio.run(go())
    assert status("AP001") == "pending"


def test_write_scope_decides_through_mcp(pending):
    async def go():
        async with connect(mcp._mcp_server) as s:
            box = await Toolbox(s, "E006").load()
            box.ctx = {"as_of": AS_OF, "conversation_id": "c1", "request_id": "c1:1"}
            return await box.call("decide_approval", {"approval_id": "AP001", "decision": "approved"}, scope="write")
    assert asyncio.run(go())[0]["entity_id"] == "AP001" and status("AP001") == "approved"


def test_a_rejected_approval_blocks_release(pending):
    decide("E006", "AP001")
    decide("E011", "AP002", "rejected")
    ok, rows = tools.gate.approvals_recorded(db.conn(), "AR001")
    assert not ok and ("AP002", "rejected") in rows
    txt = graph.resume_text("AR001", {"released": False, "approvals": {"AP001": "approved", "AP002": "rejected"}})
    assert "rejected" in txt and "AP002" in txt and "still waiting" not in txt and "Nothing" in txt


def test_list_my_approvals_returns_only_the_callers_pending_ones(pending):
    mine = tools.list_my_approvals("E006")
    assert [a["approval_id"] for a in mine if a["request_id"] == "AR001"] == ["AP001"]
    assert all(a["status"] == "pending" for a in mine)
    a = next(a for a in mine if a["approval_id"] == "AP001")
    assert a["employee_id"] == "E010" and a["system_name"] == "Webex" and a["decision_reason"]
    assert tools.list_my_approvals("E010") == []


def test_the_model_never_sees_the_new_tools():
    assert "decide_approval" in WRITE_TOOLS and "list_my_approvals" not in READ_TOOLS
    from brain.graph.plan import TurnPlan
    assert "decide_approval" not in select_tools(TurnPlan(intent="access_request", requires_tools=True), gate_open=True)[1]


def test_the_ui_renders_the_approver_queue_and_the_resume_button(pending, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from brain import agent
    monkeypatch.setattr(agent, "list_my_approvals", lambda c, a: tools.list_my_approvals(c))
    seen = []
    monkeypatch.setattr(agent, "decide_approval", lambda c, aid, d, a: seen.append((c, aid, d)) or decide(c, aid, d))
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "scripts" / "ui.py"), default_timeout=30).run()
    at.sidebar.selectbox[0].select("E006").run()
    assert not at.exception and [b.label for b in at.sidebar.button if b.label in ("Approve", "Reject")] == ["Approve", "Reject"] * 2  # AP001 and the seeded AP004
    at.sidebar.button(key="approved-AP001").click().run()
    assert seen == [("E006", "AP001", "approved")] and status("AP001") == "approved"
    at.session_state["paused"] = True
    assert "Check approvals and release" in [b.label for b in at.run().button]
