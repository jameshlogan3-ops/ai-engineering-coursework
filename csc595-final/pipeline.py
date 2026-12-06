"""Glue: intake -> route -> checks -> minimize -> model explains -> guard.
The model call and the guard are passed in, so core.py supplies them."""
from checks import run_checks
from explain import explain
from intake import IntakeRefused, load_file_detailed
from minimize import (build_payload, log_outbound, pseudonymize_text, reidentify,
                      reverse_map)
from route import route

SUPPORTED = ("MFA gaps, dormant or orphaned accounts, missing owners, "
             "privileged-account vaulting, rotation, shared admin, service accounts")


def run_pipeline(question, data_path, model_fn=None, guard_fn=None, model_name="unknown"):
    """Return a dict: answer, source ('model'|'template'|'refused'|'unrouted'), findings,
    data_hash, and schema (how the file's columns were read)."""
    try:
        loaded = load_file_detailed(data_path)
    except IntakeRefused as e:
        return {"answer": str(e), "source": "refused", "findings": [], "data_hash": None}
    rows = loaded["rows"]

    def done(**kw):
        return {"data_hash": loaded["sha256"], "schema": loaded["schema"], **kw}

    rule_ids = route(question)
    if not rule_ids:
        return done(answer=f"I can't map that question to a check. I can look at: {SUPPORTED}.",
                    source="unrouted", findings=[])
    findings = run_checks(rows, rule_ids=rule_ids)
    template = explain(findings, rule_ids)
    if model_fn is None or not findings:
        return done(answer=template, source="template", findings=findings)
    payload = build_payload(findings, rows, checks_run=rule_ids)
    sent = log_outbound(payload, model_name)  # written before anything is sent
    safe_question, q_rev = pseudonymize_text(question, rows)  # no real IDs leave
    try:
        text = model_fn(safe_question, payload)
        if not text or not text.strip():
            raise ValueError("empty model reply")
        text = reidentify(text, {**reverse_map(findings, rows), **q_rev})
        if guard_fn:
            guarded = guard_fn(text)
            if guarded != text:
                return done(answer=template, source="template", findings=findings,
                            outbound=sent, note="guard replaced the model reply")
        return done(answer=text, source="model", findings=findings, outbound=sent)
    except Exception as e:  # API error, refusal, timeout
        return done(answer=template, source="template", findings=findings, outbound=sent,
                    note=f"model failed: {type(e).__name__}")
