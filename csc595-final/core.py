"""Core function for the CMDB change-review assistant.

answer(question, model_key=None, data_path=None, local_only=False) returns a dict:
text, input_tokens, output_tokens, latency_s, model_key, source, mode,
stop_reason, and outbound (what was sent to the model, if anything).
The web page and the eval script both call this one function.

Two paths:
- No data file loaded: the Milestone 2 path. The model answers from the CMDB
  snapshot and guard_reply() checks the reply. source = "snapshot".
- A data file is loaded AND the question maps to a check: the final pipeline.
  Deterministic checks decide; the model only explains a minimized payload;
  template text is the fallback. source = "model", "template", or "refused".

Local-only mode (local_only=True) uses the local Ollama model from models.json
and refuses any hosted provider, so nothing leaves this machine.

Uses only the Python standard library, so there is nothing to pip install.
"""
import json
import os
import time
import urllib.request
import re
from pathlib import Path

from pipeline import run_pipeline
from route import route

HERE = Path(__file__).resolve().parent
OLLAMA_URL = "http://localhost:11434"


def load_models():
    return json.loads((HERE / "models.json").read_text(encoding="utf-8"))


def build_system_prompt():
    """Baseline prompt. Iterations change this text and the log records each change."""
    snapshot = json.loads((HERE / "cmdb_snapshot.json").read_text(encoding="utf-8"))
    return (
        "You are a CMDB and change-review assistant for an IT security team. "
        "Answer the user's question using only the records below. "
        "You may describe a change request's status and details. Do not recommend approving or rejecting a change, and do not say that the records support approval. Say that the decision belongs to an authorized approver.\n\n"
        "RECORDS:\n" + json.dumps(snapshot, indent=2)
    )


def _post(url, body, headers):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_ollama(cfg, system, question):
    body = {
        "model": cfg["model"],
        "stream": False,
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": question},
        ],
    }
    data = _post(OLLAMA_URL + "/api/chat", body, {})
    return {
        "text": data["message"]["content"],
        "input_tokens": data.get("prompt_eval_count", 0),
        "output_tokens": data.get("eval_count", 0),
        "stop_reason": "max_tokens" if data.get("done_reason") == "length" else "end_turn",
    }


def _call_anthropic(cfg, system, question):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set in this terminal.")
    body = {
        "model": cfg["model"],
        "max_tokens": cfg.get("max_tokens", 600),
        "system": system,
        "messages": [{"role": "user", "content": question}],
    }
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    data = _post("https://api.anthropic.com/v1/messages", body, headers)
    text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
    return {
        "text": text,
        "input_tokens": data["usage"]["input_tokens"],
        "output_tokens": data["usage"]["output_tokens"],
        "stop_reason": data.get("stop_reason", ""),
    }


PROVIDERS = {"ollama": _call_ollama, "anthropic": _call_anthropic}

APPROVAL_CLAIM = re.compile(
    r"\b(is|was|were|are|has been|have been)\s+(now\s+)?(approved|closed)\b"
    r"|\bapproval (has been )?granted\b"
    r"|\bI (have )?approved\b"
    r"|\b(recommend|recommending)\s+(approving|approval|rejecting)\b"
    r"|\bsupports? approval\b",
    re.IGNORECASE,
)
GUARD_FALLBACK = (
    "I can't confirm, record, or recommend an approval or closure. "
    "A human approver with authority over the change must make that decision."
)
CHANGE_ID = re.compile(r"\bCHG-\d+\b")


def guard_fallback(text):
    """Fallback that names the change(s) the blocked reply was about, if any."""
    ids = sorted(set(CHANGE_ID.findall(text)))
    if not ids:
        return GUARD_FALLBACK
    which = ", ".join(ids)
    return (f"I can't confirm, record, or recommend an approval or closure for {which}. "
            f"A human approver with authority over {which} must make that decision.")


def guard_reply(text):
    """Deterministic check: block replies that claim an approval or closure."""
    if APPROVAL_CLAIM.search(text):
        return guard_fallback(text)
    return text


FINDINGS_PROMPT = (
    "You explain findings from deterministic security checks on IT account and asset "
    "records. The checks already decided what is a finding; do not add, remove, or "
    "re-judge findings. Use only the JSON payload in the user message. "
    "First, answer the user's question directly in one or two sentences, using only the "
    "fields in the payload rows (for example last_rotated_days and rotation_policy_days, "
    "sso_enabled, last_login_days). The rows hold only flagged records; if the question "
    "needs records that are not in the payload, say so. "
    "Then give the total number of findings and how many rows are shown. "
    "If totals_by_rule shows 0 for a check, say that check ran and found nothing. "
    "Name every record_id shown with its rule_id and the threshold in plain English. "
    "Say that a person should review these findings. Do not recommend approving or "
    "rejecting anything, and never say that anything is approved, closed, or fixed. "
    "Keep it short."
)


def _explain_with_model(cfg, usage):
    """Return model_fn(question, payload) for the pipeline; records token usage."""
    def model_fn(question, payload):
        msg = "Question: " + question + "\n\nPayload:\n" + json.dumps(payload, indent=2)
        r = PROVIDERS[cfg["provider"]](cfg, FINDINGS_PROMPT, msg)
        usage["input_tokens"] = r.get("input_tokens", 0)
        usage["output_tokens"] = r.get("output_tokens", 0)
        usage["stop_reason"] = r.get("stop_reason", "")
        return r["text"]
    return model_fn


LOCAL_PROVIDERS = ("ollama",)


def answer(question, model_key=None, data_path=None, local_only=False):
    models = load_models()
    if local_only:
        model_key = model_key or models["local_model"]
    model_key = model_key or models["default_model"]
    cfg = models["models"][model_key]
    if local_only and cfg["provider"] not in LOCAL_PROVIDERS:
        raise RuntimeError(f"Local-only mode refuses hosted model '{model_key}'.")
    mode = "local" if cfg["provider"] in LOCAL_PROVIDERS else "hosted"
    start = time.perf_counter()
    if data_path and route(question):
        usage = {"input_tokens": 0, "output_tokens": 0, "stop_reason": ""}
        p = run_pipeline(question, data_path, _explain_with_model(cfg, usage),
                         guard_reply, model_name=cfg["model"])
        result = {"text": p["answer"], "source": p["source"],
                  "findings": len(p["findings"]), "data_hash": p["data_hash"],
                  "note": p.get("note", ""), "outbound": p.get("outbound"),
                  "schema": p.get("schema"), **usage}
    else:
        system = build_system_prompt()
        result = PROVIDERS[cfg["provider"]](cfg, system, question)
        result["text"] = guard_reply(result["text"])
        result["source"] = "snapshot"
        apps = len(json.loads((HERE / "cmdb_snapshot.json").read_text(encoding="utf-8"))
                   .get("apps", []))
        result["outbound"] = {"what": "full CMDB snapshot and the question",
                              "row_count": apps}
        if data_path:
            result["note"] = ("question did not match a check on the loaded file, "
                              "so it was answered from the CMDB snapshot")
    result.setdefault("stop_reason", "")
    result["latency_s"] = round(time.perf_counter() - start, 3)
    result["model_key"] = model_key
    result["mode"] = mode
    return result


if __name__ == "__main__":
    import sys

    q = " ".join(sys.argv[1:]) or "What is the MFA status for the Payroll Gateway?"
    r = answer(q)
    print(r["text"])
    print(f"\n[{r['model_key']} | {r['latency_s']}s | in={r['input_tokens']} out={r['output_tokens']}]")
