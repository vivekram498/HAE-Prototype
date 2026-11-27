#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Local web server for the prototype UI. Standard-library Python 3.9+; nothing to install. Listens on 127.0.0.1 only.

  python3 server.py              # then open http://127.0.0.1:8080
  python3 server.py --port 9000
"""
import argparse
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Print UTF-8 on every OS (the Windows console and pipes may otherwise use a legacy code page).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
sys.path.insert(0, HERE)
import api  # noqa: E402


# Fixed types: on Windows, mimetypes reads the registry, which can map .js or .css to text/plain (browsers then ignore the CSS).
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon"}


def content_type(path):
    return TYPES.get(os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0] or "application/octet-stream"


class Handler(BaseHTTPRequestHandler):
    server_version = "PrototypeUI/1"

    def _send(self, code, payload, kind="json"):
        if kind == "json":
            data, ctype = json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"
        elif kind == "csv":
            data, ctype = payload.encode("utf-8"), "text/csv; charset=utf-8"
        else:
            data, ctype = payload, kind
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if kind == "csv":
            self.send_header("Content-Disposition", "attachment; filename=report.csv")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/api/"):
            return self._send(*api.handle("GET", self.path))
        rel = self.path.split("?")[0].lstrip("/") or "index.html"
        path = os.path.realpath(os.path.join(STATIC, rel))
        if not path.startswith(os.path.realpath(STATIC)) or not os.path.isfile(path):
            path = os.path.join(STATIC, "index.html")
        with open(path, "rb") as f:
            self._send(200, f.read(), content_type(path))

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        if n > 512 * 1024:
            return self._send(413, {"error": "too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "invalid JSON"})
        self._send(*api.handle("POST", self.path, body))

    def log_message(self, fmt, *args):
        """Quiet: the terminal shows what happened (answers, decisions, pipeline runs, logged by api.py), not every request.
        Errors from the server itself still print."""
        if args and str(args[1] if len(args) > 1 else "").startswith("5"):
            sys.stderr.write("%s %s -> %s\n" % (self.command, self.path.split("?")[0], args[1]))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prototype UI (local only)")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Prototype UI on http://127.0.0.1:{srv.server_address[1]}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
