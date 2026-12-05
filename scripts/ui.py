import sys
import uuid
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from langfuse import get_client  # noqa: E402

from brain import agent  # noqa: E402
from brain.agent import handle_turn  # noqa: E402

from server import people  # noqa: E402

st.sidebar.caption("Demo only: no login. Pick who you are pretending to be.")
people_by_id = {e["employee_id"]: e for e in people.directory()}
caller = st.sidebar.selectbox("Caller", list(people_by_id), index=list(people_by_id).index("E010") if "E010" in people_by_id else 0,
                              format_func=lambda i: f"{i} {people_by_id[i]['full_name']}")
group = people_by_id[caller]["user_group_id"]
st.sidebar.caption(f"Group: {group}")
AS_OF = st.sidebar.text_input("As of (date used instead of the clock)", "2026-07-01") + "T12:00:00Z"
if st.sidebar.button("New thread"):
    st.session_state.clear()

st.sidebar.subheader("Approvals waiting for you")
try:
    waiting = agent.list_my_approvals(caller, AS_OF)
except Exception as e:  # noqa: BLE001  (MCP server not running: the page still renders)
    waiting = []
    st.sidebar.caption(f"Could not load approvals: {type(e).__name__}")
for a in waiting:
    st.sidebar.write(f"{a['approval_id']}: {a['full_name']} wants {a['system_name']} ({a['request_id']}). {a['decision_reason']}")
    ok, no = st.sidebar.columns(2)
    for col, label, decision in ((ok, "Approve", "approved"), (no, "Reject", "rejected")):
        if col.button(label, key=f"{decision}-{a['approval_id']}"):
            agent.decide_approval(caller, a["approval_id"], decision, AS_OF)
            st.rerun()
if not waiting:
    st.sidebar.caption("None.")

st.session_state.setdefault("thread", f"ui-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("log", [])

for role, text in st.session_state.log:
    st.chat_message(role).write(text)

if q := st.chat_input("Ask the brain"):
    st.chat_message("user").write(q)
    with st.spinner("Thinking..."):
        r = handle_turn(caller, group, st.session_state.thread, q, AS_OF)
    get_client().flush()
    with st.chat_message("assistant"):
        st.write(r.answer)
        with st.expander(f"{r.status} · {r.intent} · {r.scope}"):
            st.write({"tools": r.tool_sequence, "sources": r.sources, "request_id": r.request_id})
    st.session_state.log += [("user", q), ("assistant", r.answer)]
    st.session_state.paused = bool(r.extra.get("paused"))

if st.session_state.get("paused") and st.button("Check approvals and release"):
    with st.spinner("Checking..."):
        r = agent.resume_pending(caller, group, st.session_state.thread, AS_OF)
    get_client().flush()
    st.chat_message("assistant").write(r.answer)
    st.session_state.log.append(("assistant", r.answer))
    st.session_state.paused = r.status == "pending"
