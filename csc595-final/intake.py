"""Step 1: read a CSV, JSON, or Excel export, refuse risky columns, hash the file,
and map its columns onto the canonical schema (normalize.py).

Accepted shapes:
- CSV: one row per record.
- JSON: a list of records, {"records": [...]}, or a CMDB with named tables
  (for example "assets"/"accounts", "cmdb_ci_hardware"/"u_user_accounts", "Devices"/"Identities").
- Excel (.xlsx): one sheet per table, named like the JSON tables, or a single sheet.
Application and change tables are not checked. An "as of" date (JSON "as_of"/"exported_on",
or an "About" sheet) is used to turn dates into day counts.
"""
import csv
import hashlib
import json
from datetime import date
from pathlib import Path

from normalize import _key, normalize, parse_date
from xlsx import read_xlsx, sheet_names

DENYLIST = ["password", "secret", "hash", "token", "key", "credential", "ssn", "dob"]
DENY_EXEMPT = {"credentiallastchanged"}  # a date, not a credential value
ASSET_WORDS = ("asset", "hardware", "device", "host", "server", "inventory", "ci_list")
ACCOUNT_WORDS = ("account", "user", "identit", "login")
AS_OF_KEYS = ("as_of", "asof", "exported_on", "export_date", "generated_on")


class IntakeRefused(Exception):
    """Raised when a file must not enter the tool."""


def sha256_of_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table_kind(name):
    n = str(name).lower()
    if "change" in n:
        return None
    if any(w in n for w in ACCOUNT_WORDS):
        return "account"
    if any(w in n for w in ASSET_WORDS):
        return "asset"
    return None


def _find_as_of(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in AS_OF_KEYS and isinstance(v, str) and parse_date(v):
                return parse_date(v)
        for v in obj.values():
            if isinstance(v, dict):
                d = _find_as_of(v)
                if d:
                    return d
    return None


def _json_tables(data):
    """Return [(table_name, rows)] for every list of records at the top or one level down."""
    if isinstance(data, list):
        return [("records", data)]
    tables = []
    for k, v in data.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            tables.append((k, v))
        elif isinstance(v, dict):
            tables += [(k2, v2) for k2, v2 in v.items()
                       if isinstance(v2, list) and v2 and isinstance(v2[0], dict)]
    return tables


def _check_columns(rows):
    columns = {str(k) for r in rows for k in r.keys()}
    bad = sorted(c for c in columns
                 if any(w in c.lower() for w in DENYLIST)
                 and _key(c) not in DENY_EXEMPT)
    if bad:
        raise IntakeRefused(
            "Refused: the file has restricted columns (" + ", ".join(bad) + "). "
            "Remove them and try again."
        )


def load_file_detailed(path):
    """Return {"rows", "sha256", "schema"}. Raises IntakeRefused for bad files."""
    path = Path(path)
    if not path.exists():
        raise IntakeRefused(f"File not found: {path.name}")
    suffix = path.suffix.lower()
    as_of, tables = None, []
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as f:
            tables = [(None, list(csv.DictReader(f)))]
    elif suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        as_of = _find_as_of(data)
        found = _json_tables(data)
        typed = [(n, r) for n, r in found if table_kind(n)]
        tables = typed or found[:1]
    elif suffix == ".xlsx":
        try:
            names = sheet_names(path)
            if "About" in names:
                about = {r.get("Field", ""): r.get("Value", "") for r in read_xlsx(path, "About")}
                as_of = next((parse_date(v) for k, v in about.items()
                              if str(k).lower() in AS_OF_KEYS and parse_date(v)), None)
            typed = [n for n in names if table_kind(n)]
            tables = [(n, read_xlsx(path, n)) for n in (typed or names[:1])]
        except IntakeRefused:
            raise
        except Exception:
            raise IntakeRefused("The Excel file could not be read.")
    else:
        raise IntakeRefused("Only .csv, .json, and .xlsx files are accepted.")

    if not any(rows for _, rows in tables):
        raise IntakeRefused("The file has no records.")
    rows, understood, ignored, dates = [], {}, [], 0
    for name, raw in tables:
        _check_columns(raw)
        canon, rep = normalize(raw, table_kind(name) if name else None, as_of or date.today())
        rows += canon
        understood.update(rep["understood"])
        ignored += [h for h in rep["ignored"] if h not in ignored]
        dates += rep["dates_converted"]
    schema = {"tables": [n for n, _ in tables if n], "understood": understood,
              "ignored": ignored, "dates_converted": dates,
              "as_of": (as_of or date.today()).isoformat(),
              "as_of_source": "file" if as_of else "today"}
    return {"rows": rows, "sha256": sha256_of_file(path), "schema": schema}


def load_file(path):
    """Return (rows, sha256). Raises IntakeRefused for bad files."""
    d = load_file_detailed(path)
    return d["rows"], d["sha256"]
