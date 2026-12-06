import csv
import json
from pathlib import Path

import pytest
from checks import CHECKS, load_config, run_checks

HERE = Path(__file__).parent
CFG = load_config()
CLEAN = {
    "record_type": "account", "record_id": "T-1", "system_id": "sys", "account_type": "user",
    "owner": "o", "status": "active", "has_mfa": "true", "sso_enabled": "true",
    "last_login_days": "5", "vault_managed": "true", "last_rotated_days": "10",
    "rotation_policy_days": "90", "shared_account": "false", "interactive_login": "false",
    "privilege_level": "standard", "system_tier": "2", "standing_or_jit": "jit",
    "approved_by_present": "true",
}
POSITIVE = {
    "R01-MFA-GAP": {"has_mfa": "false"},
    "R02-DORMANT": {"last_login_days": "91"},
    "R03-ORPHAN-ACCOUNT": {"owner": ""},
    "R04-ASSET-NO-OWNER": {"record_type": "asset", "owner": ""},
    "R05-ROTATION-OVERDUE": {"last_rotated_days": "91"},
    "R06-UNVAULTED-ADMIN": {"system_tier": "0", "vault_managed": "false"},
    "R07-SHARED-ADMIN": {"shared_account": "true", "privilege_level": "admin"},
    "R08-STANDING-ADMIN": {"privilege_level": "admin", "standing_or_jit": "standing",
                           "approved_by_present": "false"},
    "R09-SERVICE-INTERACTIVE": {"account_type": "service", "interactive_login": "true"},
}


def ids(rows):
    return {f["rule_id"] for f in run_checks(rows, CFG)}


def test_every_check_has_a_positive_case():
    assert set(POSITIVE) == set(CHECKS)


@pytest.mark.parametrize("rule", sorted(POSITIVE))
def test_positive(rule):
    assert rule in ids([{**CLEAN, **POSITIVE[rule]}])


@pytest.mark.parametrize("rule", sorted(POSITIVE))
def test_negative(rule):
    assert rule not in ids([CLEAN])


def test_finding_has_rule_record_threshold():
    f = run_checks([{**CLEAN, "has_mfa": "false"}], CFG)[0]
    assert f["rule_id"] and f["record_id"] == "T-1" and f["threshold"]


def test_labeled_sample_matches_exactly():
    with (HERE / "labeled_sample.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    got = {(x["record_id"], x["rule_id"]) for x in run_checks(rows, CFG)}
    want = {tuple(x) for x in json.loads((HERE / "labeled_findings.json").read_text())}
    assert got == want
