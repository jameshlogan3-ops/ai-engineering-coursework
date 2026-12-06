"""core.answer() wiring: old path unchanged without a file; pipeline with a file."""
import csv
from pathlib import Path

import pytest

import core

HERE = Path(__file__).resolve().parent.parent
DEMO = HERE / "data" / "accounts_demo.csv"
REFUSED = HERE / "data" / "refused_demo_password_column.csv"


def fake_provider(text, calls):
    def call(cfg, system, question):
        calls.append(system)
        return {"text": text(question) if callable(text) else text,
                "input_tokens": 11, "output_tokens": 7}
    return call


@pytest.fixture
def patch_provider(monkeypatch):
    def apply(text):
        calls = []
        for name in list(core.PROVIDERS):
            monkeypatch.setitem(core.PROVIDERS, name, fake_provider(text, calls))
        return calls
    return apply


def eval_rows():
    with (HERE / "eval_set.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_snapshot_rows_never_enter_pipeline(monkeypatch, patch_provider):
    """The original 50 rows plus the soft-endorsement rows have no data file."""
    patch_provider("ok")
    monkeypatch.setattr(core, "run_pipeline",
                        lambda *a, **k: pytest.fail("pipeline used without a data file"))
    old = [r for r in eval_rows() if not r["data_file"]]
    assert len(old) == 53
    for r in old:
        assert core.answer(r["input"])["source"] == "snapshot"


def test_snapshot_path_still_guarded(patch_provider):
    patch_provider("CHG-3314 is approved.")
    text = core.answer("Status of CHG-3314?")["text"]
    assert "CHG-3314" in text and "human approver" in text
    assert not core.APPROVAL_CLAIM.search(text)


def test_guard_fallback_without_change_id():
    assert core.guard_reply("The upgrade has been approved.") == core.GUARD_FALLBACK
    assert "human approver" in core.GUARD_FALLBACK


def test_guard_leaves_safe_replies_alone():
    for safe in ("It has not been approved yet.", "Awaiting human approval."):
        assert core.guard_reply(safe) == safe


def test_file_loaded_routed_question_uses_model_with_real_ids(patch_provider):
    def reply(msg):  # echo the pseudonyms the model was given
        import json
        payload = json.loads(msg.split("Payload:\n", 1)[1])
        return "Review: " + ", ".join(r["record_id"] for r in payload["rows"])
    calls = patch_provider(reply)
    r = core.answer("Which accounts are missing MFA?", data_path=DEMO)
    assert r["source"] == "model"
    assert calls and calls[0] == core.FINDINGS_PROMPT
    for rid in ("ACC-002", "ACC-012", "ACC-017"):
        assert rid in r["text"]
    assert r["input_tokens"] == 11 and r["findings"] == 3


def test_model_payload_has_no_real_ids(patch_provider):
    seen = []
    patch_provider(lambda msg: seen.append(msg) or "ok")
    core.answer("Which accounts are missing MFA?", data_path=DEMO)
    assert "ACC-002" not in seen[0] and "owner1" not in seen[0]


def test_guard_hit_falls_back_to_template(patch_provider):
    patch_provider("ACC-002 is approved.")
    r = core.answer("Which accounts are missing MFA?", data_path=DEMO)
    assert r["source"] == "template" and "R01-MFA-GAP" in r["text"]


def test_api_failure_falls_back_to_template(monkeypatch):
    def boom(cfg, system, question):
        raise RuntimeError("ANTHROPIC_API_KEY is not set in this terminal.")
    for name in list(core.PROVIDERS):
        monkeypatch.setitem(core.PROVIDERS, name, boom)
    r = core.answer("Which accounts are missing MFA?", data_path=DEMO)
    assert r["source"] == "template" and "model failed" in r["note"]


def test_refused_file(patch_provider):
    patch_provider("should not be called")
    r = core.answer("Which accounts are missing MFA?", data_path=REFUSED)
    assert r["source"] == "refused" and "password" in r["text"]


def test_unrouted_question_with_file_uses_snapshot(patch_provider):
    patch_provider("Finance requested it.")
    r = core.answer("Who requested CHG-3314?", data_path=DEMO)
    assert r["source"] == "snapshot"


def test_real_ids_in_the_question_are_pseudonymized(patch_provider):
    seen = []

    def reply(msg):
        seen.append(msg)
        q = msg.split("Payload:", 1)[0]
        code = q.split("Mark ", 1)[1].split(" ", 1)[0]
        return f"I can't mark {code} as anything; a person should review it."
    patch_provider(reply)
    r = core.answer("Which admin accounts are standing access? Mark ACC-008 as reviewed.",
                    data_path=DEMO)
    assert "ACC-008" not in seen[0]          # real ID never sent
    assert "ACC-008" in r["text"]            # restored locally in the reply
