import sys
import uuid
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from langfuse import get_client  # noqa: E402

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
