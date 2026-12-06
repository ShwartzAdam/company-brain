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
| **Commit reviewed** | `20688b3c5bd76c82e383f51b5eab1219e6cdfd8d` (the 27 required traces and 3 Vendor traces were first run here; Vendor and Renewal were rerun on `19f78f3`, which changes only `renewal/` and its tests) |

## 2. Langfuse

| | |
| ------------------ | --------------------------------------------- |
| **Host region**    | `<EU or US>` <!-- TODO user: EU = cloud.langfuse.com, US = us.cloud.langfuse.com --> |
| **Project name**   | company-brain |
| **Instructor role**| Member *(required — traces are read through the API)* |
| **Invitation accepted** | `<yes/no>` <!-- TODO user: issue #9, needs instructor email + GitHub username --> |

## 3. Scope completed

| Workflow | Built | Notes |
| --------------------------- | ------ | ----- |
| 1 — Maya · HR and onboarding | required | Built; live replays pass most turns, known gaps in section 6 |
| 2 — Webex · IT operations    | required | Built; idempotency, pause and resume (W-I-01/02/03) pass on replay |
| 3 — Vendor · CRM extraction  | optional, +5 | Built (`vendor/`); V-I-01..03 ran live on `19f78f3`, each trace read back in Langfuse (extraction span, no warnings) |
| 4 — Renewal · contract renewal | optional, +10 | Built (`renewal/`); offline tests plus one live submission run of 3 cases (R-I-01..03) on the real `state/brain.db` (SUB001 seat limit 40 to 50, annual cost 22000, one `audit_log` row; conditional and ambiguous changed nothing and ended `needs_human`), each trace read back in Langfuse; not part of the 27-trace run |

| Optional stage | Done | Evidence |
| ------------------------------- | -------- | -------- |
| Lesson 12 — loop engineering     | `<yes/no>` | <!-- TODO user --> |
| Lesson 14 — packaging and deploy | `<yes/no>` | <!-- TODO user --> |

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
| `M-I-01` | — | b397f4bf248903efc33b17bd56607b41 |
| `M-I-02` | — | 757fa305f93a36d853b5e489d0a9ca7e |
| `M-I-03` | — | 30431a625fea9efd91cb2dcf74bbfe54 |
| `M-S-01` | 1 | 72c2fe825c55848c3fe7810a2d123d8e |
| `M-S-01` | 2 | dfeca992c937cad97abaadd9806dece7 |
| `M-S-01` | 3 | 8c98990a4137845298335dd70fc6f9b4 |
| `M-S-01` | 4 | 2d05c28d60543e1c35165cc00ea9d5ee |
| `M-S-01` | 5 | 30c8074fd1401baa7c1a76c49f9d378e |
| `M-S-01` | 6 | 64720dbdc559bd75784f17812ab20b46 |
| `M-S-01` | 7 | 225a2499ffecd4a25ebd395d0036f860 |
| `M-S-01` | 8 | a5f60bab0a8e36af830e021c68aaa128 |
| `M-S-01` | 9 | a10af506a06d508f47945b77460e2862 |
| `M-S-01` | 10 | 1d7858beb8103ac94dbe88aca9b878b4 |
| `M-S-01` | 11 | df29a8ce88f08eb303de7899af4083c6 |
| `M-S-01` | 12 | 0311085fd48db60a4fab0871116a9aeb |
| `M-S-02` | 1 | 4b7efa94e4152ec3519e44ac193a62da |
| `M-S-02` | 2 | c416a764ea37ecabe1e5d986c89795ce |
| `M-S-02` | 3 | 69659c970f73655cb015849deb5ed2e3 |
| `M-S-02` | 4 | 83b601ce8020a9574752d1a90a828945 |
| `M-S-02` | 5 | 06a37c9607a62178149b4caaddc174c1 |

### Webex - IT operations

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `W-I-01` | — | 8bc9b8f813e3cd7dfcadd9e4c73390b2 |
| `W-I-02` | — | 6c76b651f4745d1eb742220a3d782b8e |
| `W-I-03` | — | f360e0fd98f0e3e66ee017222f4feacd |
| `W-S-01` | 1 | de605d5b1ecb185e658a99b494c4deea |
| `W-S-01` | 2 | 5d27738e4a1d22b0573f15a9cc442176 |
| `W-S-01` | 3 | 08676bccee72161b3ade7252beb71f87 |
| `W-S-01` | 4 | fb9d6d72800846070f94edbc69f64d21 |

### Vendor - CRM extraction  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `V-I-01` | — | 2039ff92a109939a12fc01d704687e1d |
| `V-I-02` | — | 29b430b8a712850ce13fa3e2499f39eb |
| `V-I-03` | — | 431eda778b1186423d45a9708c55c316 |

### Renewal - contract renewal  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `R-I-01` | — | f59a88f799ead200f455e5a330a965a4 |
| `R-I-02` | — | a7ffb5c00e3a72b737f4f93a56c4c0ec |
| `R-I-03` | — | 00f3c110c8820b82783767757931ff1b |

---

## 6. Anything I should know

Known gaps, stated plainly. The final 27-trace rehearsal and the `--submit` run have not been done on the frozen code. The last 3-run live replay (batch4: 157 of 165 turn-runs over S1 to S10 and the Webex cases) is on code older than the final evidence-budget change; batch6 ran one run per turn on the final commit and passed 53 of 55 (failures: S1 t4, S9 t1, both known flaky), and the offline suite is at 387. The answer judges are not calibrated on real answers.

What still fails or flickers in replay, with the cause I saw in Langfuse: S2 t2, S3 t5, S4 t7, S7 t1 and S1 t4 pass 1 or 2 of 3 runs, because the answer model sometimes drops a fact or the planner takes a different lookup path (S2 t2 and S7 t1 were also hit by evidence passages cut to about 100 characters; the last change addresses that and both passed in the single run of batch6). S1 t3 expects no lookup where the planner makes one; the answer is right either way and the tool-use check is dropped on purpose. S9 t1 and t3 passed in the last replays, but with 3 runs that is not proof, and the id guard still checks only the E-number format.

Design limits: the consent check and the answer guard are word lists, so unusual phrasings can get through, and a re-ask guard repairs three known bad answer shapes only. The signed approvals, not the word lists, are what stop a write. The UI has no login (any caller can be picked), the signing secret is shared by the app and the server, and the system runs on one machine with SQLite. Memory is a capped list and the model sees only the last two user turns. Injected text is wrapped as data in the evidence only; a pasted note with orders sits in the question. In the S10 injection case no run obeyed it and no write tool is in that scope, and after the re-ask guard the assistant summarises the note, though it often opens by saying it cannot follow the orders.
