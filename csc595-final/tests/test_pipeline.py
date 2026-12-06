from pathlib import Path

from pipeline import run_pipeline

SAMPLE = Path(__file__).parent / "labeled_sample.csv"
Q = "Which accounts are missing MFA?"


def fake_ok(question, payload):
    return "Three accounts lack MFA; a reviewer should look at them."


def fake_boom(question, payload):
    raise RuntimeError("api down")


def fake_claim(question, payload):
    return "CHG-1 is approved."


def guard(text):
    return "[blocked]" if "is approved" in text else text


def test_model_path(tmp_path):
    r = run_pipeline(Q, SAMPLE, fake_ok, guard)
    assert r["source"] == "model"


def test_model_failure_falls_back_to_template():
    r = run_pipeline(Q, SAMPLE, fake_boom, guard)
    assert r["source"] == "template" and "R01-MFA-GAP" in r["answer"]


def test_guard_blocks_claim_and_uses_template():
    r = run_pipeline(Q, SAMPLE, fake_claim, guard)
    assert r["source"] == "template" and "approved" not in r["answer"].lower()


def test_no_model_uses_template():
    assert run_pipeline(Q, SAMPLE)["source"] == "template"


def test_unrouted_question():
    assert run_pipeline("banana bread?", SAMPLE)["source"] == "unrouted"


def test_refused_file(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("record_id,password\nA,x\n")
    assert run_pipeline(Q, bad)["source"] == "refused"
