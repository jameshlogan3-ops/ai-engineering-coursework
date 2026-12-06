"""Map differently structured CMDB exports onto one schema (see docs/schema.md).

Organizations name and format the same facts differently: "MFA Enabled: Yes",
"u_mfa_status: Enrolled", "MFARegistered: TRUE"; "Asset Tag", "serial_number",
"ProductNumber"; last login as days, as 2026-11-03, or as 11/03/2026.
normalize(rows, record_type, as_of) returns rows in the canonical schema plus a
report of which columns were understood, which were ignored, and how many
dates were converted. Thresholds and checks never change; only the input is mapped.
"""
import re
from datetime import date, datetime, timedelta

# canonical field -> header aliases, most specific first (compared lowercase, letters/digits only)
ALIASES = {
    "record_type": ["recordtype", "citype", "objecttype"],
    "record_id": ["recordid", "accountid", "accountname", "samaccountname", "username", "userid",
                  "loginname", "assettag", "serialnumber", "productnumber", "ciname", "hostname",
                  "deviceid", "serial"],
    "system_id": ["systemid", "appid", "appcode", "application", "applicationid",
                  "businessservice", "system"],
    "account_type": ["accounttype", "accountclass", "objectclass", "usertype", "identitytype"],
    "owner": ["owner", "ownedby", "managedby", "custodian", "accountowner", "assignedto"],
    "status": ["status", "accountstatus", "state", "enabled", "accountenabled"],
    "has_mfa": ["hasmfa", "mfaenabled", "mfastatus", "mfaregistered", "mfaenrolled", "mfa",
                "multifactor"],
    "sso_enabled": ["ssoenabled", "sso", "singlesignon"],
    "last_login_days": ["lastlogindays", "dayssincelastlogin", "dayssincelogin", "daysinactive",
                        "lastlogin", "lastlogon", "lastlogondate", "lastlogindate", "lastsignin"],
    "vault_managed": ["vaultmanaged", "invault", "vaulted", "pammanaged", "managedbypam", "vault"],
    "last_rotated_days": ["lastrotateddays", "dayssincerotation", "lastrotated",
                          "credentiallastchanged", "lastrotationdate"],
    "rotation_policy_days": ["rotationpolicydays", "rotationpolicy", "rotationintervaldays",
                             "maxagedays"],
    "shared_account": ["sharedaccount", "shared", "isshared"],
    "interactive_login": ["interactivelogin", "interactivelogon", "allowinteractivelogon",
                          "interactive"],
    "privilege_level": ["privilegelevel", "accesslevel", "adminrights", "privilege", "role",
                        "isadmin"],
    "system_tier": ["systemtier", "tier", "tierlevel", "criticality", "assettier"],
    "standing_or_jit": ["standingorjit", "accessmodel", "assignmenttype", "grantmodel",
                        "accesstype"],
    "approved_by_present": ["approvedbypresent", "approvalonfile", "signoff", "approved",
                            "approvedby", "approver"],
}
# fields whose source may be a date instead of a day count
DATE_FIELDS = {"last_login_days", "last_rotated_days"}
# Excel stores typed dates as serial day numbers; 20000 is May 1954, far beyond any day count
EXCEL_EPOCH = date(1899, 12, 30)
EXCEL_SERIAL_MIN = 20000
# aliases whose value is a name (non-blank means a sign-off exists)
NAME_MEANS_TRUE = {"approvedby", "approver"}
TRUE = {"true", "yes", "y", "1", "enabled", "enrolled", "registered", "on", "t"}
FALSE = {"false", "no", "n", "0", "disabled", "notenrolled", "notregistered", "off", "f", "none"}


def _key(header):
    h = re.sub(r"^(u|x|cmdb|ci)_", "", str(header).strip().lower())
    return re.sub(r"[^a-z0-9]", "", h)


def map_headers(headers):
    """Return ({raw_header: (canonical, alias)}, [ignored headers])."""
    keys = {h: _key(h) for h in headers}
    mapping, taken = {}, set()
    for canon, aliases in ALIASES.items():
        for alias in aliases:
            hit = next((h for h, k in keys.items() if k == alias and h not in mapping), None)
            if hit is not None:
                mapping[hit] = (canon, alias)
                taken.add(canon)
                break
    ignored = [h for h in headers if h not in mapping]
    return mapping, ignored


def parse_date(text):
    text = str(text).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def _bool(text):
    s = re.sub(r"[^a-z0-9]", "", str(text).strip().lower())
    if s in TRUE:
        return "true"
    if s in FALSE:
        return "false"
    return ""


def _value(canon, alias, raw, as_of, counts):
    raw = "" if raw is None else str(raw).strip()
    if canon in DATE_FIELDS:
        if raw == "":
            return ""
        if re.fullmatch(r"-?\d+(\.\d+)?", raw):
            num = float(raw)
            if num >= EXCEL_SERIAL_MIN:  # an Excel date cell (days since 1899-12-30)
                counts["dates"] += 1
                return str((as_of - (EXCEL_EPOCH + timedelta(days=int(num)))).days)
            return str(int(num))
        d = parse_date(raw)
        if d is None:
            return ""
        counts["dates"] += 1
        return str((as_of - d).days)
    if canon == "approved_by_present" and alias in NAME_MEANS_TRUE:
        return "true" if raw else "false"
    if canon in ("has_mfa", "sso_enabled", "vault_managed", "shared_account",
                 "interactive_login", "approved_by_present"):
        return _bool(raw)
    if canon == "status":
        b = _bool(raw)
        if b:
            return "active" if b == "true" else "disabled"
        s = raw.lower()
        return "active" if s in ("active", "enabled") else ("disabled" if s else "")
    if canon == "account_type":
        s = raw.lower()
        if any(w in s for w in ("service", "svc", "non-human", "nonhuman", "system")):
            return "service"
        return "user" if s else ""
    if canon == "privilege_level":
        s = raw.lower()
        if _bool(s) == "true" or any(w in s for w in ("admin", "privileged", "elevated", "root")):
            return "admin"
        return "standard" if s else ""
    if canon == "system_tier":
        m = re.search(r"\d", raw)
        return m.group(0) if m else ""
    if canon == "standing_or_jit":
        s = raw.lower()
        if any(w in s for w in ("standing", "permanent", "persistent")):
            return "standing"
        if any(w in s for w in ("jit", "just-in-time", "just in time", "eligible", "time-bound")):
            return "jit"
        return ""
    if canon == "record_type":
        s = raw.lower()
        if any(w in s for w in ("asset", "host", "server", "device", "hardware")):
            return "asset"
        return "account" if s else ""
    if canon == "rotation_policy_days":
        m = re.search(r"\d+", raw)
        return m.group(0) if m else ""
    return raw


def normalize(rows, record_type=None, as_of=None):
    """Return (canonical_rows, report)."""
    as_of = as_of or date.today()
    headers = list(dict.fromkeys(h for r in rows for h in r.keys()))
    mapping, ignored = map_headers(headers)
    counts = {"dates": 0}
    out = []
    for r in rows:
        row = {}
        for raw_h, (canon, alias) in mapping.items():
            row[canon] = _value(canon, alias, r.get(raw_h), as_of, counts)
        if not row.get("record_type"):
            row["record_type"] = record_type or (
                "account" if any(k in row for k in ("has_mfa", "privilege_level", "status"))
                else "asset")
        out.append(row)
    report = {
        "understood": {h: c for h, (c, _) in mapping.items()},
        "ignored": ignored,
        "dates_converted": counts["dates"],
        "as_of": as_of.isoformat(),
    }
    return out, report
