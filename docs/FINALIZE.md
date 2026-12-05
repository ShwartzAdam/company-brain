# Finalize: remaining work to submission

Written 2026-12-05 from `main` at `8be0d2c`. Order matters: later items depend on earlier ones.
Owner = who must act. "User" means it needs a decision, account or console access only the project owner has.

| # | Item | Owner | Blocker | Done when |
|---|------|-------|---------|-----------|
| 1 | **Instructor invite** (#9): add instructor as Langfuse **Member**; add their GitHub login as repo collaborator | User | Instructor email and GitHub username (not known to the repo) | Invite sent; acceptance seen in Langfuse (Settings, Members); `SUBMISSION.md` section 2 "Invitation accepted" says yes. Do early: acceptance takes time and is needed before the deadline |
| 2 | ~~Push `fix/s9-t5-live-words`~~ **Done:** merged as PR #44 (S9 t5 and S2 t11 now 3/3 on replay); the S2/S9 follow-up fixes merged as PR #45 | n/a | n/a | Merged to `main` |
| 3 | **Owner ruling: does a seat expansion need Finance approval?** Contract says "if expansion exceeds threshold", cleanup memo says "until inactive seats are reclaimed or Finance approves expansion", KNOWN-TRAPS B2 says any expansion | User | The ruling itself | One sentence recorded here and in `docs/KNOWN-TRAPS.md`; Claude then adds the required fact/prompt rule, or states the conflict as a known gap (item 5) |
| 4 | **Langfuse Nova 2 Lite price definition** (#22) | User (console) | Langfuse project settings, Models page | Model `us.amazon.nova-2-lite-v1:0` has input/output prices; a trace shows a cost. Claude can give exact prices to type once asked |
| 5 | **Eval failures: fix vs state as known gap** (below) | Claude proposes, user decides | Each fix needs a live replay (costs Bedrock; user must say go) | Each failing turn is either 3/3 on a live replay or listed in `SUBMISSION.md` section 6 |
| 6 | **Faithfulness-judge live re-run** (`evals/maya_checks.py`, `evals/calibrate_judges.py`) after the judge truncation fix (PR #39) | Claude after user OK | User OK for live Bedrock | Scores read by hand on S2 t8-t12 and S9 t2/t3; either the 0.00 scores are gone or section 6 says the judge is unreliable |
| 7 | **Re-run `retrieval_check.py`** after the PR #42 chunk change (#13) | Claude after user OK | Live OK (cents) | Recall numbers in README match a fresh run |
| 8 | **Full replay** of S1-S9 and Webex on the final commit | Claude after user OK | Items 2, 5 done (code frozen) | Pass counts recorded in `evals/results/`; README status line updated |
| 9 | **Freeze code.** Fill blanks that do not need live runs: Langfuse region (EU/US, user knows from login URL), Lesson 12/14 status (user states what was done; README must agree), section 3 Vendor/Renewal "no" | User gives region and lesson status; Claude edits | Region and lesson answers | No placeholders left except section 5 ids and commit SHA |
| 10 | **Check MCP port clean** (`lsof -iTCP:9890 -sTCP:LISTEN`), then **`evals/run_submission.py --rehearsal`** (27 live traces, `environment=rehearsal`) | Claude after user OK | Items 2-9 | 27 turns run, no errors, traces visible in Langfuse. Rehearsal ids are not for the submission table |
| 11 | **`--submit --fill SUBMISSION.md`** | Claude after user OK | Item 10 clean | 27 real trace ids in section 5. None start with `dry-` (the ids in `evals/results/submission-dry.json` are fake and must not be used); spot-check 3 ids in Langfuse |
| 12 | **Final README pass, secret scan, clone check** (#6, #7): `scripts/secret_scan.sh`; clone into an empty dir, follow README setup, run offline `pytest` (copy `data/` in; it is untracked); README says which Lesson 12/13/14 stages are done; every claim exists in code | Claude | Item 11 | Scan clean; clone test passes; README status line matches the final commit |
| 13 | **Commit SHA**: commit `SUBMISSION.md` with ids, merge to `main`, push, then write the full SHA into section 1 (a follow-up commit that only changes that line changes the SHA, so name the commit before it, or commit the SHA in a docs-only commit and say so) | Claude after user OK | Item 12 | Section 1 SHA exists on GitHub `main`; repo public; instructor is collaborator |
| 14 | **Submit** (course portal) | User | Items 1 and 13 | Submission accepted |

## Item 5: eval failures (latest live replays: `fix4-s2`, `fix5`, `fix6-s2` in `evals/results/`)

Updated 2026-12-05 after PRs #44 and #45. Fixed, no action: S9 t1-t5 (3/3), S2 t12, t5, t10 (3/3 in `fix5`).

| Turn | State | Proposal |
|------|-------|----------|
| S2 t9 (seat needs Finance?) | 1/3, 2/3, 2/3 across the three runs | Needs the owner ruling (item 3); fix once ruled, else known gap |
| S2 t8 (seat question) | 1/3 in `fix5`, 3/3 in `fix6` | Flaky; known gap |
| S2 t11 | 2/3 and 1/3 in the last runs | Flaky; known gap unless a trace shows a cheap cause |
| S2 t2 | 2/3 in `fix6` | Flaky; known gap |
| S8 t1 | 4/5 | Known gap |

Rule: spend live runs only where there is a clear cause and a small change. Everything else goes to section 6 in two or three honest sentences. A final full replay on the frozen commit (item 8) gives the numbers to quote.

## Questions for the user (answer one at a time)
1. What is the instructor's email (for the Langfuse invite)?
2. What is the instructor's GitHub username?
3. Is the Langfuse region EU (`cloud.langfuse.com`) or US (`us.cloud.langfuse.com`)? (Look at the address bar when logged in.)
4. Seat expansion above or below the Finance threshold: does the owner say Finance approval is needed for any expansion, or only above USD 7,500?
5. Did you do Lesson 12 (loop engineering) or Lesson 14 (packaging)? Yes or no for each.
6. May Claude push `fix/s9-t5-live-words` and open the PR?
7. May Claude spend roughly USD 2-3 of Bedrock on replays (items 5-8) and about the same again on the rehearsal and submit runs?
