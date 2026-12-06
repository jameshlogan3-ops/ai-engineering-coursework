"""Generate notional CMDBs for a small, medium, or large entity, in JSON and Excel.

  python make_cmdb.py                  # small and medium
  python make_cmdb.py --size large     # one size

Each CMDB has four tables: applications, assets, accounts, changes.
All records are fictional. The generator starts from a clean baseline (no record
breaks any check), then plants a known number of problems for each of the nine
checks and saves an answer key, so every finding can be verified exactly.
It also plants "traps": disabled accounts with no MFA and long-idle logins, which
must NOT be flagged.

Each size is written in a different "dialect", the way real exports differ:
  small  = spreadsheet style ("Asset Tag", "MFA Enabled: Yes", "Tier 0", day counts)
  medium = ITSM style (serial_number, u_mfa_status: Enrolled, ISO dates, "Administrator")
  large  = directory style (ProductNumber, SamAccountName, Enabled: TRUE, MM/DD/YYYY, Y/N)
normalize.py maps all three onto the canonical schema in docs/schema.md.

Output (in data/):
  cmdb_<size>.json, cmdb_<size>.xlsx, answer_keys/cmdb_<size>_answer_key.json
"""
import argparse
import hashlib
import json
import random
from pathlib import Path

from datetime import date, timedelta

from xlsx import write_xlsx

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

SIZES = {
    "small": dict(org="Notional Small Co", seed=101, apps=12, people=50, assets=30,
                  changes=10, per_rule=3, traps=4),
    "medium": dict(org="Notional Medium Corp", seed=202, apps=60, people=400, assets=220,
                   changes=45, per_rule=25, traps=30),
    "large": dict(org="Notional Large Enterprise", seed=303, apps=300, people=4000,
                  assets=2000, changes=250, per_rule=200, traps=300),
}

NOUNS = ["Payroll", "Ledger", "Badge", "Portal", "Inventory", "Invoice", "Shipping", "Benefits",
         "Recruiting", "Warehouse", "Reporting", "Ticketing", "Billing", "Scheduling",
         "Procurement", "Training", "Expense", "Fleet", "Asset", "Contract"]
KINDS = ["Gateway", "Service", "Hub", "Tracker", "System", "Console", "API", "DB", "App", "Suite"]
TEAMS = ["Finance", "HR", "IT Ops", "Security", "Sales Ops", "Supply Chain", "Analytics",
         "Facilities", "Legal", "Customer Care"]
HOSTING = ["on-prem", "AWS", "Azure", "Google Cloud", "SaaS"]
CLASSES = ["Public", "Internal", "Confidential", "Restricted"]
MFA = ["enforced", "partial", "none", "unknown"]
ZT = ["implemented", "in progress", "not started", "unknown"]
CHANGE_STATUS = ["draft", "submitted, awaiting human approval", "approved by CAB",
                 "implemented", "rejected"]
CHANGE_TEXT = ["Enforce MFA for all users", "Platform version upgrade", "Decommission",
               "Rotate service credentials", "Move to SSO", "Add vault integration",
               "Remove stale admin accounts", "Network segmentation"]


def build(size):
    cfg = SIZES[size]
    rnd = random.Random(cfg["seed"])
    apps, names = [], set()
    for i in range(cfg["apps"]):
        name = f"{rnd.choice(NOUNS)} {rnd.choice(KINDS)}"
        if name in names:
            name = f"{name} {i + 1}"
        names.add(name)
        apps.append({
            "app_id": f"APP-{i + 1:03d}", "name": name, "owner": rnd.choice(TEAMS),
            "tier": rnd.choices([0, 1, 2, 3], weights=[1, 3, 4, 2])[0],
            "data_classification": rnd.choice(CLASSES), "hosting": rnd.choice(HOSTING),
            "mfa": rnd.choice(MFA), "zero_trust": rnd.choice(ZT),
            "last_verified": f"2026-{rnd.randint(1, 11):02d}-{rnd.randint(1, 28):02d}",
        })

    def clean_account(rid, app, owner, account_type="user", admin=False):
        tier = app["tier"]
        vault = True if (tier <= 1 or admin) else rnd.random() < 0.5
        policy = rnd.choice([30, 60, 90])
        return {
            "record_type": "account", "record_id": rid, "system_id": app["app_id"],
            "account_type": account_type, "owner": owner, "status": "active",
            "has_mfa": "true", "sso_enabled": rnd.choice(["true", "false"]),
            "last_login_days": rnd.randint(0, 60), "vault_managed": str(vault).lower(),
            "last_rotated_days": rnd.randint(0, policy - 1) if vault else "",
            "rotation_policy_days": policy if vault else "",
            "shared_account": "false", "interactive_login": "false" if account_type == "service"
            else "true", "privilege_level": "admin" if admin else "standard",
            "system_tier": tier, "standing_or_jit": "jit" if admin else "",
            "approved_by_present": "true",
        }

    accounts, n = [], 0
    for p in range(cfg["people"]):
        person = f"EMP-{p + 1:04d}"
        for app in rnd.sample(apps, k=min(len(apps), rnd.randint(1, 3))):
            n += 1
            accounts.append(clean_account(f"ACC-{n:05d}", app, person,
                                          admin=rnd.random() < 0.12))
    for app in apps:
        n += 1
        accounts.append(clean_account(f"SVC-{n:05d}", app, app["owner"], account_type="service"))

    assets = []
    for i in range(cfg["assets"]):
        app = rnd.choice(apps)
        assets.append({"record_type": "asset", "record_id": f"HOST-{i + 1:05d}",
                       "system_id": app["app_id"], "owner": app["owner"],
                       "system_tier": app["tier"]})

    # ---- plant problems: each on its own record, so each yields exactly one finding
    key = []
    used = set()

    def pick(cond, k):
        pool = [a for a in accounts if a["record_id"] not in used and cond(a)]
        if len(pool) < k:
            raise ValueError(f"not enough records to plant {k} problems (have {len(pool)})")
        chosen = rnd.sample(pool, k)
        used.update(a["record_id"] for a in chosen)
        return chosen

    k = cfg["per_rule"]
    user = lambda a: a["account_type"] == "user"
    std = lambda a: user(a) and a["privilege_level"] == "standard"
    for a in pick(std, k):
        a["has_mfa"] = "false"
        key.append((a["record_id"], "R01-MFA-GAP"))
    for a in pick(std, k):
        a["last_login_days"] = rnd.randint(91, 400)
        key.append((a["record_id"], "R02-DORMANT"))
    for a in pick(std, k):
        a["owner"] = ""
        key.append((a["record_id"], "R03-ORPHAN-ACCOUNT"))
    for a in pick(lambda a: std(a) and a["vault_managed"] == "true", k):
        a["last_rotated_days"] = int(a["rotation_policy_days"]) + rnd.randint(10, 200)
        key.append((a["record_id"], "R05-ROTATION-OVERDUE"))
    for a in pick(lambda a: std(a) and a["system_tier"] <= 1, k):
        a["vault_managed"], a["last_rotated_days"], a["rotation_policy_days"] = "false", "", ""
        key.append((a["record_id"], "R06-UNVAULTED-ADMIN"))
    for a in pick(lambda a: user(a) and a["privilege_level"] == "admin", k):
        a["shared_account"] = "true"
        key.append((a["record_id"], "R07-SHARED-ADMIN"))
    for a in pick(lambda a: user(a) and a["privilege_level"] == "admin", k):
        a["standing_or_jit"], a["approved_by_present"] = "standing", "false"
        key.append((a["record_id"], "R08-STANDING-ADMIN"))
    for a in pick(lambda a: a["account_type"] == "service", min(k, len(apps) // 2)):
        a["interactive_login"] = "true"
        key.append((a["record_id"], "R09-SERVICE-INTERACTIVE"))
    for a in rnd.sample(assets, k):
        a["owner"] = ""
        key.append((a["record_id"], "R04-ASSET-NO-OWNER"))
    # traps: disabled accounts with no MFA and long idle time must not be flagged
    for a in pick(std, cfg["traps"]):
        a["status"], a["has_mfa"], a["last_login_days"] = "disabled", "false", rnd.randint(200, 900)

    changes = []
    for i in range(cfg["changes"]):
        app = rnd.choice(apps)
        changes.append({"change_id": f"CHG-{5001 + i}", "app_id": app["app_id"],
                        "summary": rnd.choice(CHANGE_TEXT),
                        "status": rnd.choice(CHANGE_STATUS), "requested_by": rnd.choice(TEAMS)})

    cmdb = {"organization": cfg["org"], "size": size, "as_of": AS_OF.isoformat(),
            "note": "Fictional data generated by make_cmdb.py. Not from any real organization.",
            "applications": apps, "assets": assets, "accounts": accounts, "changes": changes}
    return cmdb, sorted(key)


AS_OF = date(2026, 12, 1)
YN = {"true": "Yes", "false": "No"}


def _ago(days, fmt):
    if days in ("", None):
        return ""
    return (AS_OF - timedelta(days=int(days))).strftime(fmt)


def spreadsheet(acc, ast):
    """Small: a hand-kept spreadsheet."""
    a = [{"Account Name": r["record_id"], "Application": r["system_id"],
          "Account Type": "Service" if r["account_type"] == "service" else "User",
          "Owner": r["owner"], "Status": r["status"].title(),
          "MFA Enabled": YN[r["has_mfa"]], "SSO": YN[r["sso_enabled"]],
          "Days Since Last Login": r["last_login_days"], "In Vault": YN[r["vault_managed"]],
          "Days Since Rotation": r["last_rotated_days"],
          "Rotation Policy (days)": r["rotation_policy_days"],
          "Shared?": YN[r["shared_account"]], "Interactive Login": YN[r["interactive_login"]],
          "Access Level": r["privilege_level"].title(), "Tier": f"Tier {r['system_tier']}",
          "Access Model": {"jit": "JIT", "standing": "Standing"}.get(r["standing_or_jit"], ""),
          "Approval On File": YN[r["approved_by_present"]], "Notes": ""} for r in acc]
    s = [{"Asset Tag": r["record_id"], "Serial Number": "SN" + hashlib.sha256(r["record_id"].encode()).hexdigest()[:8].upper(),
          "Application": r["system_id"], "Owner": r["owner"], "Tier": f"Tier {r['system_tier']}",
          "Location": "HQ"} for r in ast]
    return a, s


def itsm(acc, ast):
    """Medium: an ITSM platform export with u_ fields, ISO dates, and names for sign-offs."""
    a = [{"u_account_id": r["record_id"], "u_business_service": r["system_id"],
          "u_account_class": "Service account" if r["account_type"] == "service" else "Human",
          "u_managed_by": r["owner"], "u_state": "Enabled" if r["status"] == "active" else "Disabled",
          "u_mfa_status": "Enrolled" if r["has_mfa"] == "true" else "Not enrolled",
          "u_sso": r["sso_enabled"], "u_last_login": _ago(r["last_login_days"], "%Y-%m-%d"),
          "u_pam_managed": r["vault_managed"],
          "u_credential_last_changed": _ago(r["last_rotated_days"], "%Y-%m-%d"),
          "u_rotation_interval_days": r["rotation_policy_days"], "u_shared": r["shared_account"],
          "u_interactive_logon": r["interactive_login"],
          "u_role": "Administrator" if r["privilege_level"] == "admin" else "User",
          "u_criticality": f"T{r['system_tier']}",
          "u_assignment_type": {"jit": "Eligible", "standing": "Permanent"}.get(r["standing_or_jit"], ""),
          "u_approved_by": "Change Advisory Board" if r["approved_by_present"] == "true" else "",
          "sys_updated_on": AS_OF.isoformat()} for r in acc]
    s = [{"serial_number": r["record_id"], "u_business_service": r["system_id"],
          "u_managed_by": r["owner"], "u_criticality": f"T{r['system_tier']}",
          "model_number": "M-100"} for r in ast]
    return a, s


def directory(acc, ast):
    """Large: directory and device inventory exports with TRUE/FALSE, Y/N, and US dates."""
    TF = {"true": "TRUE", "false": "FALSE"}
    Y = {"true": "Y", "false": "N"}
    a = [{"SamAccountName": r["record_id"], "AppCode": r["system_id"],
          "ObjectClass": "serviceAccount" if r["account_type"] == "service" else "user",
          "Custodian": r["owner"], "Enabled": "TRUE" if r["status"] == "active" else "FALSE",
          "MFARegistered": TF[r["has_mfa"]], "SSOEnabled": TF[r["sso_enabled"]],
          "LastLogonDate": _ago(r["last_login_days"], "%m/%d/%Y"), "Vaulted": Y[r["vault_managed"]],
          "CredentialLastChanged": _ago(r["last_rotated_days"], "%m/%d/%Y"),
          "MaxAgeDays": r["rotation_policy_days"], "IsShared": Y[r["shared_account"]],
          "AllowInteractiveLogon": Y[r["interactive_login"]],
          "AdminRights": "Yes" if r["privilege_level"] == "admin" else "No",
          "TierLevel": r["system_tier"],
          "GrantModel": {"jit": "Just-in-time", "standing": "Persistent"}.get(r["standing_or_jit"], ""),
          "SignOff": Y[r["approved_by_present"]], "Department": ""} for r in acc]
    s = [{"ProductNumber": r["record_id"], "AppCode": r["system_id"], "ManagedBy": r["owner"],
          "TierLevel": r["system_tier"], "OS": "Linux"} for r in ast]
    return a, s


DIALECTS = {"small": spreadsheet, "medium": itsm, "large": directory}


def write_outputs(size, cmdb, key):
    acc, ast = DIALECTS[size](cmdb["accounts"], cmdb["assets"])
    apps, chg = cmdb["applications"], cmdb["changes"]
    note = "Fictional data generated by make_cmdb.py. Not from any real organization."
    if size == "small":
        doc = {"organization": cmdb["organization"], "as_of": AS_OF.isoformat(), "note": note,
               "applications": apps, "assets": ast, "accounts": acc, "changes": chg}
        sheets = {"Applications": apps, "Assets": ast, "Accounts": acc, "Changes": chg}
    elif size == "medium":
        doc = {"export": {"source": "ITSM export", "organization": cmdb["organization"],
                          "exported_on": AS_OF.isoformat(), "note": note},
               "cmdb_ci_business_app": apps, "cmdb_ci_hardware": ast,
               "u_user_accounts": acc, "change_request": chg}
        sheets = {"Business Apps": apps, "Hardware CIs": ast, "User Accounts": acc,
                  "Change Requests": chg}
    else:
        doc = {"meta": {"as_of": AS_OF.isoformat(), "organization": cmdb["organization"],
                        "source": "Directory and device inventory export", "note": note},
               "Applications": apps, "Devices": ast, "Identities": acc, "Changes": chg}
        sheets = {"Applications": apps, "Devices": ast, "Identities": acc, "Changes": chg}
    about = [{"Field": "organization", "Value": cmdb["organization"]},
             {"Field": "as_of", "Value": AS_OF.isoformat()}, {"Field": "note", "Value": note}]
    (DATA / f"cmdb_{size}.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    write_xlsx(DATA / f"cmdb_{size}.xlsx", {"About": about, **sheets})
    (DATA / "answer_keys" / f"cmdb_{size}_answer_key.json").write_text(
        json.dumps({"size": size, "findings": key}, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", choices=list(SIZES), nargs="*", default=list(SIZES))
    args = ap.parse_args()
    (DATA / "answer_keys").mkdir(parents=True, exist_ok=True)
    for size in args.size:
        cmdb, key = build(size)
        write_outputs(size, cmdb, key)
        print(f"{size:>6}: {len(cmdb['applications'])} apps, {len(cmdb['assets'])} assets, "
              f"{len(cmdb['accounts'])} accounts, {len(cmdb['changes'])} changes, "
              f"{len(key)} planted findings")


if __name__ == "__main__":
    main()
