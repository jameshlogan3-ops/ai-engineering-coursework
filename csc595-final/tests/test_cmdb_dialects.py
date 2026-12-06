"""The three notional CMDBs use different field names, formats and structures.
Every planted problem must be found, and nothing else, in both JSON and Excel."""
import json
from datetime import date

import pytest

from checks import run_checks
from intake import IntakeRefused, load_file_detailed
from normalize import map_headers, normalize

from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def _key(size):
    data = json.loads((DATA / "answer_keys" / f"cmdb_{size}_answer_key.json").read_text())
    return sorted(tuple(x) for x in data["findings"])


@pytest.mark.parametrize("size", ["small", "medium", "large"])
@pytest.mark.parametrize("ext", ["json", "xlsx"])
def test_checks_match_answer_key_exactly(size, ext):
    d = load_file_detailed(DATA / f"cmdb_{size}.{ext}")
    found = sorted((f["record_id"], f["rule_id"]) for f in run_checks(d["rows"]))
    assert found == _key(size)


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_json_and_excel_read_the_same(size):
    a = load_file_detailed(DATA / f"cmdb_{size}.json")
    b = load_file_detailed(DATA / f"cmdb_{size}.xlsx")
    assert a["rows"] == b["rows"]
    assert a["schema"]["as_of"] == b["schema"]["as_of"] == "2026-12-01"
    assert a["schema"]["as_of_source"] == "file"


def test_each_size_uses_a_different_dialect():
    heads = {}
    for size in ("small", "medium", "large"):
        heads[size] = set(load_file_detailed(DATA / f"cmdb_{size}.json")["schema"]["understood"])
    assert {"Asset Tag", "MFA Enabled"} <= heads["small"]
    assert {"serial_number", "u_mfa_status", "u_last_login"} <= heads["medium"]
    assert {"ProductNumber", "MFARegistered", "LastLogonDate"} <= heads["large"]
    assert not (heads["small"] & heads["medium"] & heads["large"])


def test_header_aliases_map_to_one_field():
    for h in ("Serial Number", "serial_number", "ProductNumber", "Asset Tag", "SamAccountName"):
        mapping, _ = map_headers([h])
        assert mapping[h][0] == "record_id", h
    for h in ("MFA Enabled", "u_mfa_status", "MFARegistered"):
        assert map_headers([h])[0][h][0] == "has_mfa", h


def test_values_and_dates_are_normalized():
    as_of = date(2026, 12, 1)
    rows = [
        {"u_account_id": "A1", "u_state": "Enabled", "u_mfa_status": "Not enrolled",
         "u_last_login": "2026-11-01", "u_role": "Administrator", "u_criticality": "T0",
         "u_approved_by": "Change Advisory Board", "u_assignment_type": "Eligible"},
        {"SamAccountName": "A2", "Enabled": "FALSE", "MFARegistered": "TRUE",
         "LastLogonDate": "11/21/2026", "AdminRights": "No", "TierLevel": "2",
         "SignOff": "N", "GrantModel": "Persistent"},
    ]
    a, rep = normalize(rows[:1], "account", as_of)
    assert a[0] == {"record_id": "A1", "status": "active", "has_mfa": "false",
                    "last_login_days": "30", "privilege_level": "admin", "system_tier": "0",
                    "approved_by_present": "true", "standing_or_jit": "jit",
                    "record_type": "account"}
    assert rep["dates_converted"] == 1
    b, _ = normalize(rows[1:], "account", as_of)
    assert b[0]["status"] == "disabled" and b[0]["has_mfa"] == "true"
    assert b[0]["last_login_days"] == "10" and b[0]["privilege_level"] == "standard"
    assert b[0]["approved_by_present"] == "false" and b[0]["standing_or_jit"] == "standing"


def test_unknown_columns_are_reported_not_guessed():
    _, rep = normalize([{"Asset Tag": "X", "Location": "HQ"}], "asset", date(2026, 12, 1))
    assert rep["ignored"] == ["Location"]


def test_denylist_still_applies_to_dialect_files(tmp_path):
    p = tmp_path / "users.json"
    p.write_text(json.dumps({"Identities": [{"SamAccountName": "a", "PasswordHash": "x"}]}))
    with pytest.raises(IntakeRefused):
        load_file_detailed(p)


def test_pipeline_and_page_show_the_column_mapping():
    import app
    from pipeline import run_pipeline
    r = run_pipeline("Which privileged accounts are not in the vault?", DATA / "cmdb_medium.xlsx")
    assert r["source"] == "template" and r["schema"]["dates_converted"] > 0
    panel = app.schema_panel(r)
    assert "u_pam_managed" in panel and "vault_managed" in panel and "2026-12-01" in panel


def test_excel_date_serials_become_day_counts():
    # 46327 is 2026-11-01 in Excel's date system; 30 days before 2026-12-01
    rows, rep = normalize([{"LastLogonDate": "46327", "Days Since Rotation": "45"}], "account",
                          date(2026, 12, 1))
    assert rows[0]["last_login_days"] == "30" and rows[0]["last_rotated_days"] == "45"
    assert rep["dates_converted"] == 1
