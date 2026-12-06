import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from brain import agent, config
from server import db

ROOT = Path(__file__).resolve().parent.parent
AS_OF = "2026-07-01T12:00:00Z"
RACHEL = "I joined Customer Success and need Webex access. Webex says my account is not licensed."
PLAN = json.dumps({"intent": "access_request", "requires_tools": True, "system_name": "Webex"})
SUB = '{"tool":"check_software_subscription","args":{"software":"Webex"}}'


@pytest.fixture
def http_server(fresh_db, monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = {**os.environ, "MCP_PORT": str(port), "BRAIN_DB_PATH": str(fresh_db), "LANGFUSE_TRACING_ENABLED": "false"}
    proc = subprocess.Popen([sys.executable, str(ROOT / "tests" / "_http_server.py")], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            if proc.poll() is not None:
                pytest.fail("the MCP test server did not start")
            time.sleep(0.2)
    url = f"http://127.0.0.1:{port}/mcp"
    monkeypatch.setattr(config, "MCP_URL", url)
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def counts():
    return {t: len(db.rows(f"SELECT 1 FROM {t}")) for t in ("tickets", "access_requests", "approvals", "consents")}


def test_the_whole_webex_flow_runs_over_real_http_with_signed_calls(http_server, scripted, tmp_path):
    scripted(PLAN, SUB, '{"done":true}', "Webex is over its limit.")
    before = counts()
    r = asyncio.run(agent.ahandle_turn("E010", "UG_REGULAR", "http1", RACHEL, AS_OF, checkpoint_path=tmp_path / "ck.db"))
    assert r.status == "pending" and r.extra["paused"]
    after = counts()
    assert (after["tickets"], after["access_requests"], after["approvals"]) == (before["tickets"], before["access_requests"], before["approvals"])
    assert after["consents"] == before["consents"] + 1
    status = {a["approval_id"]: a["status"] for a in db.rows("SELECT approval_id, status FROM approvals")}
    assert status["AP001"] == "pending" and status["AP002"] == "pending"
    mine = asyncio.run(agent.alist_my_approvals("E006", AS_OF))
    assert "AP001" in [a["approval_id"] for a in mine]
    first = asyncio.run(agent.adecide_approval("E006", "AP001", "approved", AS_OF))
    assert first["status"] == "approved"
    waiting = asyncio.run(agent.aresume_pending("E010", "UG_REGULAR", "http1", AS_OF, checkpoint_path=tmp_path / "ck.db"))
    assert waiting.status == "pending" and "AP002" in waiting.answer
    asyncio.run(agent.adecide_approval("E011", "AP002", "approved", AS_OF))
    done = asyncio.run(agent.aresume_pending("E010", "UG_REGULAR", "http1", AS_OF, checkpoint_path=tmp_path / "ck.db"))
    assert done.status == "needs_human" and "No seat has been assigned" in done.answer
    assert db.rows("SELECT status FROM access_requests WHERE request_id = 'AR001'")[0]["status"] == "approved"


def test_a_raw_http_client_is_refused_and_nothing_is_written(http_server):
    async def go():
        async with streamablehttp_client(http_server) as (r, w, _):
            async with ClientSession(r, w) as s:
                await s.initialize()
                read = await s.call_tool("search_documents", {"query": "promotion", "caller_id": "E018"})
                write = await s.call_tool("release_access", {"caller_id": "E004", "request_id": "AR001", "consent_id": "x",
                                                             "conversation_id": "c", "as_of": AS_OF})
                return read, write
    before = counts()
    read, write = asyncio.run(go())
    assert read.isError and write.isError
    assert "identity" in read.content[0].text and "identity" in write.content[0].text
    assert counts() == before
