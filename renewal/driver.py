"""One traced renewal case: the whole story of a run (schedule, internal events, supplier reply, effective-date
schedule) is one Langfuse trace, even though each stage is a separate entry-point call that could be a separate process."""
from langfuse import get_client, observe, propagate_attributes

import renewal
from renewal.ports import MockNotifier, MockProvider

D1, D3, D21 = "2026-07-01T12:00:00Z", "2026-07-03T13:00:00Z", "2026-07-21T12:00:00Z"
EVENTS = ("IA-WEBEX-APPROVE-001", "FC-WEBEX-CLEAR-001", "SR-WEBEX-REVIEW-001")


@observe(name="renewal.case")
def run_case(db_path, fixture_id: str, environment: str | None = None) -> dict:
    n, p, lf = MockNotifier(db_path), MockProvider(db_path), get_client()
    run_id = "RR-WEBEX-2026"
    lf.update_current_span(input={"fixture_id": fixture_id, "as_of": D1}, metadata={"case_id": fixture_id, "run_id": run_id})
    trace_id = lf.get_current_trace_id() or ""
    with propagate_attributes(session_id=f"{run_id}:{fixture_id}", environment=environment, tags=["novaops", "renewal"]):
        renewal.run_schedule(db_path, D1, n, p)
        by_id = {e["event_id"]: e for e in n.events()}
        for eid in EVENTS:
            renewal.handle_event(db_path, by_id[eid], D3, n, p)
        reply = renewal.handle_provider_reply(db_path, D3, n, p, fixture_id=fixture_id)
        renewal.run_schedule(db_path, D21, n, p)
    from renewal import store
    c = store.connect(db_path)
    try:
        run = dict(c.execute("SELECT stage, status, detail FROM renewal_runs WHERE run_id = ?", (run_id,)).fetchone())
    finally:
        c.close()
    lf.update_current_span(output={"reply": reply, "run": run})
    return {"item": fixture_id, "trace_id": trace_id, "status": run["status"], "stage": run["stage"], "verdict": reply["verdict"]}
