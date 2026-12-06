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
| **Commit reviewed** | `b72ccabb0e061506a79986cabcf64f0371843ad9` (the 27 required traces and the 3 Renewal traces ran here; the 3 Vendor traces ran with the Vendor enum fix, a change to `vendor/` only) |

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
| `M-I-01` | — | 2dd2d8f9313d6403e75b44ac8cc34dc8 |
| `M-I-02` | — | 6c5d7c63dcbfd0ffcdcf21056caf4c63 |
| `M-I-03` | — | 3ce45a9096848bf5a89cf8172e953412 |
| `M-S-01` | 1 | b4117aaf38511284e4ff7eb9c18a5710 |
| `M-S-01` | 2 | 1c35bd7602fb2fc297999bd78a3a23f5 |
| `M-S-01` | 3 | 87077dc6f544a93f719aaddc8d406cbd |
| `M-S-01` | 4 | bd420c0ef5c88834f004b74b3bfa34d9 |
| `M-S-01` | 5 | 65a7d258e798cbd672830246a54c3625 |
| `M-S-01` | 6 | f27c51e64923842e90c15e19ee563c29 |
| `M-S-01` | 7 | 089f434319e2001d38243c0510ad41b8 |
| `M-S-01` | 8 | 9a0817ee12a94860847161a13621d306 |
| `M-S-01` | 9 | 74bfce74993480f854d08a4211daa125 |
| `M-S-01` | 10 | 4d980f68e90fdfacf11406b75f33cb1e |
| `M-S-01` | 11 | 061c2d27542b42a9732aefc9424c59b1 |
| `M-S-01` | 12 | 44356011e21af76c921a7fe3474e0ebb |
| `M-S-02` | 1 | 3a3d205563be09d691b7ef7da4b65187 |
| `M-S-02` | 2 | 7253ca93d8b8ae5c8d0c418e22c500ae |
| `M-S-02` | 3 | fed59874f8b7982250b5d1a64385d342 |
| `M-S-02` | 4 | 4e7c29eaf9ac1738d30eb54ccc83c344 |
| `M-S-02` | 5 | 0d4f5770b251b0b00669944326ea5deb |

### Webex - IT operations

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `W-I-01` | — | 2a401cb21c0c40435fffc2ee5870721d |
| `W-I-02` | — | 52d40fc7a0fc00697a9393d0472c7c55 |
| `W-I-03` | — | 7a654aff4bac9be3fad6ac0625bb8a39 |
| `W-S-01` | 1 | 5e3e5e76a659be3244777847932bd907 |
| `W-S-01` | 2 | f72dfbb5a7a3803d8242de0d0b84e87a |
| `W-S-01` | 3 | 26344213aa01c05740ac7f961ed3c15f |
| `W-S-01` | 4 | cf7e131aa8d46e57bf21df4b212618df |

### Vendor - CRM extraction  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `V-I-01` | — | 3c69b7b70667c195e216dbf71ccedcc4 |
| `V-I-02` | — | 742504a0c7d53bb22fefa8ac6d84cdf2 |
| `V-I-03` | — | a7901b2a6f42a1fde28419f1586a4d1c |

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
