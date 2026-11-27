#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Local JSON API for the governance web UI (to be built later). Standard library only; listens on 127.0.0.1 only.

  python3 ui_api.py                  # http://127.0.0.1:8765/api
  python3 ui_api.py --port 9000

Reads are served from ui_feed/ (written by the governance agent). A POSTed decision is appended to the inbox, then the
governance agent runs as a separate process to validate and apply it (the agent itself never loads networking code), and
the UI feed is refreshed. Endpoints: see ui_handlers.py.
"""
import argparse
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ui_handlers import handle  # noqa: E402

LOCAL_ORIGINS = ("http://localhost", "http://127.0.0.1")


def apply_now():
    """Run the governance agent once so a decision takes effect immediately."""
    return subprocess.run([sys.executable, os.path.join(HERE, "governance_agent.py"), "run"], cwd=HERE, capture_output=True,
                          encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")).returncode


class Handler(BaseHTTPRequestHandler):
    server_version = "GovernanceAPI/1"

    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        origin = self.headers.get("Origin", "")
        if origin.startswith(LOCAL_ORIGINS):   # a web UI served from this machine may call the API
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):  # noqa: N802
        self._send(204, {})

    def do_GET(self):  # noqa: N802
        self._send(*handle("GET", self.path))

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        if n > 64 * 1024:
            return self._send(413, {"error": "too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "invalid JSON"})
        code, out = handle("POST", self.path, body)
        if code == 202 and not self.server.no_apply:
            out["applied"] = apply_now() == 0
            results = handle("GET", "/api/decision_results")[1] or []
            mine = [r for r in results if r.get("decision_id") == out["decision_id"]]
            if mine:
                out.update(status=mine[-1]["status"], reason=mine[-1]["reason"])
        self._send(code, out)

    def log_message(self, fmt, *args):  # quiet: one short line per request, no bodies
        sys.stderr.write("%s %s\n" % (self.command, self.path))


def main(argv=None):
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)["ui_api"]
    ap = argparse.ArgumentParser(description="Governance UI API (local only)")
    ap.add_argument("--port", type=int, default=cfg["port"])
    ap.add_argument("--no-apply", action="store_true", help="queue decisions without running the governance agent")
    a = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)   # never listens beyond this machine
    srv.no_apply = a.no_apply
    print(f"Governance UI API on http://127.0.0.1:{srv.server_address[1]}/api  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
