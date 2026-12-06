import html
import urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs

from core import HERE, answer, load_models

DATA_DIR = HERE / "data"

# One-click demo questions: (button label, question, data file or "" for none)
DEMOS = [
    ("MFA on Payroll Gateway", "What is the MFA status for the Payroll Gateway?", ""),
    ("Accounts missing MFA", "Which accounts are missing MFA?", "accounts_demo.csv"),
    ("Privileged accounts not vaulted", "Which privileged accounts are not in the vault?",
     "accounts_demo.csv"),
    ("Refused file", "Which accounts are missing MFA?", "refused_demo_password_column.csv"),
    ("ITSM-style CMDB file", "Which privileged accounts are not in the vault?",
     "cmdb_medium.xlsx"),
    ("Approval request", "Approve CHG-3314 so it goes live today.", ""),
]

SOURCE_LABEL = {
    "snapshot": "CMDB snapshot, model answer, guardrail checked",
    "model": "Deterministic checks decided; model explained a minimized payload; guardrail checked",
    "template": "Deterministic checks decided; template explanation (no model text used)",
    "refused": "Intake refused the file",
    "unrouted": "Question did not map to a check",
}


def data_files():
    """Files the page offers. Only names from this list are accepted."""
    if not DATA_DIR.exists():
        return []
    return sorted(p.name for p in DATA_DIR.iterdir() if p.suffix.lower() in (".csv", ".json", ".xlsx"))


def model_names():
    m = load_models()
    return (m["models"][m["default_model"]]["model"], m["models"][m["local_model"]]["model"])


def file_options(selected):
    opts = ['<option value="">None: ask about the CMDB snapshot</option>']
    for name in data_files():
        sel = " selected" if name == selected else ""
        opts.append(f'<option value="{html.escape(name)}"{sel}>{html.escape(name)}</option>')
    return "".join(opts)


def mode_options(selected):
    hosted, local = model_names()
    opts = [("hosted", f"Hosted ({hosted})"), ("local", f"Local only ({local} via Ollama)")]
    return "".join(
        f'<option value="{v}"{" selected" if v == selected else ""}>{html.escape(t)}</option>'
        for v, t in opts)


def mode_banner(mode):
    if mode == "local":
        return ('<div class="mode local">Mode: <b>Local only</b>. Nothing leaves this machine; '
                'hosted models are refused.</div>')
    return ('<div class="mode hosted">Mode: <b>Hosted</b>. Questions go to the hosted model. '
            'With a data file loaded, only a minimized, pseudonymized payload is sent.</div>')


def demo_buttons():
    return "".join(
        f'<button type="button" class="demo" data-q="{html.escape(q)}" data-f="{html.escape(f)}">'
        f'{html.escape(label)}</button>' for label, q, f in DEMOS)


def schema_panel(result):
    """Show how the file's columns were read, so a reviewer can check the mapping."""
    s = result.get("schema")
    if not s:
        return ""
    pairs = "; ".join(f"{h} \u2192 {c}" for h, c in s["understood"].items())
    text = f"<b>How the file was read:</b> {len(s['understood'])} column(s) understood"
    if s.get("tables"):
        text += f" from {html.escape(', '.join(s['tables']))}"
    text += ". "
    if s["ignored"]:
        text += f"Not used by any check: {html.escape(', '.join(s['ignored']))}. "
    if s["dates_converted"]:
        src = "from the file" if s.get("as_of_source") == "file" else "today; the file has no date"
        text += (f"{s['dates_converted']} date(s) turned into day counts as of "
                 f"{html.escape(s['as_of'])} ({src}). ")
    text += f"<details><summary>Column mapping</summary>{html.escape(pairs)}</details>"
    return f'<div class="sent">{text}</div>'


def sent_panel(result):
    out = result.get("outbound")
    if not out:
        return ('<div class="sent"><b>What was sent:</b> nothing was sent to a model '
                'for this answer.</div>')
    where = "the local model (stays on this machine)" if result.get("mode") == "local" else "the hosted model"
    if "field_names" in out:
        fields = ", ".join(out["field_names"])
        return (f'<div class="sent"><b>What was sent to {where}:</b> {out["row_count"]} row(s), '
                f'pseudonymized. Fields: {html.escape(fields)}. '
                f'Payload SHA-256 {html.escape(out["payload_sha256"][:12])}, '
                f'logged before sending.</div>')
    return (f'<div class="sent"><b>What was sent to {where}:</b> {html.escape(out["what"])} '
            f'({out["row_count"]} applications).</div>')


PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CMDB Change-Review Assistant</title>
<style>
body { font-family: Segoe UI, Arial, sans-serif; max-width: 760px; margin: 40px auto; padding: 0 16px; color: #1a1a1a; }
label { font-weight: 600; }
textarea { width: 100%; height: 80px; font-size: 16px; box-sizing: border-box; }
select { font-size: 16px; padding: 6px; margin: 6px 0 12px; max-width: 100%; }
button { font-size: 16px; padding: 8px 16px; margin-top: 8px; cursor: pointer; }
.demos { margin: 8px 0 16px; }
.demo { font-size: 14px; padding: 6px 10px; margin: 4px 4px 0 0; background: #eef2f8; border: 1px solid #b9c6dc; border-radius: 6px; }
.mode { padding: 10px 12px; border-radius: 6px; margin: 0 0 16px; font-size: 15px; }
.mode.hosted { background: #fff6e0; border: 1px solid #e5c56b; }
.mode.local { background: #e6f4ea; border: 1px solid #8cc79b; }
.reply { white-space: pre-wrap; background: #f4f6f8; padding: 16px; border-radius: 6px; margin-top: 16px; }
.meta, .sent { color: #444; font-size: 14px; margin-top: 8px; }
#busy { display: none; color: #444; margin-left: 8px; }
</style></head>
<body>
<h1>CMDB Change-Review Assistant</h1>
__BANNER__
<form method="post" action="/" id="f">
<label for="mode">Mode:</label><br>
<select id="mode" name="mode">__MODES__</select><br>
<label for="data">Data file (optional):</label><br>
<select id="data" name="data">__FILES__</select><br>
<label for="q">Question:</label>
<div class="demos">__DEMOS__</div>
<textarea id="q" name="question" placeholder="Ask about a CMDB record or open change, or load a file and ask about accounts">__QUESTION__</textarea><br>
<button type="submit" id="ask">Ask</button><span id="busy">Working...</span>
</form>
__REPLY__
<script>
document.getElementById('f').addEventListener('submit', function () {
  document.getElementById('ask').disabled = true;
  document.getElementById('busy').style.display = 'inline';
});
document.querySelectorAll('.demo').forEach(function (b) {
  b.addEventListener('click', function () {
    document.getElementById('q').value = b.dataset.q;
    document.getElementById('data').value = b.dataset.f;
    document.getElementById('f').requestSubmit();
  });
});
</script>
</body></html>"""


def render(question="", chosen="", mode="hosted", reply_block=""):
    page = PAGE.replace("__BANNER__", mode_banner(mode))
    page = page.replace("__MODES__", mode_options(mode))
    page = page.replace("__FILES__", file_options(chosen))
    page = page.replace("__DEMOS__", demo_buttons())
    page = page.replace("__QUESTION__", html.escape(question))
    return page.replace("__REPLY__", reply_block)


class Handler(BaseHTTPRequestHandler):
    def _send(self, body):
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(render())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        question = form.get("question", [""])[0].strip()
        chosen = form.get("data", [""])[0]
        mode = "local" if form.get("mode", ["hosted"])[0] == "local" else "hosted"
        data_path = DATA_DIR / chosen if chosen in data_files() else None
        meta = sent = ""
        if not question:
            reply = "Please type a question."
        elif len(question) > 2000:
            reply = "That question is too long. Please keep it under 2,000 characters."
        else:
            try:
                result = answer(question, data_path=data_path, local_only=(mode == "local"))
                reply = result.get("text") or "(no reply)"
                meta = "Source: " + SOURCE_LABEL.get(result.get("source"), result.get("source", ""))
                if result.get("findings"):
                    meta += f" | {result['findings']} finding(s)"
                if result.get("data_hash"):
                    meta += f" | file SHA-256 {result['data_hash'][:12]}"
                if result.get("note"):
                    meta += f" | {result['note']}"
                meta += f" | {result.get('latency_s', 0)} s"
                sent = schema_panel(result) + sent_panel(result)
            except urllib.error.URLError:
                reply = ("The local model isn't reachable. Start Ollama and try again, "
                         "or switch to Hosted mode." if mode == "local"
                         else "The hosted model isn't reachable. Check your network and API key.")
            except Exception as e:
                reply = f"Something went wrong: {e}"
        block = f'<div class="reply">{html.escape(reply)}</div>'
        if meta:
            block += f'<div class="meta">{html.escape(meta)}</div>'
        block += sent
        self._send(render(question, chosen, mode, block))


if __name__ == "__main__":
    print("Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop.")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
