"""Step 5: build the smallest payload that may leave the machine, and log it."""
import hashlib
import json
import time
from pathlib import Path

HERE = Path(__file__).parent
ALLOWLIST = [
    "has_mfa", "sso_enabled", "last_login_days",
    "vault_managed", "last_rotated_days", "rotation_policy_days",
    "shared_account", "interactive_login",
    "privilege_level", "system_tier", "standing_or_jit", "approved_by_present",
]
ID_FIELDS = ["record_id", "system_id"]
MAX_ROWS = 20
LOG_PATH = HERE / "logs" / "outbound.jsonl"


def load_mapping():
    """Local mapping if present, else the committed example."""
    for name in ("mapping.local.json", "mapping.example.json"):
        p = HERE / name
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return {}


def pseudonym(value, mapping):
    if value in mapping:
        return mapping[value]
    return "ID-" + hashlib.sha256(str(value).encode()).hexdigest()[:8]


def build_payload(findings, rows, mapping=None, max_rows=MAX_ROWS, checks_run=None):
    mapping = load_mapping() if mapping is None else mapping
    by_id = {r.get("record_id"): r for r in rows}
    totals = {r: 0 for r in (checks_run or [])}  # checks that ran and found nothing show 0
    for f in findings:
        totals[f["rule_id"]] = totals.get(f["rule_id"], 0) + 1
    out_rows = []
    for f in findings[:max_rows]:
        src = by_id.get(f["record_id"], {})
        row = {
            "rule_id": f["rule_id"],
            "threshold": f["threshold"],
            "record_id": pseudonym(f["record_id"], mapping),
        }
        if src.get("system_id"):
            row["system_id"] = pseudonym(src["system_id"], mapping)
        for k in ALLOWLIST:
            if k in src and src[k] != "":
                row[k] = src[k]
        out_rows.append(row)
    return {
        "total_findings": len(findings),
        "totals_by_rule": totals,
        "rows_included": len(out_rows),
        "rows": out_rows,
    }


def reverse_map(findings, rows, mapping=None):
    """Pseudonym -> real ID, for the records in this payload. Stays on this machine."""
    mapping = load_mapping() if mapping is None else mapping
    by_id = {r.get("record_id"): r for r in rows}
    rev = {}
    for f in findings:
        rid = f["record_id"]
        rev[pseudonym(rid, mapping)] = rid
        sid = by_id.get(rid, {}).get("system_id")
        if sid:
            rev[pseudonym(sid, mapping)] = sid
    return rev


def ids_in_text(text, rows):
    """Record and system IDs from the file that appear in a piece of text."""
    found = set()
    for r in rows:
        for k in ID_FIELDS:
            v = r.get(k)
            if v and v in text:
                found.add(v)
    return found


def pseudonymize_text(text, rows, mapping=None):
    """Replace real IDs from the file with pseudonyms, e.g. in the user's question.
    Returns (new_text, {pseudonym: real_id})."""
    mapping = load_mapping() if mapping is None else mapping
    rev = {}
    for real in sorted(ids_in_text(text, rows), key=len, reverse=True):
        code = pseudonym(real, mapping)
        text = text.replace(real, code)
        rev[code] = real
    return text, rev


def reidentify(text, rev):
    """Swap pseudonyms in a model reply back to real IDs, locally, after the call."""
    for code in sorted(rev, key=len, reverse=True):
        text = text.replace(code, rev[code])
    return text


def log_outbound(payload, model, log_path=None):
    """Write the payload record BEFORE anything is sent."""
    log_path = Path(log_path or LOG_PATH)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, sort_keys=True)
    entry = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "model": model,
        "field_names": sorted({k for r in payload["rows"] for k in r}),
        "row_count": payload["rows_included"],
        "payload_sha256": hashlib.sha256(text.encode()).hexdigest(),
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry
