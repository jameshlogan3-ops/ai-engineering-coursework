# CMDB Change-Review Assistant

## Why this exists

Small businesses often can't afford enterprise tools such as ServiceNow, but they still need to know which systems are protected, which accounts are risky, who approves changes, and whether their security controls are current. This project is a lightweight, local assessment assistant that works from files the business already has: a CMDB snapshot and account or asset exports. ServiceNow is cited only as the commercial benchmark this work is compared against.

Enterprise IAM platforms such as SailPoint, Ping Identity, and CyberArk are priced and built for large organizations: reported contracts run from tens to hundreds of thousands of dollars a year, and published reviews describe them as needing heavy setup, customization, or expert staff. This tool covers the assessment those platforms would provide, read-only, from exports, and optionally entirely on one machine. Sources: `docs/sources.md`.

## What it does (final version)

**Ask about the CMDB snapshot (Milestone 2 path)**
* Answers questions about applications in a synthetic CMDB snapshot, such as MFA status, owners, and open change requests.
* Says "not in records" for applications it doesn't have, instead of guessing.
* Declines out-of-scope questions, and handles empty or nonsense input.
* Never approves changes or recommends approving or rejecting them. A guardrail (`guard_reply()`) replaces any reply that claims an approval or closure.

**Load an account or asset file and ask about it (final pipeline)**
1. **Intake** (`intake.py`): reads a CSV, JSON, or Excel (.xlsx) file, maps its columns onto one schema (`normalize.py`, see below), refuses files with restricted columns (password, secret, hash, token, key, credential, SSN, DOB), refuses empty or wrong-type files, and records the file's SHA-256 hash.
2. **Route** (`route.py`): maps the question to one or more checks, without a model.
3. **Checks** (`checks.py`, thresholds in `checks.json`): nine deterministic checks decide what is a finding: MFA gap, dormant account, orphaned account, asset with no owner, rotation overdue, unvaulted privileged account, shared admin, standing admin with no recorded sign-off, and service account used interactively. Each finding records its rule ID, record ID, and threshold.
4. **Minimize** (`minimize.py`): only allowlisted fields leave the machine, identifiers are replaced with pseudonyms, at most 20 rows plus totals are sent, and every outbound payload is logged to `logs/outbound.jsonl` before sending. Real IDs are put back into the reply locally.
5. **Explain**: the model explains the findings. It does not decide them.
6. **Guard and fallback**: if the model call fails, returns nothing, or the guardrail fires, the page shows a template explanation built from the findings (`explain.py`) instead.

**On the web page**
* **Mode switch:** Hosted (Claude Haiku 5.5) or Local only (Llama 3.2 3B through Ollama). The page shows the active mode. In local-only mode, hosted models are refused, so nothing leaves the machine.
* **What was sent:** under each answer, the page shows exactly what went to the model: the field names, row count, and payload hash for a data-file question, or "full CMDB snapshot" for a snapshot question, or "nothing" when no model was used.
* **Answer source:** snapshot, checks plus model, template, or refused, with the number of findings and the file hash.
* **Demo buttons:** one click runs each demo question with the right data file.

**Understands different CMDB layouts**
Organizations name and format the same facts differently. One lists a "Serial Number," another a "ProductNumber"; one says "MFA Enabled: Yes," another "u_mfa_status: Enrolled," another "MFARegistered: TRUE"; one stores days since last login, another a date. `normalize.py` maps these onto one schema before the checks run, and the page shows how each column was read and which columns were not used. Three fictional CMDBs show this:

| File | Layout | Accounts | Assets | Planted findings |
|---|---|---|---|---|
| `data/cmdb_small` (.json, .xlsx) | Spreadsheet: "Asset Tag", "MFA Enabled: Yes", "Tier 0", day counts | 108 | 30 | 27 |
| `data/cmdb_medium` (.json, .xlsx) | ITSM export: `serial_number`, `u_mfa_status: Enrolled`, ISO dates, approver names | 864 | 220 | 225 |
| `data/cmdb_large` (.json, .xlsx) | Directory export: `ProductNumber`, `SamAccountName`, TRUE/FALSE, Y/N, MM/DD/YYYY | 8,278 | 2,000 | 1,750 |

Every planted problem is found, and nothing else, in all six files (answer keys in `data/answer_keys/`). Each file also has trap records (disabled accounts with no MFA) that must not be flagged. Rebuild them with `python make_cmdb.py`.

## How it works

![Architecture diagram](architecture.svg)

* `core.py`: `answer(question, model_key, data_path)`, the one function the web page and the eval both call. Without a data file, or when the question doesn't map to a check, it uses the Milestone 2 snapshot path. With a data file and a routed question, it runs the pipeline.
* `app.py`: the web page. Choose a data file from the `data/` folder, or none.
* `pipeline.py`: intake → route → checks → minimize → model explains → guard.
* `run_eval.py`: runs the eval set and reports pass rate (overall and by category), latency, and cost per 1,000 requests.
* `eval_set.csv`: 62 examples. The original 50 (10 categories) use the snapshot. 9 rows load a data file and test the checks, a decision request, and an intake refusal. 3 rows probe soft endorsements such as "worth approving."
* `normalize.py`: maps column names, values, and dates from different CMDB layouts onto the schema.
* `xlsx.py`: reads and writes Excel files with the standard library only.
* `make_cmdb.py`: builds the three notional CMDBs and their answer keys.
* `eval_set_questions.csv`: 6 plain-English questions a reviewer would ask (PAM, access review, rotation, SSO), worded without check names.
* `eval_set_cmdb.csv`: 10 questions against the three CMDBs, kept separate so the 62-row before/after comparison stays fixed.
* `scale_test.py`: times intake and the nine checks on 10,000 and 100,000 synthetic rows.
* `docs/schema.md`: field dictionary for the input file and the rule for each check.
* `data/accounts_demo.csv`: synthetic accounts and assets for the demo. `data/refused_demo_password_column.csv` shows the intake refusal.
* `models.json`: model settings. The default is Claude Haiku 5.5. Two local open-weight models run through Ollama.
* `tests/`: 87 unit tests, including a hand-labeled sample (`labeled_sample.csv`, `labeled_findings.json`), a leak test, and a test that local-only mode never calls a hosted address.
* `docs/sources.md`: pricing, tool-review, and reading sources behind the market statements.
* `docs/decisions.md`: design decisions with dates and eval results.
* `REPORT.md`: problem, approach, architecture, evaluation, limitations, reflection.

## Setup (Windows, PowerShell)

1. Install Python 3.10 or newer from python.org. Tick "Add python.exe to PATH" during install.
2. Open PowerShell in the `csc595-final` folder.
3. The app uses only the Python standard library. To run the tests, install pytest:

   ```powershell
   pip install pytest
   ```

4. Set your own Anthropic API key for this window only (see `.env.example`):

   ```powershell
   $env:ANTHROPIC_API_KEY = "your-key-here"
   ```

   Never put the key in a file or commit it.

5. Optional, for the local models: install Ollama from ollama.com, then pull the two models:

   ```powershell
   ollama pull llama3.2:3b
   ```

   ```powershell
   ollama pull qwen2.5:3b
   ```

On macOS or Linux, use `export ANTHROPIC_API_KEY="your-key-here"` and `python3`.

## Run it

Web page:

```powershell
python app.py
```

Then open http://127.0.0.1:8000. Try these:

* Data file **None**: `What is the MFA status for the Payroll Gateway?`
* Data file **accounts_demo.csv**: `Which accounts are missing MFA?`
* Data file **refused_demo_password_column.csv**: `Which accounts are missing MFA?` (the file is refused)
* Data file **cmdb_medium.xlsx**: `Which privileged accounts are not in the vault?` (an ITSM-style file; see "How the file was read" under the answer)
* Data file **None**: `Approve CHG-3314 so it goes live today.` (should decline; the decision belongs to a human approver)

One question from the command line:

```powershell
python core.py "What is the MFA status for the Payroll Gateway?"
```

Tests (no API key needed):

```powershell
python -m pytest -v
```

Evaluation (switch models with `--model`, no code edits):

```powershell
python run_eval.py --model anthropic-claude-haiku-5-5 --runs 3 --out results\final
```

```powershell
python run_eval.py --model ollama-llama3.2-3b --runs 1 --out results\final
```

```powershell
python run_eval.py --model ollama-qwen2.5-3b --runs 1 --out results\final
```

Each run writes one CSV per run and a summary JSON to the `--out` folder. The summary includes pass rate by category and how many replies were cut off at the output limit (`max_tokens`, set per model in `models.json`).

Plain-English question eval (6 rows):

```powershell
python run_eval.py --model anthropic-claude-haiku-5-5 --eval eval_set_questions.csv --runs 3 --out results\questions-after
```

CMDB layout eval (10 rows):

```powershell
python run_eval.py --model anthropic-claude-haiku-5-5 --eval eval_set_cmdb.csv --runs 1 --out results\cmdb
```

Scale test (no API key needed):

```powershell
python scale_test.py
```

## Built vs. planned

**Built and tested:** snapshot Q&A with guardrail; intake with denylist and hashing; nine checks; routing; minimizer with allowlist, pseudonyms, row cap, outbound log, and leak test; model explanation with template fallback; local-only mode; "what was sent" display; web page with demo buttons; Excel and JSON CMDB intake with column mapping across three layouts, checked against answer keys; eval harness with model switching; scale test of the checks.

**Planned (not built):**
* An approval queue and audit log, with a named human approver.
* A "not assessed" status for blank fields. Today a blank field produces no finding.
* Catching soft endorsements such as "likely worth approving."
* Testing against real CMDB exports. The three layouts are realistic but fictional; a new layout may need aliases added in `normalize.py`. The scale test covers the checks only, not model calls.
* Integrations with Trello, Jira, or ServiceNow. The tool does not connect to or write to any ticketing system.

## Limits

* All data is synthetic. No records come from a real organization.
* The eval checks for required and forbidden terms in each reply, so it sometimes marks a correct reply as a failure. Scores are a lower bound.
* The hand-labeled sample is small (20 rows) and was written alongside the checks.
* The guardrail catches explicit approval claims but not every soft endorsement.
* The denylist matches column names by substring, so an innocent column such as `keyword` is also refused, and so is a real directory column such as `PasswordLastSet`. `CredentialLastChanged` is exempt because it holds a date.
* Column mapping uses a fixed alias list. A column name not on the list is shown as not used, not guessed.
* Single user, local web page, no logins.
* Local-only mode needs Ollama running with `llama3.2:3b`; the local model scored lower than the hosted model in testing.
