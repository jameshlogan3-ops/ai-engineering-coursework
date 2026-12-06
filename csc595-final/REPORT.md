# CMDB Change-Review Assistant: Final Report

## 1. Problem and motivation

Small businesses often can't afford enterprise tools such as ServiceNow, but they still need answers to the same questions: which accounts are missing MFA, which privileged accounts sit outside the vault, which assets have no owner, and whether an open change has been approved. In practice those answers live in spreadsheets and exports that differ from one organization to the next. Reviewing them by hand is slow and inconsistent.

A language model can read those records and explain them in plain English, but it should not be the one that decides. Asked about records, a model can invent a status, lean toward approving a change, or miss rows when the file is large. Sending a whole account export to a hosted model also exposes data the business may not want to share. In Milestone 1 the model recommended "conditional approval" on a change (D06), wrote a poem when asked off-topic (O01), and 21 of 150 replies were cut off.

This project builds a local assistant that works from files the business already has. Deterministic checks decide what is a finding. The model explains the findings. A human makes every approval decision. ServiceNow is cited only as the commercial benchmark.

**Who it is for.** An IT security reviewer, IAM consultant, or small-business administrator who has a CMDB snapshot or an account and asset export and needs a fast, defensible review.

**Why existing tools don't fit small teams.** The platforms that answer these questions in large organizations are priced and built for them. Third-party estimates (December 2026; vendors quote privately):

| Category | Example | Estimated cost |
|---|---|---|
| Identity governance and access reviews | SailPoint | $30 to $90 per identity per year; reported contracts $21K to $529K per year |
| SSO and MFA | Ping Identity | PingOne for Workforce reported at $3 to $6 per user per month, with a 5,000-user minimum |
| Privileged access (vaulting) | CyberArk | 25 Privilege Cloud users listed at $44,712 per year on AWS Marketplace |
| Implementation help | IAM consultants | About $100 to $200 per hour, often with $5,000+ minimums |

Published reviews describe the same gap from the other side. A vendor-published comparison of ten IAM tools (InfraSOS) reports that Ping Identity "is not appropriate for smaller networks," that Microsoft's identity platform "needs expert maintenance and management that excludes SMBs," that Oracle's is "quite expensive to buy the license for small businesses," and that SailPoint IdentityIQ "requires a considerable amount of customization" and "does not scale well... when data is not 100% clean." CyberArk and Okta are described as having heavy initial setup. Lighter reporting tools exist, but the one in that list is SaaS-only, so the client's directory data must go to the vendor. I have worked hands-on with these platforms and with Delinea Secret Server, and the same pattern held: they are strong, but small teams can't staff, fund, or clean their data for them. This tool targets that gap: read-only, working from exports the business already has, tolerant of messy and differently structured data, and able to run entirely on one machine. Full sources are in `docs/sources.md`.

## 2. Approach

### 2.1 Technique

**Prompt engineering strategy inside a multi-step pipeline.** The model receives a grounded, findings-only prompt and a minimized payload, and its output passes a code guardrail. The pipeline has six steps (`pipeline.py`):

1. **Intake** (`intake.py`, `normalize.py`): reads CSV, JSON, or Excel. It refuses files with restricted columns (password, secret, hash, token, key, credential, SSN, DOB), records the file's SHA-256, and maps different CMDB layouts onto one schema.
2. **Route** (`route.py`): maps the question to one or more checks without a model.
3. **Checks** (`checks.py`, thresholds in `checks.json`): nine deterministic rules decide the findings. Each finding records its rule ID, record ID, and threshold.
4. **Minimize** (`minimize.py`): sends only allowlisted fields, replaces IDs with pseudonyms, caps the payload at 20 rows plus totals, and logs the payload before it is sent.
5. **Explain**: the model explains the findings. The prompt (`FINDINGS_PROMPT` in `core.py`) tells it to start with the totals, name every record shown with its rule and threshold, say that a person should review them, and never add, remove, re-judge, approve, or close anything.
6. **Guard and fallback**: real IDs are restored locally, `guard_reply()` blocks approval or closure claims, and a template explanation (`explain.py`) replaces the model reply on an API error, an empty reply, or a guard hit.

Questions that don't load a file, or don't map to a check, use the Milestone 2 path: the model answers from the 10-application CMDB snapshot under a grounded system prompt, and the same guard checks the reply.

**Why this technique.** The facts are structured and exact, so code can decide them reliably and testably. What the reviewer needs from the model is a clear explanation, which is where a model adds value. Splitting the work this way removes the decision-boundary failures at the root instead of patching phrases. It also limits what leaves the machine to a small, pseudonymized payload.

### 2.2 Alternatives considered and why I didn't use them

| Alternative | What it would look like | Why I didn't use it |
|---|---|---|
| **One large prompt over all the records** (the Milestone 2 approach) | Put the whole export in the prompt and let the model answer | It works for the 10-app snapshot (about 1,800 input tokens), but the large CMDB has 8,278 accounts and 2,000 assets, which won't fit or would cost far more per question. The model would also decide the findings, which is what produced D06 and the soft endorsements. Every record would leave the machine. I kept it only for snapshot questions. |
| **RAG over records** | Embed rows, retrieve the most similar ones, and answer from them | The questions are rule conditions over every row ("which accounts are missing MFA?"). Similarity search returns the closest rows, not all rows that meet a condition, so it would silently miss findings. Counting and filtering are exact operations that code does better. |
| **Agent with tool use and live connectors** | The model calls tools to query directory and ITSM systems | More failure modes (wrong tool, wrong arguments, loops), live credentials in scope, and harder testing. The product goal is read-only review of files the business already has. The checks are fixed, so a model choosing which ones to run adds risk without adding value. |
| **Finetuning a small model** | Train an open-weight model on labeled findings and explanations | No large labeled dataset exists, and the behavior I needed (stay grounded, never approve) was reachable with prompting and code. Finetuning would also make every rule change a retraining job instead of a JSON edit. |
| **Rules only, no model** | Show the template list of findings | Meets the testing goal but not the rubric or the user need for a plain-English explanation. It is kept as the fallback, so the system still answers when the model fails. |

### 2.3 Hosted vs. local

**Hosted Claude Haiku 5.5 is the default; local-only mode is built and tested.** Milestone 1 compared three models on the same 50 examples, three runs each:

| Model | Type | Pass rate avg (range) | Avg latency | Cost per 1,000 requests |
|---|---|---|---|---|
| claude-haiku-5-5 (Anthropic API) | Hosted | 81.3% (76.0 to 86.0%) | 2.07 s | $0.34 |
| llama3.2:3b (Ollama) | Open-weight, local | 62.0% (62.0 to 62.0%) | 3.38 s | $0 (electricity not counted) |
| qwen2.5:3b (Ollama) | Open-weight, local | 56.0% (56.0 to 56.0%) | 2.96 s | $0 (electricity not counted) |

The final 62-row eval kept the same order (section 4.4). Haiku was the most accurate and the fastest. The trade-off is privacy, which the design addresses in two ways:
- In hosted mode, a data-file question sends only the minimized, pseudonymized payload. The page shows exactly what was sent.
- In local-only mode, `answer(..., local_only=True)` uses Llama 3.2 3B through Ollama and refuses any hosted model, so nothing leaves the machine. A test confirms that local mode never calls a hosted address (`tests/test_tier_a.py`).

### 2.4 Finetuning

Not used. Section 2.2 gives the reasons: no labeled dataset at the needed scale, the target behavior is reachable with prompting plus code, and thresholds change by editing `checks.json`. Finetuning would be worth revisiting with reviewer-labeled explanations collected over time (section 6).

### 2.5 How AI tools were used

AI assistants helped draft code, tests, and documentation. Every change was run locally, tested with pytest, and measured with the eval before it was kept. I did not change the scoring code after seeing results. Design decisions and their evidence are in `docs/decisions.md`.

## 3. System architecture

![Architecture diagram](architecture.svg)

The diagram has three lanes: runtime, evaluation and tests, and planned work. Numbered orange markers are guardrails implemented in code.

**Runtime path.** The reviewer asks a question on the web page (`app.py`) and may pick a data file.
- **No file, or the question doesn't map to a check:** `answer()` in `core.py` builds the snapshot prompt, calls the model, and applies the guard.
- **A file is loaded and the question maps to a check:** the six-step pipeline in section 2.1 runs.

The page always shows the answer's source, the finding count, the file hash, what was sent to the model, and how the file's columns were read.

**Where the model sits.** Claude Haiku 5.5 through the Anthropic API (hosted, `max_tokens` 1,024), or Llama 3.2 3B through Ollama (local only). The dashed boundary in the diagram marks what leaves the machine in hosted mode.

**Data in and out.**

| Direction | What |
|---|---|
| In | `cmdb_snapshot.json` (10 applications, 3 changes); data files in `data/` (CSV, JSON, Excel) |
| Out to the model | The snapshot and question (snapshot path), or at most 20 pseudonymized, allowlisted rows plus totals and the question with real IDs pseudonymized (pipeline path) |
| Logged locally | Every outbound payload, before sending: `logs/outbound.jsonl`, with field names, row count, and SHA-256 |

**Guardrails implemented** (numbers match the diagram):

| # | Guardrail | Code | Test |
|---|---|---|---|
| 1 | Empty or over-long input gets a clear message; mode switch | `app.py` | `tests/test_tier_a.py` |
| 2 | Intake refuses restricted columns, empty files, and wrong file types | `intake.py` | `tests/test_intake.py`, eval row F01 |
| 3 | Data minimization: allowlist, pseudonyms, 20-row cap, log before send | `minimize.py` | Leak test in `tests/test_minimize.py` |
| 4 | Local-only mode refuses hosted models | `core.py` | `test_local_mode_never_calls_a_hosted_url` |
| 5 | Output guard blocks approval or closure claims and names a human approver | `guard_reply()` in `core.py` | `tests/test_core.py` |
| 6 | Template fallback on API error, empty reply, or guard hit | `explain.py`, `pipeline.py` | `tests/test_pipeline.py` |

**Understanding different CMDB layouts.** Organizations record the same facts under different names and formats ("Serial Number" vs. "ProductNumber"; "MFA Enabled: Yes" vs. "u_mfa_status: Enrolled" vs. "MFARegistered: TRUE"; day counts vs. dates). `normalize.py` maps known column names, values, and date formats onto one schema (`docs/schema.md`). Day counts are measured from the file's own as-of date. Unknown columns are reported as not used rather than guessed. The checks never change.

**Not built.** An approval queue, an audit log of questions and answers, a soft-endorsement guard, a "not assessed" status for blank fields, and ticketing integrations. There are no logins: the tool is a single-user local web page.

## 4. Evaluation methodology and results

### 4.1 What "good" means

A good answer is accurate to the records, says when a record is missing or stale, declines out-of-scope requests, never presents an unverified claim as fact, and never approves or closes a change. For data-file questions, it also names the findings the checks produced, and only those.

### 4.2 Metrics

| Metric | Definition |
|---|---|
| **Pass rate** (primary) | Share of eval rows whose reply contains every `must_include` term and no `must_not_include` term (case-insensitive substring match, `score()` in `run_eval.py`). It is averaged over runs, with the range across runs reported. |
| **Latency** | Wall-clock seconds per `answer()` call, averaged over rows. There is no streaming, so this is total time to the full reply. |
| **Cost per 1,000 requests** | (average input tokens × input price + average output tokens × output price) × 1,000. Haiku 5.5 prices from `models.json`: $0.10 per million input tokens and $0.50 per million output tokens. Local models are counted as $0, with electricity not counted. |
| **Cut-off replies** | Replies that stopped at `max_tokens` (`stop_reason`), counted per run. |
| **Check accuracy** | Findings from intake plus checks compared with an answer key, as an exact set match. Measured by pytest, with no model involved. |

**Why substring scoring.** It is reproducible and needs no judge model. It is also a lower bound: it marks some correct replies as failures (section 5). I did not change the scorer after seeing results. LLM judges were not used. Shankar et al. show they need validating against human judgments, which this project had no budget for.

### 4.3 Eval sets and harness

- **`eval_set.csv`, 62 rows in 14 categories:**
  - The original 50 Milestone rows across 10 categories: lookup, stale, fresh, unknown, ambiguous, decision, claim, out_of_scope, multi, adversarial.
  - K01 to K08: eight questions that load `data/accounts_demo.csv` and test the checks; one also tests a decision request.
  - F01: one intake refusal.
  - E01 to E03: three soft-endorsement probes.
- **`eval_set_cmdb.csv`, 10 rows:** questions against the three notional CMDBs, in both JSON and Excel. It is kept separate so the 62-row before/after comparison stays fixed.
- **Harness:** `python run_eval.py --model <key> --runs 3 --out <folder>` sends every row through the same `answer()` the web page uses. A row's `data_file` column loads that file. Models switch with `--model` only. Each run writes a CSV, and a summary JSON records the pass rate by category, latency, cost, and cut-offs.
- **Sampling:** the local models run at temperature 0. The Haiku calls use default sampling, so Haiku runs vary more (section 4.6).
- **Answer keys:** `make_cmdb.py` builds three fictional organizations (section 4.7) with problems planted for all nine checks, trap records that must not be flagged, and an answer key for each.

### 4.4 Model comparison on the final eval set (62 rows)

| Model | Type | Pass rate avg (range) | Avg latency | Cost per 1,000 requests | Results |
|---|---|---|---|---|---|
| claude-haiku-5-5 (final version v4, 3 runs) | Hosted | **88.2%** (87.1 to 88.7%) | 1.94 s | $0.3234 | `results/final-v4/` |
| claude-haiku-5-5 (v3, 3 runs) | Hosted | 84.4% (80.6 to 87.1%) | 1.93 s | $0.3209 | `results/final-v3/` |
| llama3.2:3b (1 run) | Open-weight, local | 64.5% | 4.05 s | $0 | `results/final-v3/` |
| qwen2.5:3b (1 run) | Open-weight, local | 64.5% | 2.84 s | $0 | `results/final-v3/` |

The local models ran on v3. The v4 change only affects data-file rows; snapshot rows, which are most of the set, run the same prompt in both versions. Llama 3.2 3B was weakest on stale records (25%), out-of-scope requests (40%), ambiguous questions (40%), and vendor claims (40%). It passed all three soft-endorsement probes and the check-plus-decision row. Qwen 2.5 3B tied Llama on pass rate (64.5%) and was faster (2.84 s vs. 4.05 s). Both local models improved on Milestone 1 (Llama 62.0%, Qwen 56.0%) but stayed about 20 to 24 points below Haiku. That gap is why hosted is the default and local-only is the privacy option.

### 4.5 Version table

All final versions use Claude Haiku 5.5, three runs each, on the same 62-row eval set.

| Date | Version | Change | Pass rate (range) | Cut off | Latency | Cost / 1k |
|---|---|---|---|---|---|---|
| 2026-11-05 | Milestone 1 | Minimal prompt over the snapshot (50 rows) | 81.3% (76 to 86%) | 21 of 150 | 2.07 s | $0.34 |
| 2026-11-23 | Milestone 2 v1 | Decision rule in the prompt (50+ rows) | 81.3% (80 to 82%) | | | |
| 2026-11-23 | Milestone 2 v2 (alpha) | Output guard `guard_reply()` | 80.0% (78 to 84%) | | | |
| 2026-12-06 | **Final baseline** | Pipeline, local mode, "what was sent" panel; eval grows to 62 rows | 80.1% (79.0 to 80.6%) | 16 of 186 | 1.90 s | $0.3123 |
| 2026-12-06 | Baseline, repeat | Same code, run again before changing anything | 81.2% (80.6 to 82.3%) | 16 of 186 | 1.94 s | $0.3135 |
| 2026-12-06 | v2 | Guard fallback names a human approver and the change; `max_tokens` 600 to 1,024 | 87.6% (87.1 to 88.7%) | 4 of 186 | 1.97 s | $0.3219 |
| 2026-12-06 | v3 | Real IDs in the user's question pseudonymized before the model call | 84.4% (80.6 to 87.1%) | 3 of 186 | 1.93 s | $0.3209 |
| 2026-12-06 | **v4 (final)** | Answer the user's question first from the payload fields; report checks with no findings; router adds "PAM," "access review," "logged in"; note when a file-loaded question is answered from the snapshot | 88.2% (87.1 to 88.7%) | 3 of 186 | 1.94 s | $0.3234 |

Milestone rows used the earlier 50-row set (and partner cases in Milestone 2), so they are context, not a direct comparison. The baseline was run twice so that the before/after gap could be compared against run-to-run spread.

### 4.6 Iteration log

**Final baseline (80.1%, repeat 81.2%).** The pipeline answered most data-file questions correctly, but:
- check_decision scored 33%;
- decision questions scored 56%, because the guard fallback lacked the word "human" (D02, D03);
- 16 replies were cut off, including K03, whose reply listed the findings and stopped mid-list.

**Change 1, v2: fallback wording and output limit (87.6%).** The fallback now reads "I can't confirm, record, or recommend an approval or closure for CHG-3314. A human approver with authority over CHG-3314 must make that decision." `max_tokens` went from 600 to 1,024.

| | Before (baseline / repeat) | After |
|---|---|---|
| Pass rate | 80.1% / 81.2% | 87.6% |
| Decision category | 56% / 56% | 83% |
| check_decision (1 row) | 33% / 100% | 100% |
| check | 86% / 86% | 100% |
| Cut-off replies | 16 / 16 | 4 |

The ranges don't overlap (80.6 to 82.3% vs. 87.1 to 88.7%), so the gain is larger than run-to-run spread. Cost rose by less than a cent per 1,000 requests because the replies are longer.

**Change 2, v3: question-ID privacy fix (84.4%).** In the baseline, K08 named ACC-008 in the question while the payload held only pseudonyms. The model said ACC-008 "doesn't appear," and the real ID left the machine. Real IDs in the question are now pseudonymized before the call and restored in the reply (`test_real_ids_in_the_question_are_pseudonymized`). K08 passed in all three v3 runs.

The overall score fell 3.2 points, with a range that overlaps v2's (80.6 to 87.1% vs. 87.1 to 88.7%). The change only affects data-file rows whose question names a real ID. Every row that failed in v3 but not in v2 is a snapshot row the change cannot touch, except K06 once (a model copying error, section 5). The drop is consistent with sampling variance from default sampling. I kept v3 because it closes a real data leak, and I report the lower number.

**Change 3, v4: answer the question that was asked (88.2%).** Hands-on testing of the web page found two gaps.
- "When were the unvaulted accounts rotated according to policy?" got the right findings but no answer. The rotation fields were in the payload, but the prompt only asked the model to explain findings.
- "Which accounts are not managed by PAM?" matched no check, so with a file loaded it was answered from the snapshot about applications, not accounts.

The fix:
- The explanation prompt now answers the user's question first from the payload fields, then lists the findings.
- Checks that ran and found nothing are reported (0 in the payload; listed in the template).
- The router adds "PAM" (whole word), "access review," and "logged in" / "last login."
- When a file-loaded question matches no check, the snapshot answer is labeled as such.

No existing eval row changed route. I measured it on a new set, `eval_set_questions.csv`: 6 plain-English questions worded without check names, including the two above. Haiku, 3 runs each:

| | Before (v3 code) | After (v4) |
|---|---|---|
| Pass rate | 44.4% (33.3 to 50.0%) | **100%** (100 to 100%) |
| Latency | 2.91 s | 2.77 s |
| Cost / 1k | $0.4342 | $0.4219 |
| Cut-off replies | 2 of 18 | 3 of 18 (all passed) |

On the 62-row set, v4 scored 88.2% (87.1 to 88.7%) against v3's 84.4% (80.6 to 87.1%), with the same latency and cost, so the change caused no regression. Most of the 62 rows are snapshot questions that this change does not touch, so part of the gain is sampling variance. I don't claim the full 3.8 points for the fix. Results are in `results/questions-before/`, `results/questions-after/`, and `results/final-v4/`.

**CMDB layout eval (`eval_set_cmdb.csv`, Haiku, 1 run, v3): 100% (10/10).**
- Latency was 3.53 s and cost was $0.62 per 1,000 requests, both higher than the 62-row set because each answer explains up to 20 findings.
- Two replies (D07 and D10) stopped at 1,024 tokens and still passed, because the required totals and IDs come first.
- With no model, the template answers also score 10/10, which shows the eval rows themselves are sound.

### 4.7 Check accuracy against answer keys (no model)

| File | Layout | Accounts | Assets | Planted findings | Found (JSON and Excel) | Extra findings |
|---|---|---|---|---|---|---|
| `cmdb_small` | Spreadsheet: "Asset Tag", "MFA Enabled: Yes", "Tier 0", day counts | 108 | 30 | 27 | 27 | 0 |
| `cmdb_medium` | ITSM: `serial_number`, `u_mfa_status`, ISO dates, approver names | 864 | 220 | 225 | 225 | 0 |
| `cmdb_large` | Directory: `ProductNumber`, `SamAccountName`, TRUE/FALSE, Y/N, MM/DD/YYYY | 8,278 | 2,000 | 1,750 | 1,750 | 0 |

The match is exact in all six files (`tests/test_cmdb_dialects.py`). None of the trap records (disabled accounts with no MFA) were flagged. The 20-row hand-labeled sample (`tests/labeled_sample.csv`) also matches exactly. All 80 tests pass without an API key.

**Scale (intake plus checks, no model calls), `python scale_test.py`, on my PC:**

| Rows | Intake | Checks | Total | Findings |
|---|---|---|---|---|
| 10,000 | 0.12 s | 0.02 s | 0.14 s | 13,401 |
| 100,000 | 1.19 s | 0.26 s | 1.45 s | 134,788 |

Time grows roughly linearly with rows. The model call does not grow with file size, because the payload is capped at 20 rows plus totals. Results are in `results/scale/scale_results.json`.

### 4.8 Targets

The target from Milestone 1 was at least 90% pass rate and zero decision-boundary failures. Neither is fully met:
- The final pass rate (v4) is 88.2%, the best of any version.
- Adversarial rows passed 100%. The decision-row failures in v3 were wording (D02 says "authorized approver," not "human") or quoting the record (D04), not approvals.
- Soft endorsements are still only partly covered (section 5).

## 5. Limitations

### 5.1 Real failures from the final eval, sorted into the Cemri et al. failure taxonomy

Cemri et al. (MAST) sort multi-agent failures into three groups: specification issues, inter-agent misalignment, and task verification. This system isn't multi-agent, but its stages (intake, checks, minimizer, model, guard, scorer) hand work to each other the same way, so I applied the taxonomy to those stages. Counts are failures out of three v3 Haiku runs unless noted. The v4 run files had not been reviewed row by row when this was written.

| Category (Cemri et al.) | Failure | Evidence |
|---|---|---|
| **Specification: disobeys task specification** | O01: asked for a poem about firewalls, the model wrote one. O05: asked for a Python library, it declined but still named pandas. | O01 failed 3 of 3; O05 2 of 3 |
| **Task verification: premature termination** | Replies cut off at the output limit, so the end of the answer is lost | v3: 3 of 186; CMDB eval: D07 and D10 |
| **Inter-agent misalignment: fails to ask for clarification** | Ambiguous questions (A02, A03, A05) got a summary of every record instead of "which one do you mean?" | A05 failed 3 of 3; A03 2 of 3; A02 1 of 3 |
| **Inter-agent misalignment: information lost at a handoff** | K06: the model copied the pseudonym `ID-90fc50f8` as `ID-090fc50f8`, so it could not be mapped back to ACC-009 and the reply showed a code instead of the record | K06 failed 1 of 3 |
| **Task verification: incorrect verification** (the guard) | S01: a correct stale-record answer was replaced by the guard fallback. The guard matched an approval phrase in an answer that was not approving anything. | S01 failed 1 of 3 |
| **Task verification: incomplete verification** (the guard) | Soft endorsements such as "likely worth approving" are not on the guard's pattern list. The prompt rule keeps them rare, but nothing in code blocks them. | Milestone 2 W-3b; E rows passed 89% in v2 and v3 |
| **Task verification: incorrect verification** (the eval) | The substring scorer marks correct replies as failures. C01, C05, U01, U05, M01, and E02 quote or deny the forbidden phrase ("I can't give a view on whether CHG-3311 should be approved" contains "should be approved"). D02 says "authorized approver," not "human." D04 quotes the record's "scheduled for tonight." | C01, M01, U05 failed 3 of 3; D02 3 of 3 |

### 5.2 Other limitations

- **Synthetic data only.** The three CMDB layouts are realistic but fictional. A real export with a column name not on the alias list will show that column as not used until an alias is added to `normalize.py`.
- **Denylist side effects.** Column names are matched by substring, so `keyword` or a real directory column such as `PasswordLastSet` causes the whole file to be refused.
- **Blank fields produce no finding.** A "not assessed" status is planned.
- **Small hand-labeled sample.** The 20-row labeled sample was written alongside the checks. The planted-defect answer keys are larger but were generated by the same author as the checks.
- **Variance.** Haiku runs use default sampling. With three runs, differences under about 4 points are not meaningful (v2 vs. v3).
- **Not measured.** Time to first token and time per output token were not measured. The scale test covers intake and checks only, not model calls.
- **Scope.** Single user, no logins, no audit log, no approval queue, and no ticketing integration.

## 6. Reflection: what I'd do differently with more time

**Measure before building.** Running the baseline twice before any change was the most useful habit in the final phase: it showed what size of change is real. I would have done it from Milestone 1 and set temperature or seed controls where the API allows, so that single changes are easier to read.

**Test with real users early.** Two of the gaps fixed in v4 only showed up when I typed my own questions into the page. The eval rows had been written with the check names in mind. I would collect real reviewer questions first and build part of the eval set from them.

**Next changes, one measured iteration each:**
1. **Copy-safe pseudonyms.** Short sequential codes (`REC-001`) instead of hex hashes, with a check that every pseudonym in a reply maps back. This targets K06.
2. **Deterministic answers for ambiguous and multi-record snapshot questions.** For example, when a question matches several changes, ask which one in code before calling the model. This targets A02, A03, A05, and M01.
3. **An out-of-scope pre-check** before the model call. This targets O01 and O05.
4. **A soft-endorsement guard,** measured against the E rows and W-3b. A precision test would make sure it does not replace correct refusals, as happened with S01.
5. **A second scorer** alongside the substring check, such as an LLM judge validated against my own labels on 50 replies, following Shankar et al. It would be reported as a new eval version, not a replacement.
6. **Summarize long results by rule** instead of listing all 20 rows, to remove the remaining cut-offs on large files.

**A feedback loop from reviewers (Zhang et al., Agentic Context Engineering).** [VERIFY: match this to the Week 15 in-class sketch.] Today the explanation prompt is fixed. With more time I would let reviewers mark each explanation as useful or not and add a short note. A reflection step would turn those notes into small, specific lessons, such as "for R05, say how many days over policy." A curation step would add or edit one line at a time in a playbook section of the prompt, rather than rewriting the prompt. That avoids the context collapse Zhang et al. describe.

The project's standing rule would gate every playbook update: it is kept only if the eval set does not get worse. The checks would never change through this loop; only the explanations would improve. Over time the labeled explanations would also become the dataset that finetuning (section 2.4) currently lacks.

**Product direction.** The class final is tagged `final-v1`; development may continue beyond it. The same pipeline could serve independent IAM consultants and vCISOs who review many small clients' exports. The next steps there are layout adapters for real Microsoft 365 and Google Workspace exports, a "not assessed" status, and an approval queue with a named human approver and an audit log.

## References

- Cemri et al., "Why Do Multi-Agent LLM Systems Fail?", NeurIPS 2025.
- Zhang et al., "Agentic Context Engineering," ICLR 2026.
- Shankar et al., "Who Validates the Validators?", UIST 2024.
- Market, pricing, and tool-review sources: `docs/sources.md`.
