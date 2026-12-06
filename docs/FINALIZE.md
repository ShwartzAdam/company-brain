# Finalize: remaining work to submission

Updated 2026-12-06 from `main` at `49c1fa1`. "User" means it needs an account, console or decision only the project owner has.

## Done

| Item | Evidence |
|---|---|
| Seat-expansion ruling (Finance only above USD 7,500 increment) | #48 closed, PR #47 |
| S2 t11 wrong employee | #49 closed, `brain/graph/evidence.py` |
| Langfuse Nova 2 Lite price definition (0.0000003 in, 0.0000025 out per token) | created 2026-12-06; prices traces from the next run on |
| Judge calibration | `python evals/calibrate_judges.py` separated good from bad in 3 of 3 runs after the judge fix (PR #56) |
| Retrieval re-run | `python evals/retrieval_check.py rerank --runs 3`: recall@5 0.78 on 5 cases (0.91 with corrected labels), 0.98 on 16 cases |
| Status fix: `pending` only with a recorded handoff, decision or pending approval | PR #55 |
| Answer fixes from reading the final traces | PR #56 |
| Vendor (optional) and Renewal (optional) built | `vendor/`, `renewal/`; Vendor ran in the `--submit --optional` run, Renewal ran once live in rehearsal |
| Webex 3-run replay | 71 of 72 turn-runs (S6 t1 2 of 3) |

## Left

| # | Item | Owner |
|---|---|---|
| 1 | Instructor invite (#9): Langfuse Member and repo collaborator | User |
| 2 | Fill region (EU or US), invite status, Lesson 12 and 14 status in `SUBMISSION.md` | User |
| 3 | Final `python evals/run_submission.py --submit --optional --fill SUBMISSION.md` on the final commit (about 30 live turns) | Claude, after user OK |
| 4 | Commit `SUBMISSION.md` with the ids, merge, then write the full commit SHA into section 1 | Claude |
| 5 | Final README status pass, `scripts/secret_scan.sh`, offline `pytest` | Claude |
| 6 | Submit on the course portal | User |

## Known gaps, not planned

- A 3-run replay of the golden sessions on the final commit was not run (needs `python -m server.server` running first).
- Retrieval misses are ranking limits: the Webex login article ranks 12th for "Webex support SLA", `access_management_policy.md` ranks 10th to 13th for the ZoomInfo and Webex questions.
- The evidence budget (`EVIDENCE_CHARS = 12000`) shortened evidence by 2,000 to 8,000 characters on 7 of the 30 turns in the last run; those answers read correctly.
- Flaky turns in replay: S2 t2, S3 t5, S4 t7, S7 t1, S1 t4.
