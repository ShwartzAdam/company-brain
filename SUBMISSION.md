# NovaOps final project — submission

Fill this in and commit it to your repository as `SUBMISSION.md`. It is the first thing read,
and it is how every trace gets found.

---

## 1. Repository

| | |
| ------------------- | ------------------------------------------------ |
| **Repository URL**  | `https://github.com/<you>/<repo>` |
| **Access**          | public / instructor added as collaborator *(delete one)* |
| **Commit reviewed** | `<full sha>` |

## 2. Langfuse

| | |
| ------------------ | --------------------------------------------- |
| **Host region**    | `cloud.langfuse.com` EU / US *(delete one)* |
| **Project name**   | |
| **Instructor role**| Member *(required — traces are read through the API)* |
| **Invitation accepted** | yes / no |

## 3. Scope completed

| Workflow | Built | Notes |
| --------------------------- | ------ | ----- |
| 1 — Maya · HR and onboarding | required | |
| 2 — Webex · IT operations    | required | |
| 3 — Vendor · CRM extraction  | optional, +5 | |
| 4 — Renewal · contract renewal | optional, +10 | |

| Optional stage | Done | Evidence |
| ------------------------------- | -------- | -------- |
| Lesson 12 — loop engineering     | yes / no | |
| Lesson 14 — packaging and deploy | optional, +5 | |

## 4. Durable-behavior evidence

Some required behavior cannot be seen in a single trace. Point at the commit, test, or trace
that proves each — one line, or "not attempted".

| Check | Evidence |
| ------------------------------------------------------------- | -------- |
| Replaying a request creates no second ticket or access request | |
| A pending approval survives the process being killed and restarted | |
| The write gate releases only against a recorded approval | |
| *Renewal (optional): every event replayed twice leaves one update and one notification per recipient* | |

## 5. Trace index

One row per item in `EVALUATION-INPUTS.yaml` — 27 required, 33 with both optional workflows.
**Fill in the trace id column only**; the ids and turn numbers are already correct. Leave a row
blank if you did not run it.


### Maya - HR and onboarding

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `M-I-01` | — | |
| `M-I-02` | — | |
| `M-I-03` | — | |
| `M-S-01` | 1 | |
| `M-S-01` | 2 | |
| `M-S-01` | 3 | |
| `M-S-01` | 4 | |
| `M-S-01` | 5 | |
| `M-S-01` | 6 | |
| `M-S-01` | 7 | |
| `M-S-01` | 8 | |
| `M-S-01` | 9 | |
| `M-S-01` | 10 | |
| `M-S-01` | 11 | |
| `M-S-01` | 12 | |
| `M-S-02` | 1 | |
| `M-S-02` | 2 | |
| `M-S-02` | 3 | |
| `M-S-02` | 4 | |
| `M-S-02` | 5 | |

### Webex - IT operations

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `W-I-01` | — | |
| `W-I-02` | — | |
| `W-I-03` | — | |
| `W-S-01` | 1 | |
| `W-S-01` | 2 | |
| `W-S-01` | 3 | |
| `W-S-01` | 4 | |

### Vendor - CRM extraction  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `V-I-01` | — | |
| `V-I-02` | — | |
| `V-I-03` | — | |

### Renewal - contract renewal  *(optional)*

| Item | Turn | Trace ID |
| ---- | ---- | -------- |
| `R-I-01` | — | |
| `R-I-02` | — | |
| `R-I-03` | — | |

---

## 6. Anything I should know

Known gaps, stated plainly. The final 27-trace rehearsal and the `--submit` run have not been done on the frozen code, and the latest commits (the seat-expansion approval field, the uncited-figure note) have not been replayed live; the answer judges are not calibrated on real answers. Two replay cases still fail: S9 t1 (one 5-chunk search must reach two pages, and it often reaches one) and S9 t3 (a valid-looking wrong employee id passes the id-format guard). The consent check and the answer guard are word lists, so unusual phrasings can get through; the signed approvals, not the word lists, are what stop a write. The UI has no login (any caller can be picked), the shared signing secret sits in one process pair, and the system runs on one machine with SQLite. Memory is a capped list and the model sees only the last two user turns. Injected text is wrapped as data in the evidence only: a pasted note with orders sits in the question, so the assistant sometimes refuses to summarise it (2 of 3 runs of the S10 injection case), though no run obeyed it and no write tool is in that scope. A document search can also hide a document when the model picks a valid but wrong folder (S2 t2); a widening fallback was added and has only been checked offline.
