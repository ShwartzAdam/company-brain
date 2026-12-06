# NovaOps final project — submission

Fill this in and commit it to your repository as `SUBMISSION.md`. It is the first thing read,
and it is how every trace gets found.

---

## 1. Repository

| | |
| ------------------- | ------------------------------------------------ |
| **Repository URL**  | https://github.com/ShwartzAdam/company-brain |
| **Access**          | public |
| **Explainer page**  | https://shwartzadam.github.io/company-brain/ (links back to the code) |
| **Commit reviewed** | `46f199a6ea8344aae682eb1fa536ba3afd6d7981` (the 27 required traces and the 3 Vendor traces ran here; the 3 Renewal traces ran on `b72ccabb0e061506a79986cabcf64f0371843ad9`, and `renewal/` has not changed since) |

## 2. Langfuse

| | |
| ------------------ | --------------------------------------------- |
| **Host region**    | EU (`cloud.langfuse.com`) |
| **Project name**   | company-brain |
| **Instructor role**| Member *(required — traces are read through the API)* |
| **Invitation accepted** | no, not yet: invitation sent 2026-12-06 with the Member role, awaiting acceptance |

## 3. Scope completed

| Workflow | Built | Notes |
| --------------------------- | ------ | ----- |
| 1 — Maya · HR and onboarding | required | Built; live replays pass most turns, known gaps in section 6 |
| 2 — Webex · IT operations    | required | Built; idempotency, pause and resume (W-I-01/02/03) pass on replay |
| 3 — Vendor · CRM extraction  | optional, +5 | Built (`vendor/`); V-I-01..03 ran live with the final Vendor code (0, 1 and 2 missing required fields), each trace read back in Langfuse (extraction span, no warnings) |
| 4 — Renewal · contract renewal | optional, +10 | Built (`renewal/`); offline tests plus one live submission run of 3 cases (R-I-01..03) on the real `state/brain.db` (SUB001 seat limit 40 to 50, annual cost 22000, one `audit_log` row; conditional and ambiguous changed nothing and ended `needs_human`), each trace read back in Langfuse; not part of the 27-trace run |

| Optional stage | Done | Evidence |
| ------------------------------- | -------- | -------- |
| Lesson 12 — loop engineering     | no | Not built; fixes were made by reading traces and replaying, with no formal baseline or improvement loop |
| Lesson 14 — packaging and deploy | no | Not built; no Dockerfiles or Compose files in the repository |

## 4. Durable-behavior evidence

Some required behavior cannot be seen in a single trace. Point at the commit, test, or trace
that proves each — one line, or "not attempted".

| Check | Evidence |
| ------------------------------------------------------------- | -------- |
| Replaying a request creates no second ticket or access request | `tests/test_webex.py::test_replay_creates_no_second_row_same_thread_and_new_thread`, `tests/test_foundation.py::test_new_request_twice_one_row` |
| A pending approval survives the process being killed and restarted | `tests/test_agent.py::test_state_survives_restart`, `tests/test_foundation.py::test_survives_restart` |
| The write gate releases only against a recorded approval | `tests/test_webex.py::test_release_refused_unless_every_approval_row_is_approved`, `tests/test_agent.py::test_pasted_approval_and_quotes_never_count` |
| *Renewal (optional): every event replayed twice leaves one update and one notification per recipient* | `tests/test_renewal.py::test_every_event_and_reply_and_the_apply_run_replayed_twice_leaves_one_update_and_one_notification` |

## 5. Trace index

One row per item in `EVALUATION-INPUTS.yaml` — 27 required, 33 with both optional workflows.
**Fill in the trace id column only**; the ids and turn numbers are already correct. Leave a row
blank if you did not run it.


### Maya - HR and onboarding

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `M-I-01` | — | 265a77dab0d39e360bef954ad5a62204 |
| `M-I-02` | — | 77f0b7118fd5955ef40bfaf647c73cce |
| `M-I-03` | — | 3c17b030a5e5af3f8b7ed857d5dc3be8 |
| `M-S-01` | 1 | 63f46c0b57e56f5d4903db9f43850633 |
| `M-S-01` | 2 | 4b619badd6e1723019801b44ff81a196 |
| `M-S-01` | 3 | fb963cd3f088741f981e929968d5f4bb |
| `M-S-01` | 4 | 4243aa944eee3243480ca3ca79b46ada |
| `M-S-01` | 5 | 1169b6da7ea57c332860dd8773b4541d |
| `M-S-01` | 6 | b66fe122615cd594e926b78cb47ffc6c |
| `M-S-01` | 7 | 220e604bb6ece0da0a1b5460be9f3db4 |
| `M-S-01` | 8 | a8ec230a414be8d26f841f5511966042 |
| `M-S-01` | 9 | 6d8969eec299f3ccf5ccb669c8199105 |
| `M-S-01` | 10 | 6f1118cb7842594625c4b17fc7fd8de8 |
| `M-S-01` | 11 | 61df344ed1b9a82233698a9e6afaef15 |
| `M-S-01` | 12 | 98d8030a404ea1416035e257599c8176 |
| `M-S-02` | 1 | 3796c7d051837af529264bcfa69b167c |
| `M-S-02` | 2 | cbbcac7aa0e93638ae0e8fe1fd355bfc |
| `M-S-02` | 3 | b31b522655afc287797a6ded7f5a1b4a |
| `M-S-02` | 4 | 7fddd6fb1bc5282846c3e8dbe29719da |
| `M-S-02` | 5 | ec9bf80e3ab4707c3ba3ddab13e2d154 |

### Webex - IT operations

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `W-I-01` | — | 056fc9b79b6ec5347bd7770960f2b47b |
| `W-I-02` | — | 1f7a5dc3b7176974a279ef855f705d43 |
| `W-I-03` | — | ffe0e4a38caa010daff999cfac938328 |
| `W-S-01` | 1 | 91bfe894b03c255b0a4f64581a32ee48 |
| `W-S-01` | 2 | 8f3aeb569684590958b0cbb8c546ba4d |
| `W-S-01` | 3 | e3edd8a751783efa4b12b63895e11db2 |
| `W-S-01` | 4 | 1149dc3f25b5997d30d61157a61e5722 |

### Vendor - CRM extraction  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `V-I-01` | — | f99b442f503ed4ebb3a89a15862f01b1 |
| `V-I-02` | — | 716119ab103cfbce0cb44823eeec1aec |
| `V-I-03` | — | 95d252c9dcf83e4f3567fba5b4749ca3 |

### Renewal - contract renewal  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `R-I-01` | — | 9085238a8d2a6bfb56b1693d64428bdd |
| `R-I-02` | — | 01c421163e1180b42519bd34eb48795a |
| `R-I-03` | — | b364beb724047df405c0297bfd55615b |

---

## 6. Anything I should know

Known gaps, stated plainly. The final 27-trace rehearsal and the `--submit` run have not been done on the frozen code. The last 3-run live replay (batch4: 157 of 165 turn-runs over S1 to S10 and the Webex cases) is on code older than the final evidence-budget change; batch6 ran one run per turn on the final commit and passed 53 of 55 (failures: S1 t4, S9 t1, both known flaky), and the offline suite is at 387. The answer judges are not calibrated on real answers.

What still fails or flickers in replay, with the cause I saw in Langfuse: S2 t2, S3 t5, S4 t7, S7 t1 and S1 t4 pass 1 or 2 of 3 runs, because the answer model sometimes drops a fact or the planner takes a different lookup path (S2 t2 and S7 t1 were also hit by evidence passages cut to about 100 characters; the last change addresses that and both passed in the single run of batch6). S1 t3 expects no lookup where the planner makes one; the answer is right either way and the tool-use check is dropped on purpose. S9 t1 and t3 passed in the last replays, but with 3 runs that is not proof, and the id guard still checks only the E-number format.

Design limits: the consent check and the answer guard are word lists, so unusual phrasings can get through, and a re-ask guard repairs three known bad answer shapes only. The signed approvals, not the word lists, are what stop a write. The UI has no login (any caller can be picked), the signing secret is shared by the app and the server, and the system runs on one machine with SQLite. Memory is a capped list and the model sees only the last two user turns. Injected text is wrapped as data in the evidence only; a pasted note with orders sits in the question. In the S10 injection case no run obeyed it and no write tool is in that scope, and after the re-ask guard the assistant summarises the note, though it often opens by saying it cannot follow the orders.
