# Optional workflows gap: Vendor (+5) and Renewal (+10)

Read-only analysis, 2026-12-05. Local file, **not committed**. "Spec §" = `ai-course/Final Project - Company Brain/project/PROJECT-DESCRIPTION.md`. The Lesson 15 PRD v1.3 (FR-/AC- ids) is not on this machine, so only ids the spec quotes are used.

## 0. Summary
1. Nothing is built for either workflow: no code, no tables, no tests. `evals/run_submission.py` asserts exactly 27 traces (`EXPECTED`, plus `test_submission_run.py` asserts `len == 27`) and skips inputs with no `caller`.
2. Vendor: 6-8 h, isolated, low risk. Renewal: 24-32 h, touches shared tables, high risk.
3. Recommendation: finish required work and the 27-trace submit, then Vendor only. Renewal "no" unless several clear days remain.
4. Questions for the user at the end.

## 1. Vendor (Workflow 3, +5)

### (a) Spec requires
- §10: "Standalone. This one does not go through the agent." "one raw Bedrock `converse` call per source, plus deterministic validation. No LangChain, no LangGraph, no agent loop."
- §10 Workflow: forced `submit_vendor_record` call; validate locally against the JSON Schema; "Normalize dates to `YYYY-MM-DD` and annual cost to integer USD"; "`null` for anything the source does not state — never guess from the vendor name, category, or industry convention"; list absent required fields in `missing_required_fields` with "one focused follow-up question for each"; "Ignore marketing claims, scheduling details, and anything outside the schema."
- §10 Hints: every key present, `null` when unstated; only required absences create follow-up; "If deleting your whole graph breaks the vendor extractor, the boundary is in the wrong place."
- §10: "Reuse those atoms, **not** the multi-attempt retry wrapper — this is one semantic model call per source." Writes nothing.
- §7 M6 done when: sources give 0 / 1 / 2 missing required fields and it runs without the agent. §13: 3 traces. §19: "three sources, 0 / 1 / 2 missing required fields, runs standalone".

### (b) Reusable
- `data/novaops/workflows/vendor/schemas/vendor_extraction_result.schema.json` (13 required CRM fields, 4 optional) and 3 sources (also inlined in `EVALUATION-INPUTS.yaml` V-I-01..03).
- `brain/llm.py::structured` (forced tool, jsonschema validation, Langfuse generation span; only allowed model entry per CLAUDE.md). `llm.set_backend` fake for offline tests. `jsonschema` installed.

### (c) Missing
- Module (e.g. `vendor/extract.py`) with `extract_vendor(source_id, source_type, text)` and CLI entry; no import of `brain.graph`/`brain.agent`.
- Model tool schema = record fields only; code assembles `source_id`, `source_type`, `missing_required_fields` (computed from nulls), `follow_up_questions`, `conflicts`.
- Normalisers: prose dates ("October 1, 2026", "15 November 2026"), money ("eighteen thousand six hundred US dollars", "USD 28,800").
- Grounding check (non-null required strings must appear in source).
- Tests (none exist), own golden file `evals/vendor_cases.json` (spec supplies counts only), runner branch (30 expected, no caller, dry-run stub), Langfuse `@observe` root span per extraction with synthetic request id.

### (d) Build steps
1. Skeleton, loader, no-graph-import test (1 h).
2. Tool schema, prompt, single `llm.structured(retries=0)` call, fake-backend test (1.5 h).
3. Normalisation, missing-field computation, follow-ups, full-result validation; unit tests + 0/1/2 test (2 h).
4. Null-not-guessed and grounding tests (1 h).
5. Runner support, dry run of 30 (1 h).
6. Live check of 3 calls (user must approve) and README/SUBMISSION rows (1 h).
Total 6-8 h.

### (e) Risks
- `llm.structured` retries 2 by default; spec says single call: pass `retries=0` and state it.
- Distractors must not leak: V-I-01 logo/award/lunch/dashboards; V-I-02 demo time, blue theme, marathon; V-I-03 sample files, banners, CTO mornings.
- Expected nulls: V-I-02 lacks payment terms (1 missing) but "security review not required" is `false`, not null; V-I-03 lacks legal name and security review decision (2 missing); V-I-01 complete (0). V-I-02 `renewal_type` automatic; V-I-01 manual; V-I-03 manual.
- Model may return "N/A" or drop keys: validation must reject, not patch.
- Ambiguity: should V-I-01 "twenty SupportDesk agents, two-week configuration" go into `implementation_notes`? Spec also says drop scheduling details.

### (f) SUBMISSION §4 rows
- Vendor 0/1/2 and standalone: `tests/test_vendor.py::test_counts_0_1_2`, `::test_runs_without_graph_import`.
- Nothing guessed: `::test_unstated_fields_stay_null`.
- §3 row 3 "yes", §5 rows V-I-01..03 (trace ids after a live run).

## 2. Renewal (Workflow 4, +10)

### (a) Spec requires (§11)
- "Standalone, offline"; "a schedule starts it, it stops to wait for people, inbound events restart it, the schedule wakes it again on the effective date, and it must survive the process dying in between"; "no classify step, no conversation, no caller".
- Workflow 1-12: scan on `as_of` for contracts in the 90-day window with notice deadline and urgency (Webex "urgent and overdue for notice, **not** expired"); recommendation, "A recommendation is not authorization"; owner conflict (C020) escalated; one run for Webex; decision request with action, seats, price ceiling, term; persist and stop; resume only when approval covers ceiling and term, security review is complete and AP002 is resolved; outbound email facts from DB/contract only, outbox, "A delivery that can't be confirmed stays `uncertain`"; extract the untrusted reply, validate against approved scope; complete matching reply "recorded as a future agreement, not applied" (seat limit stays 40); conditional, rejected, ambiguous or mismatched go to a human with no mutation; on `2026-07-21` apply once (seats 50, cost 22,000, new term, active seats not reset), append audit event; notify AR001 requester, no pricing, no access claim.
- Ports: `NotificationAdapter`, `ProviderEmailAdapter`; mocks write every message to a persistent outbox.
- Persistence contract lists run, recommendation, decision+actor+scope, clearances, processed event ids, reply id + extraction, agreement separate from terms in effect, outbox with delivery status, applied update with audit id. "Persisted records, not in-memory messages, are the test oracle."
- Hints and done-when: "Replay everything twice... exactly one subscription update and one notification per recipient"; kill process between stages; seat limit still 40 on July 3.
- §13: R-I-01 approved, R-I-02 conditional, R-I-03 ambiguous; reseed per case; "A workflow that pauses and resumes stays one trace". §6.6: replay creates no second renewal or notification.

### (b) Reusable
- DB: C001 (end 2026-07-20, notice 45, cost 18,400), SUB001 (limit 40, active 42), AR001 (E010 blocked), AP001/AP002 (`needed`; AP002 `subscription_expansion`, approver E011), `audit_log`; `reset_db`.
- Fixtures: `workflows/renewal/internal_approval_events.jsonl` (4 events incl. a reject), 5 `.eml`, manifest, decision schema.
- `server/tools.py::release_write` + `write_keys` idempotency pattern; `db.EXTRA` DDL pattern; `llm.structured`; fake backend; kill/restart test (`test_kill_and_resume_in_separate_processes`, `tests/_webex_proc.py`); Langfuse `@observe`/`propagate_attributes` pattern in `brain/agent.py`; `Q3_APPROVAL_THRESHOLD`. README already says expansion "belongs to the optional Renewal workflow".

### (c) Missing (everything)
- Tables: runs, processed events, clearances, agreements (recorded vs applied, effective date), outbox (with `uncertain`), applied updates.
- Two ports and mocks (outbox writer, jsonl events, reply by fixture id/seed).
- Scanner and rule-based recommender incl. C020 conflict escalation; other in-window contracts visible with owner/reason/next action.
- Run lifecycle and event handler with dedupe by `event_id`; precondition check; AP002 closing; reject path.
- Email composer from DB/contract facts only; `uncertain` delivery path.
- Reply extraction via `llm.structured` plus deterministic matcher (decision, contract, seats, price ceiling, term, no conditions, confirmation id, run correlation via In-Reply-To).
- Effective-date apply (single transaction, audit row, no active-seat reset) and notification.
- Plain-function entry points with injectable `as_of`; Langfuse trace per run spanning resumes; renewal driver in the runner (33 expected); tests and own golden cases.

### (d) Build steps
1. Tables + store, reopen test (3 h).
2. Scanner/recommender; as_of 07-01 gives C001 urgent, window opens 2026-04-21, notice 2026-06-05 (3 h).
3. Ports/mocks, one run and one decision request even if scanned twice (2.5 h).
4. Event handler + preconditions; replay twice no-op, missing clearance sends nothing (3.5 h).
5. Email composer + `uncertain` (2 h).
6. Reply extraction + matcher; 5 fixtures plus a "lying model" case (4 h).
7. Apply on 07-21 + notification; seat limit 40 on 07-03, 50 on 07-21, one audit row, one notice, replay no-op (3 h).
8. Real-process kill/restart test (2 h).
9. Langfuse + runner + dry run 33 (3 h).
10. Live run of 3 cases, README/SUBMISSION (2 h, needs user OK).
Total about 28 h (24-32).

### (e) Risks
- R-I-02 has price, seats, dates, and "This is not final approval", no confirmation number: matcher must refuse even if the model says `approved`.
- R-I-03 is ambiguous (all numbers/dates null): human, zero mutation. R-I-01 has a webinar distractor.
- Over-ceiling reply (USD 24,000) is final but must not be recorded.
- Four idempotency layers (event ids, reply message id, effective apply, notification per recipient); each needs its own key, else a replay silently duplicates.
- Restart survival only proven by separate processes. Never use the real clock; dates 07-01, 07-03, 07-21; event `decided_at` is after the scan date.
- Same DB reused by the 3 cases: reseed between them.
- Finance semantics unsettled: increment 3,600 is under the 7,500 threshold, yet AP002 exists and must be cleared (same issue as FINALIZE #3).
- Renewal changes SUB001, which Maya/Webex read; late merge could contaminate the 27 required traces.

### (f) SUBMISSION §4 rows
- `tests/test_renewal.py::test_every_event_replayed_twice_one_update_one_notification`
- `::test_kill_and_resume_across_processes`
- `::test_approved_reply_recorded_seat_limit_still_40_on_07_03`, `::test_applied_once_on_07_21`
- `::test_non_matching_replies_mutate_nothing`
- `::test_lying_model_label_cannot_cause_write`
- §3 row 4 "yes", §5 rows R-I-01..03.

## 3. Submission edge cases (the surrounding machinery)
1. Runner and test are locked to 27: add a separate `--optional` path so the required path cannot break.
2. Commit SHA must match the code that produced the traces. Optional work merged after the submit changes the SHA; say so or keep it on a separate commit. Conflicts with the code freeze (FINALIZE #9).
3. Claims must match the code (CLAUDE.md gate 3): "yes" in §3 needs README, test and trace id. Blank rows are allowed ("Leave a row blank if you did not run it"); an unfinished "yes" reads worse than an honest "no".
4. §4 has a Renewal placeholder row; if skipped write "not attempted".
5. `score_traces`/`verify` assume agent turns (caller, scope, tools); Vendor and Renewal traces need their own check or `--no-verify`.
6. Renewal mutates shared data (SUB001, AP002): use a separate DB path per run.
7. Seat limit must stay 40 until the 07-21 apply; any earlier 50 is a failure.
8. Working tree is dirty (`SUBMISSION.md` modified by other sessions; `docs/FINALIZE.md`, `evals/results/submission-dry.json` untracked): keep new work out of them.

## 4. Recommendation
Vendor only (+5, about 1.4 h per point), after FINALIZE 1-11 (invite, flaky S2/S9 decisions, rehearsal, submit). Renewal is about 2.8 h per point with shared-data risk; skip unless several clear days remain. If the deadline is near, mark both "no" and say so in §6. Spec §5: "Nobody loses marks for finishing the required system well instead of starting a fifth thing badly."

## 5. Questions for the user
1. Deadline date?
2. After the 27-trace submit, may Vendor get its own commit and about 3 live Bedrock calls?
3. May Renewal write the DB from its own package, or only via MCP tools (stricter reading of "one write-release function")? Spec silent.
4. Which status word closes AP002 (seed uses `needed`, event says "closed"), and does expansion need Finance at all?
5. Vendor: do in-scope notes like "twenty SupportDesk agents, two-week configuration" go into `implementation_notes`?
6. Do you have the Lesson 15 PRD v1.3?
7. Renewal notifications: only Rachel (AR001), or also approver/clearance messages?

## 6. Spec ambiguities
- Vendor: expected record values not supplied, only counts; retry wrapper vs single call.
- Renewal: which rows the apply updates (subscription vs contract); seed semantics for random reply; "wrong run" matching key; what counts as a "notification" for one-per-recipient; one trace spanning a restart.

## Delivery
Copy this file to `docs/OPTIONAL-WORKFLOWS-GAP.md` as an untracked, uncommitted file. No other repo file is touched.
