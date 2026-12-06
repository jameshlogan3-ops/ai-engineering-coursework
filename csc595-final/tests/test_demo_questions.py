import csv
from pathlib import Path

from checks import load_config, run_checks
from explain import explain
from route import DEMO_QUESTIONS, route

HERE = Path(__file__).parent
with (HERE / "labeled_sample.csv").open(newline="", encoding="utf-8") as f:
    ROWS = list(csv.DictReader(f))


def test_four_demo_questions():
    assert len(DEMO_QUESTIONS) == 4


def test_routed_findings_match_direct_checks():
    cfg = load_config()
    for text, rules in DEMO_QUESTIONS:
        assert route(text) == rules
        routed = run_checks(ROWS, cfg, rule_ids=route(text))
        direct = [f for f in run_checks(ROWS, cfg) if f["rule_id"] in rules]
        assert routed == direct


def test_unknown_question_routes_to_nothing():
    assert route("What is a good banana bread recipe?") == []
    assert route("") == []


def test_explanation_has_every_id_and_no_approval_words():
    findings = run_checks(ROWS, load_config())
    text = explain(findings)
    for f in findings:
        assert f["rule_id"] in text and f["record_id"] in text
    assert "approv" not in text.lower()
    assert "closed" not in text.lower()
