"""Step 2: nine deterministic checks. Thresholds live in checks.json."""
import json
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("checks.json")


def load_config(path=CONFIG_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _bool(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None  # blank or unknown


def _int(v):
    try:
        return int(float(str(v).strip()))
    except ValueError:
        return None


def _s(v):
    return str(v or "").strip().lower()


def _is_account(r):
    return _s(r.get("record_type")) == "account"


def _is_active(r):
    return _s(r.get("status")) == "active"


def _is_admin(r):
    return _s(r.get("privilege_level")) == "admin"


def mfa_gap(r, cfg):
    if _is_account(r) and _is_active(r) and _bool(r.get("has_mfa")) is False:
        return {"threshold": "has_mfa=false"}


def dormant(r, cfg):
    d = _int(r.get("last_login_days"))
    if _is_account(r) and _is_active(r) and d is not None and d > cfg["dormant_days"]:
        return {"threshold": f"> {cfg['dormant_days']} days"}


def orphaned_account(r, cfg):
    if _is_account(r) and not _s(r.get("owner")):
        return {"threshold": "owner empty"}


def asset_no_owner(r, cfg):
    if _s(r.get("record_type")) == "asset" and not _s(r.get("owner")):
        return {"threshold": "owner empty"}


def rotation_overdue(r, cfg):
    last, pol = _int(r.get("last_rotated_days")), _int(r.get("rotation_policy_days"))
    if (_is_account(r) and _bool(r.get("vault_managed")) is True
            and last is not None and pol is not None and last > pol):
        return {"threshold": f"> {pol} days (policy)"}


def unvaulted_admin(r, cfg):
    tier = _int(r.get("system_tier"))
    if (_is_account(r) and tier in cfg["admin_tiers"]
            and _bool(r.get("vault_managed")) is False):
        return {"threshold": f"tier in {cfg['admin_tiers']}"}


def shared_admin(r, cfg):
    if _is_account(r) and _bool(r.get("shared_account")) is True and _is_admin(r):
        return {"threshold": "shared + admin"}


def standing_admin(r, cfg):
    if (_is_account(r) and _is_admin(r) and _s(r.get("standing_or_jit")) == "standing"
            and _bool(r.get("approved_by_present")) is False):
        return {"threshold": "standing + no recorded sign-off"}


def service_interactive(r, cfg):
    if (_is_account(r) and _s(r.get("account_type")) == "service"
            and _bool(r.get("interactive_login")) is True):
        return {"threshold": "service + interactive"}


CHECKS = {
    "R01-MFA-GAP": (mfa_gap, "Active account without MFA"),
    "R02-DORMANT": (dormant, "Active account with no recent login"),
    "R03-ORPHAN-ACCOUNT": (orphaned_account, "Account with no owner"),
    "R04-ASSET-NO-OWNER": (asset_no_owner, "Asset with no owner"),
    "R05-ROTATION-OVERDUE": (rotation_overdue, "Vaulted account past its rotation policy"),
    "R06-UNVAULTED-ADMIN": (unvaulted_admin, "Privileged-tier account not vault managed"),
    "R07-SHARED-ADMIN": (shared_admin, "Shared account with admin privilege"),
    "R08-STANDING-ADMIN": (standing_admin, "Standing admin access with no recorded sign-off"),
    "R09-SERVICE-INTERACTIVE": (service_interactive, "Service account used interactively"),
}


def run_checks(rows, cfg=None, rule_ids=None):
    """Return a list of findings: rule_id, record_id, threshold, description."""
    cfg = cfg or load_config()
    findings = []
    for rule_id, (fn, desc) in CHECKS.items():
        if rule_ids is not None and rule_id not in rule_ids:
            continue
        for r in rows:
            hit = fn(r, cfg)
            if hit:
                findings.append({
                    "rule_id": rule_id,
                    "record_id": r.get("record_id"),
                    "threshold": hit["threshold"],
                    "description": desc,
                })
    return findings
