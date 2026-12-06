import csv
import json
from pathlib import Path

from checks import load_config, run_checks
from minimize import (ALLOWLIST, build_payload, load_mapping, log_outbound,
                      reidentify, reverse_map)

HERE = Path(__file__).parent
with (HERE / "labeled_sample.csv").open(newline="", encoding="utf-8") as f:
    ROWS = list(csv.DictReader(f))


def test_field_outside_allowlist_not_in_payload():
    rows = [dict(r, owner="Alice Smith", secret_note="x") for r in ROWS]
    findings = run_checks(rows, load_config())
    text = json.dumps(build_payload(findings, rows))
    assert "Alice Smith" not in text and "secret_note" not in text


def test_payload_row_cap():
    findings = run_checks(ROWS, load_config()) * 3
    p = build_payload(findings, ROWS)
    assert p["rows_included"] <= 20 and len(p["rows"]) <= 20
    assert p["total_findings"] == len(findings)


def test_only_allowlisted_keys():
    p = build_payload(run_checks(ROWS, load_config()), ROWS)
    allowed = set(ALLOWLIST) | {"rule_id", "threshold", "record_id", "system_id"}
    for row in p["rows"]:
        assert set(row) <= allowed


def test_leak_no_real_name_in_payload():
    rows = [dict(r) for r in ROWS]
    mapping = load_mapping()
    real = list(mapping)[0]
    rows[1]["record_id"] = real          # a real name used as an ID
    rows[1]["system_id"] = list(mapping)[2]
    findings = run_checks(rows, load_config())
    text = json.dumps(build_payload(findings, rows, mapping))
    for name in mapping:
        assert name not in text


def test_payload_logged_before_send(tmp_path):
    p = build_payload(run_checks(ROWS, load_config()), ROWS)
    log = tmp_path / "logs" / "outbound.jsonl"
    entry = log_outbound(p, "test-model", log)
    assert log.exists() and entry["row_count"] == p["rows_included"]


def test_reidentify_restores_real_ids_locally():
    findings = run_checks(ROWS, load_config())
    p = build_payload(findings, ROWS)
    reply = "Review " + ", ".join(r["record_id"] for r in p["rows"][:3])
    back = reidentify(reply, reverse_map(findings, ROWS))
    for f in findings[:3]:
        assert f["record_id"] in back
