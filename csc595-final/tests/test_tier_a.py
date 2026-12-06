"""Local-only mode, what-was-sent info, max_tokens config, web page, scale."""
import json
import time
import urllib.error
from pathlib import Path

import pytest

import app
import core
from checks import run_checks
from minimize import ALLOWLIST
from scale_test import make_rows

HERE = Path(__file__).resolve().parent.parent
DEMO = HERE / "data" / "accounts_demo.csv"
REFUSED = HERE / "data" / "refused_demo_password_column.csv"


@pytest.fixture
def capture_post(monkeypatch):
    """Replace the network call; record every URL and body."""
    calls = []

    def fake_post(url, body, headers):
        calls.append({"url": url, "body": body})
        if "11434" in url:
            return {"message": {"content": "local reply"}, "prompt_eval_count": 5,
                    "eval_count": 3, "done_reason": "stop"}
        return {"content": [{"type": "text", "text": "hosted reply"}],
                "usage": {"input_tokens": 5, "output_tokens": 3}, "stop_reason": "max_tokens"}

    monkeypatch.setattr(core, "_post", fake_post)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return calls


# ---- local-only mode
def test_local_mode_never_calls_a_hosted_url(capture_post):
    for q, d in [("What is the MFA status for the Payroll Gateway?", None),
                 ("Which accounts are missing MFA?", DEMO)]:
        r = core.answer(q, data_path=d, local_only=True)
        assert r["mode"] == "local"
    assert capture_post and all(c["url"].startswith("http://localhost:11434") for c in capture_post)


def test_local_mode_refuses_a_hosted_model(capture_post):
    with pytest.raises(RuntimeError):
        core.answer("hello", model_key="anthropic-claude-haiku-5-5", local_only=True)
    assert capture_post == []


def test_hosted_is_the_default(capture_post):
    assert core.answer("What is the MFA status for the Payroll Gateway?")["mode"] == "hosted"


# ---- max_tokens from config, stop reason recorded
def test_max_tokens_comes_from_models_json(capture_post):
    r = core.answer("What is the MFA status for the Payroll Gateway?")
    cfg = core.load_models()["models"]["anthropic-claude-haiku-5-5"]
    assert capture_post[0]["body"]["max_tokens"] == cfg["max_tokens"]
    assert r["stop_reason"] == "max_tokens"


# ---- what was sent
def test_pipeline_reports_only_allowlisted_fields(capture_post):
    r = core.answer("Which accounts are missing MFA?", data_path=DEMO)
    out = r["outbound"]
    assert set(out["field_names"]) <= set(ALLOWLIST) | {"rule_id", "threshold", "record_id",
                                                         "system_id"}
    assert out["row_count"] == 3 and len(out["payload_sha256"]) == 64


def test_snapshot_path_reports_full_snapshot(capture_post):
    r = core.answer("What is the MFA status for the Payroll Gateway?")
    assert r["outbound"]["what"].startswith("full CMDB snapshot") and r["outbound"]["row_count"] == 10


def test_refused_file_sends_nothing(capture_post):
    r = core.answer("Which accounts are missing MFA?", data_path=REFUSED)
    assert r["source"] == "refused" and not r.get("outbound") and capture_post == []


# ---- web page
def test_page_shows_mode_demo_buttons_and_sent_panel():
    page = app.render(mode="local")
    assert "Local only" in page and "Nothing leaves this machine" in page
    for label, _, _ in app.DEMOS:
        assert label in page
    result = {"mode": "hosted", "outbound": {"field_names": ["has_mfa", "record_id"],
                                             "row_count": 3, "payload_sha256": "a" * 64}}
    assert "3 row(s)" in app.sent_panel(result) and "has_mfa" in app.sent_panel(result)
    assert "nothing was sent" in app.sent_panel({"outbound": None})


def test_demo_files_exist():
    for _, _, f in app.DEMOS:
        assert f == "" or f in app.data_files()


def test_local_mode_with_ollama_down_falls_back_to_template(monkeypatch):
    def down(url, body, headers):
        raise urllib.error.URLError("connection refused")
    monkeypatch.setattr(core, "_post", down)
    r = core.answer("Which accounts are missing MFA?", data_path=DEMO, local_only=True)
    assert r["source"] == "template" and "R01-MFA-GAP" in r["text"]


# ---- scale
def test_checks_scale_10k_rows_quickly():
    rows = make_rows(10_000)
    t0 = time.perf_counter()
    findings = run_checks(rows)
    assert time.perf_counter() - t0 < 5 and len(findings) > 0
