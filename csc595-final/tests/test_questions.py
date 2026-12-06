"""Plain-English questions a reviewer would ask (Zip 7): new keywords, checks that
found nothing are reported, and the model is told to answer the question first."""
from pathlib import Path

import core
from explain import explain
from minimize import build_payload
from pipeline import run_pipeline
from route import route

DEMO = Path(__file__).resolve().parent.parent / "data" / "accounts_demo.csv"
VAULT = ["R06-UNVAULTED-ADMIN", "R07-SHARED-ADMIN", "R08-STANDING-ADMIN"]


def test_new_wordings_reach_the_right_checks():
    assert route("Which accounts are not managed by PAM?") == VAULT
    assert route("Which accounts need an access review?") == [
        "R02-DORMANT", "R03-ORPHAN-ACCOUNT", "R08-STANDING-ADMIN"]
    assert route("Which accounts haven't logged in for 90 days?") == ["R02-DORMANT"]


def test_short_words_match_whole_words_only():
    assert route("Any spam accounts?") == []
    assert route("What's the latest status?") == []


def test_checks_with_no_findings_are_reported(tmp_path):
    clean = tmp_path / "clean.csv"
    lines = DEMO.read_text(encoding="utf-8").splitlines()
    keep = [l for l in lines[1:] if l.split(",")[1] in ("ACC-006", "ACC-016")]
    clean.write_text("\n".join([lines[0]] + keep) + "\n", encoding="utf-8")
    r = run_pipeline("When were the unvaulted accounts rotated according to policy?", clean)
    assert "Checks run with no findings: R05-ROTATION-OVERDUE, R07-SHARED-ADMIN." in r["answer"]
    assert explain([], ["R01-MFA-GAP"]).endswith("Checks run with no findings: R01-MFA-GAP.")


def test_payload_shows_zero_for_checks_that_ran():
    p = build_payload([], [], mapping={}, checks_run=["R05-ROTATION-OVERDUE"])
    assert p["totals_by_rule"] == {"R05-ROTATION-OVERDUE": 0}


def test_model_is_told_to_answer_the_question_first():
    assert "answer the user's question directly" in core.FINDINGS_PROMPT
    assert "totals_by_rule shows 0" in core.FINDINGS_PROMPT


def test_rotation_fields_reach_the_model(monkeypatch):
    sent = []

    def fake(cfg, system, msg):
        sent.append(msg)
        return {"text": "ok, a person should review", "input_tokens": 1, "output_tokens": 1}
    for name in list(core.PROVIDERS):
        monkeypatch.setitem(core.PROVIDERS, name, fake)
    core.answer("When were the unvaulted accounts rotated according to policy?", data_path=DEMO)
    assert '"last_rotated_days"' in sent[0] and '"rotation_policy_days"' in sent[0]
    assert '"R05-ROTATION-OVERDUE": 1' in sent[0]


def test_snapshot_fallback_with_a_file_says_so(monkeypatch):
    for name in list(core.PROVIDERS):
        monkeypatch.setitem(core.PROVIDERS, name,
                            lambda cfg, s, q: {"text": "Finance requested it."})
    r = core.answer("Who requested CHG-3314?", data_path=DEMO)
    assert r["source"] == "snapshot" and "answered from the CMDB snapshot" in r["note"]
