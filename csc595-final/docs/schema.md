# Input file schema (accounts and assets)

The checks pipeline reads one CSV or JSON file (a JSON list of records, or `{"records": [...]}`).
One row per record. Values are text; booleans are `true`/`false` (also `1`/`0`, `yes`/`no`).

**Refused at intake:** any file with a column name containing `password`, `secret`, `hash`,
`token`, `key`, `credential`, `ssn`, or `dob`; empty files; files that are not `.csv` or `.json`.

**Blank values:** a blank field produces no finding for checks that need it.
A "not assessed" status for blank fields is Planned.

| Field | Type | Applies to | Used by checks | Sent to model? | Notes |
|---|---|---|---|---|---|
| `record_type` | `account` or `asset` | all | all | No | Decides which checks apply |
| `record_id` | text | all | all (reported in findings) | Pseudonymized | e.g. `ACC-002`, `HOST-001` |
| `system_id` | text | all | none | Pseudonymized | System the record belongs to |
| `account_type` | `user` or `service` | account | R09 | No | |
| `owner` | text | all | R03, R04 | No | Blank means no owner |
| `status` | `active`, `disabled` | account | R01, R02 | No | Only active accounts are checked for MFA and dormancy |
| `has_mfa` | boolean | account | R01 | Yes | |
| `sso_enabled` | boolean | account | none | Yes | Context for explanations |
| `last_login_days` | integer | account | R02 | Yes | Days since last login; threshold `dormant_days` in `checks.json` |
| `vault_managed` | boolean | account | R05, R06 | Yes | |
| `last_rotated_days` | integer | account | R05 | Yes | Days since last credential rotation |
| `rotation_policy_days` | integer | account | R05 | Yes | Policy limit for that account |
| `shared_account` | boolean | account | R07 | Yes | |
| `interactive_login` | boolean | account | R09 | Yes | |
| `privilege_level` | `admin` or `standard` | account | R07, R08 | Yes | |
| `system_tier` | integer 0 to 3 | all | R06 | Yes | Tiers in `admin_tiers` (`checks.json`) count as privileged |
| `standing_or_jit` | `standing` or `jit` | account | R08 | Yes | |
| `approved_by_present` | boolean | account | R08 | Yes | Whether a sign-off is recorded |

## Checks

| Rule ID | Finding | Condition |
|---|---|---|
| R01-MFA-GAP | Active account without MFA | account, active, `has_mfa` false |
| R02-DORMANT | Active account with no recent login | account, active, `last_login_days` > `dormant_days` (90) |
| R03-ORPHAN-ACCOUNT | Account with no owner | account, `owner` blank |
| R04-ASSET-NO-OWNER | Asset with no owner | asset, `owner` blank |
| R05-ROTATION-OVERDUE | Vaulted account past its rotation policy | account, `vault_managed` true, `last_rotated_days` > `rotation_policy_days` |
| R06-UNVAULTED-ADMIN | Privileged-tier account not vault managed | account, `system_tier` in `admin_tiers` (0, 1), `vault_managed` false |
| R07-SHARED-ADMIN | Shared account with admin privilege | account, `shared_account` true, `privilege_level` admin |
| R08-STANDING-ADMIN | Standing admin access with no recorded sign-off | account, admin, `standing_or_jit` standing, `approved_by_present` false |
| R09-SERVICE-INTERACTIVE | Service account used interactively | account, `account_type` service, `interactive_login` true |

Sample file: `data/accounts_demo.csv`. Hand-labeled expected findings: `tests/labeled_findings.json`.

## Different CMDB layouts (normalize.py)

Organizations record the same facts under different names and formats. The tool maps each
column onto the canonical field above before any check runs. The checks and thresholds never change.

| Canonical field | Example column names it accepts |
|---|---|
| `record_id` | Asset Tag, Serial Number, serial_number, ProductNumber, Account Name, u_account_id, SamAccountName, Hostname |
| `system_id` | Application, u_business_service, AppCode, App ID |
| `account_type` | Account Type, u_account_class, ObjectClass |
| `owner` | Owner, u_managed_by, ManagedBy, Custodian, Assigned To |
| `status` | Status, u_state, Enabled |
| `has_mfa` | MFA Enabled, u_mfa_status, MFARegistered |
| `sso_enabled` | SSO, u_sso, SSOEnabled |
| `last_login_days` | Days Since Last Login, u_last_login (date), LastLogonDate (date) |
| `vault_managed` | In Vault, u_pam_managed, Vaulted |
| `last_rotated_days` | Days Since Rotation, u_credential_last_changed (date), CredentialLastChanged (date) |
| `rotation_policy_days` | Rotation Policy (days), u_rotation_interval_days, MaxAgeDays |
| `shared_account` | Shared?, u_shared, IsShared |
| `interactive_login` | Interactive Login, u_interactive_logon, AllowInteractiveLogon |
| `privilege_level` | Access Level, u_role, AdminRights |
| `system_tier` | Tier, u_criticality, TierLevel |
| `standing_or_jit` | Access Model, u_assignment_type, GrantModel |
| `approved_by_present` | Approval On File, u_approved_by (a name; blank means none), SignOff |

Rules:
* Column names are compared without case, spaces, punctuation, or a `u_`, `x_`, `cmdb_`, or `ci_` prefix.
* If two columns could fill one field, the first alias in the list wins (Asset Tag before Serial Number). The other column is reported as not used.
* Values: Yes/No, Y/N, TRUE/FALSE, Enrolled/Not enrolled, and Enabled/Disabled become true/false. "Administrator" or "Yes" for admin rights become `admin`. "Tier 0" and "T0" become `0`. Permanent or Persistent become `standing`; Eligible or Just-in-time become `jit`.
* Dates (YYYY-MM-DD, MM/DD/YYYY, DD-Mon-YYYY, ISO date-times, and Excel date serial numbers) become day counts, measured from the file's as-of date: JSON `as_of` or `exported_on`, or the `as_of` row of an Excel "About" sheet. With no as-of date, today is used, and the page says so.
* Unknown columns are listed on the page as not used. They are never guessed.
* Tables: JSON tables and Excel sheets whose names contain account, user, identity, or login are read as accounts; asset, hardware, device, host, server, or inventory as assets. Change and application tables are not checked.

Sample files (all fictional): `data/cmdb_small` (spreadsheet style), `data/cmdb_medium` (ITSM style),
`data/cmdb_large` (directory style), each as `.json` and `.xlsx`. Answer keys: `data/answer_keys/`.
