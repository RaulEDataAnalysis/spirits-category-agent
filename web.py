"""A web page for the agent, on this computer only. Run: python web.py, then open http://localhost:8000"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import MODEL, ask

PORT = 8000
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spirits Category Agent</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; background: #F5F7FD; color: #17204F; font: 17px/1.5 "Segoe UI", Arial, sans-serif; }
  main { max-width: 820px; margin: 0 auto; padding: 40px 24px 64px; }
  h1 { margin: 0; font-size: 32px; line-height: 1.2; color: #12239E; }
  .sub { margin: 6px 0 24px; color: #414A78; }
  form { display: flex; gap: 10px; margin-bottom: 28px; }
  input { flex: 1; min-width: 0; padding: 13px 14px; font: inherit; color: inherit; background: #FFF; border: 1px solid #9DB0DC; border-radius: 6px; }
  button { font: inherit; cursor: pointer; border-radius: 6px; }
  form button { padding: 0 24px; font-weight: 600; color: #FFF; background: #12239E; border: 0; }
  form button:disabled { background: #7C88C4; cursor: wait; }
  input:focus-visible, button:focus-visible { outline: 3px solid #E66C37; outline-offset: 2px; }
  article { margin-bottom: 16px; padding: 20px 22px; background: #FFF; border: 1px solid #D3DCF0; border-radius: 8px; }
  h2 { margin: 0 0 8px; font-size: 18px; }
  article p { margin: 0 0 14px; }
  .status { display: inline-block; padding: 3px 10px; font-size: 14px; font-weight: 600; border-radius: 4px; }
  .verified { color: #12239E; background: #DCE5F8; }
  .cannot_answer { color: #6B3410; background: #FBE6DB; }
  .blocked, .error { color: #8A1C1C; background: #F9DEDC; }
  .waiting { color: #414A78; background: #ECEFF7; }
  .steps { margin: 10px 0 0; font-size: 14px; color: #59618A; overflow-wrap: anywhere; }
</style>
</head>
<body>
<main>
  <h1>Spirits Category Agent</h1>
  <p class="sub">Ask about Iowa club and grocery liquor sales. Every number is checked before you see it.</p>
  <form id="form">
    <input id="q" aria-label="Your question" placeholder="Ask a question" maxlength="300" autocomplete="off" required>
    <button id="go">Ask</button>
  </form>
  <div id="answers" aria-live="polite"></div>
</main>
<script>
const LABELS = { verified: "Numbers verified", cannot_answer: "Not in the data", blocked: "Blocked by the checker", error: "Error", waiting: "Thinking" };
const $ = id => document.getElementById(id);
const make = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; e.textContent = text; return e; };

function draw(card, question, r) {
  card.replaceChildren(make("h2", "", question));
  if (r.answer) card.append(make("p", "", r.answer));
  card.append(make("span", "status " + r.status, LABELS[r.status]));
  const steps = (r.calls || []).filter(c => c.tool !== "cannot_answer")
    .map(c => c.tool + "(" + Object.entries(c.args).map(([k, v]) => k + "=" + v).join(", ") + ")");
  if (steps.length) card.append(make("p", "steps", "Tool used: " + steps.join("; ")));
  if ((r.caught || []).length) card.append(make("p", "steps", "Checker rejected: " + r.caught.flat().join(", ")));
}

async function send(question) {
  const card = make("article", "", "");
  $("answers").prepend(card);
  draw(card, question, { status: "waiting" });
  $("go").disabled = true;
  try {
    const res = await fetch("/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }) });
    draw(card, question, await res.json());
  } catch {
    draw(card, question, { status: "error", answer: "The page lost its connection. Check that web.py is still running." });
  }
  $("go").disabled = false;
}

$("form").addEventListener("submit", e => {
  e.preventDefault();
  const question = $("q").value.trim();
  if (question && !$("go").disabled) { $("q").value = ""; send(question); }
});
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        """Only accept this page's own address, so other websites can't use the agent."""
        return self.headers.get("Host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def do_GET(self):
        if self.path == "/" and self.allowed():
            self.reply(200, PAGE, "text/html")
        else:
            self.reply(404, "{}")

    def do_POST(self):
        if self.path != "/ask" or not self.allowed() or self.headers.get("Content-Type") != "application/json":
            return self.reply(404, "{}")
        try:
            size = min(int(self.headers.get("Content-Length", 0)), 5000)
            question = str(json.loads(self.rfile.read(size))["question"]).strip()[:300]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, json.dumps({"status": "error", "answer": "Type a question first."}))
        try:
            result = ask(question)
        except ConnectionError:
            result = {"status": "error", "answer": "Can't reach Ollama. Open the Ollama app and try again."}
        except Exception as e:
            print(f"Error: {e}")
            result = {"status": "error", "answer": "Something went wrong. The PowerShell window has the details."}
        self.reply(200, json.dumps(result))

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print(f"Model: {MODEL}\nOpen http://localhost:{PORT} in your browser. Press Ctrl+C here to stop.")
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
