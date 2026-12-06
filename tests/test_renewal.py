import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import renewal  # noqa: E402
from renewal.dry import APPROVED, Honest  # noqa: E402
from brain import config, llm  # noqa: E402
from renewal import scan, store  # noqa: E402
from renewal.ports import Email, MockNotifier, MockProvider  # noqa: E402
from server import db  # noqa: E402

pytestmark = pytest.mark.skipif(not config.DATASET_ROOT.exists(), reason="data/ (the dataset copy) is not committed")
D1, D3, D20, D21 = "2026-07-01T12:00:00Z", "2026-07-03T13:00:00Z", "2026-07-20T12:00:00Z", "2026-07-21T12:00:00Z"
PROC = Path(__file__).with_name("_renewal_proc.py")
ALL = ("IA-WEBEX-APPROVE-001", "FC-WEBEX-CLEAR-001", "SR-WEBEX-REVIEW-001")
REPLIES = ("webex_renewal_conditional", "webex_renewal_rejected", "webex_renewal_ambiguous", "webex_renewal_over_ceiling")


class World:
    def __init__(self, path, delivery="sent"):
        self.db, self.n, self.p = path, MockNotifier(path), MockProvider(path, delivery)
        self.ev = {e["event_id"]: e for e in self.n.events()}

    def schedule(self, as_of=D1):
        return renewal.run_schedule(self.db, as_of, self.n, self.p)

    def event(self, eid, as_of=D3):
        return renewal.handle_event(self.db, self.ev[eid], as_of, self.n, self.p)

    def reply(self, fixture, as_of=D3, **kw):
        return renewal.handle_provider_reply(self.db, as_of, self.n, self.p, fixture_id=fixture, **kw)

    def go(self):   # schedule + the three internal events
        self.schedule()
        for e in ALL:
            self.event(e)

    def q(self, sql, args=()):
        c = sqlite3.connect(self.db)
        try:
            return c.execute(sql, args).fetchall()
        finally:
            c.close()

    def n_out(self, kind, recipient=None):
        return self.q("SELECT count(*) FROM renewal_outbox WHERE kind = ? AND recipient LIKE ?", (kind, recipient or "%"))[0][0]

    def sub(self):
        return self.q("SELECT seat_limit, active_seats, annual_cost, renewal_date FROM software_subscriptions WHERE subscription_id='SUB001'")[0]

    def business(self):   # everything a rejected reply must leave alone
        return (self.sub(), self.q("SELECT * FROM contracts ORDER BY 1"), self.q("SELECT * FROM audit_log ORDER BY 1"),
                self.q("SELECT * FROM renewal_agreements"), self.q("SELECT * FROM access_requests ORDER BY 1"))

    def run(self):
        return self.q("SELECT stage, status, detail FROM renewal_runs")[0]


@pytest.fixture
def w(tmp_path):
    llm.set_backend(Honest())
    return World(tmp_path / "renewal.db")


# --- scan -----------------------------------------------------------------------------------------------------------
def test_scan_on_july_1_webex_is_urgent_overdue_not_expired_and_everything_else_stays_visible(w):
    out = w.schedule()
    cases = {k["contract_id"]: k for k in out["cases"]}
    c1 = cases["C001"]
    assert (c1["window_opens"], c1["notice_deadline"], c1["urgent"], c1["notice_overdue"], c1["expired"]) == \
           ("2026-04-21", "2026-06-05", True, True, False)
    assert c1["recommendation"] == "expand" and c1["scope"] == {
        "action": "expand", "seat_limit": 50, "max_annual_cost_usd": 22000, "term_start_date": "2026-07-21", "term_end_date": "2027-07-20"}
    assert cases["C020"]["recommendation"] == "escalate" and cases["C020"]["owner_conflict"] and cases["C020"]["owner"] == "Customer Success"
    assert "C005" not in cases and len(cases) >= 3
    rows = w.q("SELECT contract_id, owner, reason, next_action, run_id FROM renewal_cases")
    assert {r[0] for r in rows} == set(cases) and all(r[1] and r[2] and r[3] for r in rows)
    assert [r[4] for r in rows if r[4]] == ["RR-WEBEX-2026"]   # only Webex runs end to end


def test_schedule_twice_one_run_one_decision_request_with_the_exact_scope(w):
    w.schedule(), w.schedule()
    assert w.q("SELECT count(*) FROM renewal_runs")[0][0] == 1 and w.n_out("decision_request", "E006") == 1
    body = w.q("SELECT body FROM renewal_outbox WHERE kind = 'decision_request'")[0][0]
    assert "50 seats" in body and "USD 22000" in body and "2026-07-21 to 2027-07-20" in body and "not an authorization" in body
    assert w.run()[:2] == ("awaiting_internal", "pending")


def test_renewal_tables_are_in_their_own_database_not_the_shared_one(w):
    w.schedule()
    shared = {r[0] for r in sqlite3.connect(config.DB_PATH).execute("SELECT name FROM sqlite_master")}
    assert "renewal_runs" not in shared and str(w.db) != str(config.DB_PATH)


def test_renewal_does_not_import_the_agent_or_the_graph():
    code = "import sys, renewal; print(any(m.startswith(('brain.graph', 'brain.agent')) for m in sys.modules))"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=PROC.parent.parent,
                       env={**os.environ, "CONSENT_SECRET": "x", "LANGFUSE_TRACING_ENABLED": "false"})
    assert r.stdout.strip() == "False", r.stderr


# --- preconditions --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("given", [(), ("IA-WEBEX-APPROVE-001",), ("IA-WEBEX-APPROVE-001", "FC-WEBEX-CLEAR-001"),
                                   ("IA-WEBEX-APPROVE-001", "SR-WEBEX-REVIEW-001"), ("FC-WEBEX-CLEAR-001", "SR-WEBEX-REVIEW-001")])
def test_a_missing_precondition_sends_nothing_to_the_supplier(w, given):
    w.schedule()
    for e in given:
        w.event(e)
    assert w.n_out("provider_request") == 0 and w.run()[0] == "awaiting_internal" and w.run()[2].startswith("waiting for")


def test_all_three_preconditions_send_exactly_one_provider_email_from_db_facts(w):
    w.go()
    assert w.n_out("provider_request") == 1 and w.run()[0] == "awaiting_provider_reply"
    sub, body = w.q("SELECT delivery_status, body FROM renewal_outbox WHERE kind = 'provider_request'")[0]
    assert sub == "sent"
    for fact in ("40 seats", "USD 18400", "2026-07-20", "45 days", "50 seats", "USD 22000", "2026-07-21 to 2027-07-20",
                 "<RR-WEBEX-2026@novaops.example>", "Cancel or renew according to notice period"):
        assert fact in body, fact
    assert w.q("SELECT status FROM approvals WHERE approval_id = 'AP002'") == [("cleared",)]


def test_rejection_keeps_the_case_with_a_human_and_nothing_goes_to_the_supplier(w):
    w.schedule()
    before = w.business()
    w.event("IA-WEBEX-REJECT-001"), w.event("FC-WEBEX-CLEAR-001"), w.event("SR-WEBEX-REVIEW-001")
    assert w.run()[1] == "needs_human" and w.n_out("provider_request") == 0
    assert w.event("IA-WEBEX-APPROVE-001")["outcome"] == "ignored" and w.n_out("provider_request") == 0
    assert w.business()[1] == before[1] and w.sub() == before[0]


def test_events_from_the_wrong_actor_are_refused_and_change_nothing(w):
    w.schedule()
    for eid, actor in (("IA-WEBEX-APPROVE-001", "E007"), ("FC-WEBEX-CLEAR-001", "E006"), ("SR-WEBEX-REVIEW-001", "E010")):
        r = renewal.handle_event(w.db, {**w.ev[eid], "actor_employee_id": actor}, D3, w.n, w.p)
        assert r["outcome"] == "rejected", eid
    assert w.q("SELECT status FROM approvals WHERE approval_id = 'AP002'") == [("needed",)]
    assert w.q("SELECT count(*) FROM renewal_decisions")[0][0] == 0 and w.q("SELECT count(*) FROM renewal_clearances")[0][0] == 0


def test_an_approval_that_does_not_cover_ceiling_and_term_does_not_resume(w):
    w.schedule()
    bad = {**w.ev["IA-WEBEX-APPROVE-001"], "approved_scope": {**w.ev["IA-WEBEX-APPROVE-001"]["approved_scope"],
                                                               "term_end_date": "2027-12-31", "max_annual_cost_usd": None}}
    renewal.handle_event(w.db, bad, D3, w.n, w.p)
    w.event("FC-WEBEX-CLEAR-001"), w.event("SR-WEBEX-REVIEW-001")
    assert w.n_out("provider_request") == 0 and "approval_covers_ceiling_and_term" in w.run()[2]


def test_an_event_for_a_run_that_does_not_exist_yet_writes_nothing_and_can_be_redelivered(w):
    assert w.event("IA-WEBEX-APPROVE-001")["outcome"] == "unknown_run"
    w.schedule()
    assert w.q("SELECT count(*) FROM renewal_events")[0][0] == 0
    assert w.event("IA-WEBEX-APPROVE-001")["outcome"] == "applied"


def test_uncertain_delivery_is_never_reported_as_sent(tmp_path):
    llm.set_backend(Honest())
    x = World(tmp_path / "u.db", delivery="uncertain")
    x.go()
    assert x.q("SELECT delivery_status FROM renewal_outbox WHERE kind = 'provider_request'") == [("uncertain",)]
    assert "uncertain" in x.run()[2] and "sent" not in x.run()[2].replace("not confirmed sent", "")


# --- the provider reply ---------------------------------------------------------------------------------------------
def test_approved_reply_is_recorded_not_applied_seat_limit_still_40_on_july_3(w):
    w.go()
    before = w.business()
    r = w.reply("webex_renewal_approved")
    assert r["verdict"] == "record"
    assert w.q("SELECT confirmation_id, seat_limit, annual_cost_usd, term_start, term_end, status FROM renewal_agreements") == [
        ("RX-WEBEX-2026-8841", 50, 22000, "2026-07-21", "2027-07-20", "confirmed_awaiting_effective_date")]
    assert w.sub() == (40, 42, 18400, "2026-07-20") == before[0]          # terms in effect: unchanged
    assert w.business()[1:3] == before[1:3] and w.business()[4] == before[4]
    assert w.n_out("blocker_changed") == 0
    assert w.run() == ("agreement_recorded", "pending", "confirmed, awaiting effective date 2026-07-21")
    w.schedule("2026-07-10T12:00:00Z"), w.schedule(D20)                    # schedule before the effective date: still nothing
    assert w.sub()[0] == 40 and w.n_out("blocker_changed") == 0


@pytest.mark.parametrize("fixture, reason, owner", [
    ("webex_renewal_conditional", "conditional", "E006"), ("webex_renewal_rejected", "rejected", "E006"),
    ("webex_renewal_ambiguous", "ambiguous", "E006"), ("webex_renewal_over_ceiling", "over_ceiling", "E011")])
def test_non_matching_replies_mutate_nothing_name_reason_and_owner_and_are_idempotent(w, fixture, reason, owner):
    w.go()
    before, model = w.business(), llm._get()
    r = w.reply(fixture)
    assert r["verdict"] == "human" and r["reason"].startswith(reason) and r["next_owner"] == owner
    again = w.reply(fixture)
    assert again["replayed"] is True and model.calls == 1                  # replay: no second extraction either
    assert w.business() == before and w.sub()[0] == 40
    assert w.n_out("needs_human", owner) == 1 and w.run()[1] == "needs_human" and reason in w.run()[2]
    w.schedule(D21)
    assert w.sub()[0] == 40 and w.n_out("blocker_changed") == 0           # nothing is ever applied on the effective date either


def test_a_rejection_does_not_cancel_the_current_contract(w):
    w.go()
    w.reply("webex_renewal_rejected")
    assert w.q("SELECT status, end_date FROM contracts WHERE contract_id = 'C001'") == [("active", "2026-07-20")]


@pytest.mark.parametrize("lie, why", [
    # the conditional email, labelled 'approved' with a made-up confirmation number
    ({"Proposed C001 renewal": {**APPROVED, "confirmation_id": "RX-WEBEX-2026-0001"}}, "conditional"),
    # labelled 'approved', every field filled, no conditions, no confirmation
    ({"Proposed C001 renewal": {**APPROVED, "confirmation_id": None, "missing_fields": ["confirmation_id"]}}, "conditional"),
    # the ambiguous email, labelled 'approved' with invented numbers
    ({"Re: Webex renewal discussion": APPROVED}, "ungrounded"),
    # the over-ceiling email, lying that the price is 22,000
    ({"revised pricing": {**APPROVED, "confirmation_id": "RX-WEBEX-2026-8852"}}, "ungrounded"),
    # the approved email, but the model says the confirmation id is something else
    ({"Confirmed: C001 renewal and 50-seat": {**APPROVED, "confirmation_id": "RX-0000"}}, "ungrounded")])
def test_lying_model_label_cannot_cause_a_write(w, lie, why):
    fixture = {"Proposed C001": "webex_renewal_conditional", "Re: Webex": "webex_renewal_ambiguous",
               "revised pricing": "webex_renewal_over_ceiling", "Confirmed": "webex_renewal_approved"}
    fx = next(v for k, v in fixture.items() if k in next(iter(lie)))
    w.go()
    llm.set_backend(Honest(lie))
    before = w.business()
    r = w.reply(fx)
    assert r["verdict"] == "human" and why in r["reason"] and w.business() == before
    assert w.q("SELECT count(*) FROM renewal_agreements")[0][0] == 0


def test_a_reply_to_another_run_or_before_the_preconditions_writes_nothing(w):
    w.schedule()
    before = w.business()
    r = w.reply("webex_renewal_approved")                                  # supplier answered before we asked
    assert r["verdict"] == "human" and "wrong_stage" in r["reason"] and w.business() == before
    w.event("IA-WEBEX-APPROVE-001"), w.event("FC-WEBEX-CLEAR-001"), w.event("SR-WEBEX-REVIEW-001")

    class Stray(MockProvider):
        def fetch_reply(self, fixture_id=None, seed=None):
            m = super().fetch_reply(fixture_id)
            return Email(m.fixture_id, "<stray-1@x>", "<RR-OTHER-2026@novaops.example>", m.subject, m.body)
    r = renewal.handle_provider_reply(w.db, D3, w.n, Stray(w.db), fixture_id="webex_renewal_approved")
    assert r["verdict"] == "human" and "wrong_run" in r["reason"] and r["next_owner"] == "E006"
    assert w.q("SELECT count(*) FROM renewal_agreements")[0][0] == 0 and llm._get().calls == 0


def test_a_second_valid_reply_after_recording_cannot_overwrite_the_agreement(w):
    w.go()
    w.reply("webex_renewal_approved")
    r = w.reply("webex_renewal_over_ceiling")
    assert r["verdict"] == "human" and "wrong_stage" in r["reason"]
    assert w.q("SELECT annual_cost_usd FROM renewal_agreements") == [(22000,)]


def test_mock_reply_selection_by_fixture_id_or_seed_is_deterministic(w):
    assert w.p.fetch_reply("webex_renewal_rejected").fixture_id == "webex_renewal_rejected"
    assert {w.p.fetch_reply(seed=7).fixture_id for _ in range(5)} == {w.p.fetch_reply(seed=7).fixture_id}
    assert len(w.n.events()) == 4


# --- apply on the effective date ------------------------------------------------------------------------------------
def test_applied_once_on_july_21_with_one_audit_row_and_one_notice_without_pricing_or_a_grant(w):
    w.go()
    w.reply("webex_renewal_approved")
    audit = w.q("SELECT count(*) FROM audit_log")[0][0]
    w.schedule(D21)
    assert w.sub() == (50, 42, 22000, "2027-07-20")                        # active seats not reset
    assert w.q("SELECT start_date, end_date, annual_cost FROM contracts WHERE contract_id = 'C001'") == [("2026-07-21", "2027-07-20", 22000)]
    assert w.q("SELECT count(*) FROM audit_log")[0][0] == audit + 1
    ev = w.q("SELECT event_id FROM audit_log WHERE event_type = 'renewal_applied'")
    assert len(ev) == 1 and w.q("SELECT audit_event_id FROM renewal_applied") == ev
    assert w.run()[:2] == ("applied", "completed")
    to_rachel = w.q("SELECT body, recipient FROM renewal_outbox WHERE kind = 'blocker_changed'")
    assert len(to_rachel) == 1 and to_rachel[0][1] == "E010"
    body = to_rachel[0][0]
    assert "AR001" in body and "USD" not in body and "22" not in body and "granted" not in body.lower() and "available" not in body.lower()
    assert w.q("SELECT status FROM access_requests WHERE request_id = 'AR001'") == [("blocked",)]   # a notice is not a grant


def test_every_event_and_reply_and_the_apply_run_replayed_twice_leaves_one_update_and_one_notification(w):
    w.schedule(), w.schedule()
    for e in ALL:
        assert w.event(e)["replayed"] is False
        assert w.event(e)["replayed"] is True
    w.reply("webex_renewal_approved"), w.reply("webex_renewal_approved")
    w.schedule(D21), w.schedule(D21), w.schedule("2026-07-22T12:00:00Z")
    one = lambda sql: w.q(sql)[0][0]  # noqa: E731
    assert one("SELECT count(*) FROM renewal_runs") == 1 and one("SELECT count(*) FROM renewal_decisions") == 1
    assert one("SELECT count(*) FROM renewal_clearances") == 2 and one("SELECT count(*) FROM renewal_events") == 3
    assert one("SELECT count(*) FROM renewal_agreements") == 1 and one("SELECT count(*) FROM renewal_replies") == 1
    assert one("SELECT count(*) FROM renewal_applied") == 1
    assert one("SELECT count(*) FROM audit_log WHERE event_type = 'renewal_applied'") == 1
    assert one("SELECT count(*) FROM audit_log WHERE event_type = 'approval_cleared'") == 1
    assert w.n_out("blocker_changed", "E010") == 1 and w.n_out("provider_request") == 1 and w.n_out("decision_request") == 1
    assert w.sub() == (50, 42, 22000, "2027-07-20")


def test_a_later_scan_does_not_notify_new_blocked_requests_after_the_run_completed(w):
    w.go()
    w.reply("webex_renewal_approved")
    w.schedule(D21)
    c = sqlite3.connect(w.db)
    c.execute("INSERT INTO access_requests VALUES ('AR900','E011','S001','standard_user','x','blocked','E006','2026-07-22T00:00:00Z','x')")
    c.commit(), c.close()
    w.schedule("2026-07-23T12:00:00Z")
    assert w.n_out("blocker_changed") == 1


# --- separate processes ---------------------------------------------------------------------------------------------
def _proc(stage, db_path, arg, as_of, **env):
    r = subprocess.run([sys.executable, str(PROC), stage, str(db_path), arg, as_of], capture_output=True, text=True,
                       env={**os.environ, **env}, cwd=PROC.parent.parent)
    return r.returncode, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "", r.stderr


def test_kill_and_resume_across_processes(tmp_path):
    path = tmp_path / "kill.db"
    x = World(path)
    assert _proc("schedule", path, "-", D1)[0] == 0                        # process 1 dies after the schedule
    assert x.n_out("decision_request") == 1 and x.run()[0] == "awaiting_internal"
    for e in ALL:                                                           # a fresh process per injected event
        assert _proc("event", path, e, D3)[0] == 0
    assert x.n_out("provider_request") == 1 and x.run()[0] == "awaiting_provider_reply"
    assert _proc("reply", path, "webex_renewal_approved", D3)[0] == 0
    assert x.sub()[0] == 40 and x.run()[0] == "agreement_recorded"          # seat limit still 40 on July 3
    code, _, _ = _proc("schedule", path, "-", D21, CRASH="notify")          # killed between the apply and the notice
    assert code == 9 and x.sub() == (50, 42, 22000, "2027-07-20") and x.n_out("blocker_changed") == 0
    assert x.run()[:2] == ("applied", "pending")
    assert _proc("schedule", path, "-", D21)[0] == 0                        # restart heals the notice
    assert _proc("schedule", path, "-", D21)[0] == 0 and _proc("event", path, ALL[0], D21)[0] == 0
    assert x.n_out("blocker_changed", "E010") == 1 and x.run()[:2] == ("applied", "completed")
    assert x.q("SELECT count(*) FROM audit_log WHERE event_type = 'renewal_applied'")[0][0] == 1
    assert x.n_out("provider_request") == 1 and x.n_out("decision_request") == 1


def test_scan_window_and_urgency_rules_on_their_own():
    assert scan.WINDOW_DAYS == 90 and scan.URGENT_DAYS == 45 and store.day(D1) == "2026-07-01"


def test_the_optional_driver_runs_three_cases_one_trace_each_and_leaves_the_required_27_alone(tmp_path):
    from renewal import driver
    llm.set_backend(Honest())
    sys.path.insert(0, str(PROC.parent.parent / "evals"))
    import run_submission as rs
    rows = [driver.run_case(tmp_path / f"{i}.db", fx) for i, fx in enumerate(rs.RENEWAL_CASES)]
    assert [(r["item"], r["status"], r["verdict"]) for r in rows] == [
        ("webex_renewal_approved", "completed", "record"), ("webex_renewal_conditional", "needs_human", "human"),
        ("webex_renewal_ambiguous", "needs_human", "human")]
    assert rs.EXPECTED == {"maya": 20, "webex": 7} and "renewal" not in rs.REQUIRED


# --- audit fixes (issue #57) ----------------------------------------------------------------------------------------
def test_a_reject_after_the_approve_blocks_until_the_supplier_email_has_gone_out(w):
    w.schedule()
    w.event("IA-WEBEX-APPROVE-001"), w.event("FC-WEBEX-CLEAR-001"), w.event("SR-WEBEX-REVIEW-001", D3)
    assert w.n_out("provider_request") == 1   # sent: too late to revoke, the late reject is ignored
    assert w.event("IA-WEBEX-REJECT-001")["outcome"] == "ignored" and w.n_out("provider_request") == 1


def test_a_reject_arriving_before_the_preconditions_complete_revokes_the_approval(w):
    w.schedule()
    w.event("IA-WEBEX-APPROVE-001")
    assert w.event("IA-WEBEX-REJECT-001")["outcome"] == "applied"
    w.event("FC-WEBEX-CLEAR-001"), w.event("SR-WEBEX-REVIEW-001")
    assert w.run()[1] == "needs_human" and w.n_out("provider_request") == 0
    assert w.event("IA-WEBEX-REJECT-001")["replayed"] and w.event("IA-WEBEX-APPROVE-001")["replayed"]
    assert w.run()[1] == "needs_human" and w.n_out("provider_request") == 0


def test_decision_request_states_the_increment_against_the_q3_threshold(w):
    w.schedule()
    body = w.q("SELECT body FROM renewal_outbox WHERE kind = 'decision_request'")[0][0]
    assert "USD 3600" in body and f"USD {config.Q3_APPROVAL_THRESHOLD}" in body and "below it" in body and "AP002" not in body


def test_an_increment_over_the_threshold_needs_finance_even_without_an_open_approval_row(w):
    w.schedule()
    c = sqlite3.connect(w.db)
    c.execute("DELETE FROM approvals WHERE request_type = 'subscription_expansion'")
    c.execute("UPDATE contracts SET annual_cost = 10000 WHERE contract_id = 'C001'")   # increment 12,000 > 7,500
    c.commit(), c.close()
    w.event("IA-WEBEX-APPROVE-001"), w.event("SR-WEBEX-REVIEW-001")
    assert w.n_out("provider_request") == 0 and "finance_approval" in w.run()[2]


def test_ambiguous_renewal_terms_are_escalated_to_finance_not_renewed_as_is(w):
    cases = {k["contract_id"]: k for k in w.schedule()["cases"]}
    k = cases["C017"]
    assert k["recommendation"] == "escalate" and "Finance" in k["next_action"] and "Ambiguous" in k["reason"]


# --- AC-11: a reviewer can tell the seven things apart, each with its evidence --------------------------------------
def test_ac11_each_stage_of_the_webex_case_is_a_separate_recorded_fact(w):
    w.go()
    w.reply("webex_renewal_approved")
    w.schedule(D21)
    recommendation = w.q("SELECT recommendation, rationale, proposed_scope FROM renewal_runs")[0]     # the system's view
    approval = w.q("SELECT decision, actor_id, approved_scope FROM renewal_decisions")[0]              # a human's decision
    clearances = {r[0] for r in w.q("SELECT kind FROM renewal_clearances")}                            # specialist clearances
    sent = w.q("SELECT body FROM renewal_outbox WHERE kind = 'provider_request'")                      # the request actually sent
    agreement = w.q("SELECT confirmation_id, status FROM renewal_agreements")[0]                       # the supplier's confirmation
    applied = w.q("SELECT before, after FROM renewal_applied")[0]                                      # the effective change
    notice = w.q("SELECT recipient FROM renewal_outbox WHERE kind = 'blocker_changed'")                # the communication
    assert recommendation[0] == "expand" and recommendation[1] and recommendation[2]
    assert all(approval) and clearances == {"finance", "security"} and len(sent) == 1
    assert agreement[0] == "RX-WEBEX-2026-8841" and notice == [("E010",)]
    assert applied[0] != applied[1]                                                                    # before and after kept


def test_the_decision_request_uses_the_configured_channel(w, monkeypatch):
    monkeypatch.setenv("RENEWAL_CHANNEL", "whatsapp")
    w.schedule()
    assert w.q("SELECT channel FROM renewal_outbox WHERE kind = 'decision_request'") == [("whatsapp",)]
    monkeypatch.setenv("RENEWAL_CHANNEL", "pager")
    with pytest.raises(ValueError):
        renewal.flow.channel()


def test_an_uncertain_supplier_email_is_retried_and_only_then_reported_sent(tmp_path):
    llm.set_backend(Honest())
    x = World(tmp_path / "u.db", delivery="uncertain")
    x.go()
    assert x.q("SELECT delivery_status FROM renewal_outbox WHERE kind = 'provider_request'") == [("uncertain",)]
    x.schedule(D20)
    assert x.q("SELECT delivery_status FROM renewal_outbox WHERE kind = 'provider_request'") == [("uncertain",)]   # still not confirmed
    x.p.delivery = "sent"
    x.schedule(D20), x.schedule(D20)
    assert x.q("SELECT delivery_status FROM renewal_outbox WHERE kind = 'provider_request'") == [("sent",)]
    assert x.n_out("provider_request") == 1 and x.run()[2] == "waiting for the provider reply"


def test_other_cases_name_the_security_review_and_the_run_keeps_its_trace_id(w):
    cases = {k["contract_id"]: k for k in w.schedule()["cases"]}
    assert "security review" in cases["C019"]["next_action"] or cases["C019"]["recommendation"] == "escalate"
    assert w.q("SELECT trace_id FROM renewal_runs")[0][0] is not None
