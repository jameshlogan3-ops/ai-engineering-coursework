"""Step 3: map a question to checks. No model involved.
Only used when a data file is loaded (see core.answer)."""
import re

# Demo questions: exact matches route first. Edit these to match your demo script.
DEMO_QUESTIONS = [
    ("Which accounts are missing MFA?", ["R01-MFA-GAP"]),
    ("Which accounts are dormant or orphaned?", ["R02-DORMANT", "R03-ORPHAN-ACCOUNT"]),
    ("Which privileged accounts are not in the vault?",
     ["R06-UNVAULTED-ADMIN", "R07-SHARED-ADMIN", "R08-STANDING-ADMIN"]),
    ("Which assets or accounts have no owner?", ["R03-ORPHAN-ACCOUNT", "R04-ASSET-NO-OWNER"]),
]

KEYWORDS = [
    (("mfa", "multi-factor", "multifactor"), ["R01-MFA-GAP"]),
    (("dormant", "stale", "inactive"), ["R02-DORMANT"]),
    (("orphan", "no owner", "missing owner", "unowned"),
     ["R03-ORPHAN-ACCOUNT", "R04-ASSET-NO-OWNER"]),
    (("rotation", "rotate"), ["R05-ROTATION-OVERDUE"]),
    (("vault", "privileged", "admin"),
     ["R06-UNVAULTED-ADMIN", "R07-SHARED-ADMIN", "R08-STANDING-ADMIN"]),
    (("service account", "interactive"), ["R09-SERVICE-INTERACTIVE"]),
    (("logged in", "last login", "last logon", "not logged"), ["R02-DORMANT"]),
    (("access review", "recertif", "attestation"),
     ["R02-DORMANT", "R03-ORPHAN-ACCOUNT", "R08-STANDING-ADMIN"]),
]
# Short words matched as whole words only ("pam" must not match "spam").
WHOLE_WORDS = [
    (("pam", "pim", "cyberark"), ["R06-UNVAULTED-ADMIN", "R07-SHARED-ADMIN", "R08-STANDING-ADMIN"]),
]


def route(question):
    """Return a list of rule IDs, or [] if the question maps to no check."""
    q = (question or "").strip().lower()
    if not q:
        return []
    for text, rules in DEMO_QUESTIONS:
        if q == text.lower():
            return list(rules)
    found = []
    for words, rules in KEYWORDS:
        if any(w in q for w in words):
            found += [r for r in rules if r not in found]
    tokens = set(re.findall(r"[a-z0-9]+", q))
    for words, rules in WHOLE_WORDS:
        if tokens & set(words):
            found += [r for r in rules if r not in found]
    return found
