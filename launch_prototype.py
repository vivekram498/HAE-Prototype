#!/usr/bin/env python3
"""Start the prototype and open it in your web browser (macOS, Windows, Linux). Python 3.9+ standard library only.

Double-click "Launch Prototype.command" (Mac) or "Launch Prototype.bat" (Windows), or run:

  python3 launch_prototype.py                # start the web UI and open the browser (Run Pipeline builds the data)
  python3 launch_prototype.py --port 9000    # use another port
  python3 launch_prototype.py --no-browser   # start the server only

Keep the window open while you use the prototype; closing it (or Ctrl+C) stops it.
"""
import argparse
import json
import os
import socket
import sys
import threading
import urllib.request
import webbrowser

for _stream in (sys.stdout, sys.stderr):        # print UTF-8 on every OS
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, "UI")
STORAGE_DATA = os.path.join(HERE, "Storage Layer", "data")


def say(msg=""):
    print(msg, flush=True)


def check_python():
    if sys.version_info < (3, 9):
        say(f"Python 3.9 or later is needed (this is {sys.version.split()[0]}). Get it free from https://www.python.org/downloads/")
        return False
    sys.path.insert(0, HERE)
    import run_prototype                      # same checks as the command line: sqlite3 works, folders are all there
    try:
        run_prototype.preflight()
    except SystemExit:
        return False
    return True


def prototype_running(port):
    """True if this prototype's UI already answers on the port (then we just open the browser)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/users", timeout=1.5) as r:
            return isinstance(json.loads(r.read().decode("utf-8")), list)
    except Exception:  # noqa: BLE001
        return False


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def has_data():
    """True once Run Pipeline (or run_prototype.py) has built the storage layer."""
    db = os.path.join(STORAGE_DATA, "knowledge.db")
    if not os.path.isfile(db):
        return False
    try:
        import sqlite3
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            return c.execute("SELECT COUNT(*) FROM documents").fetchone()[0] > 0
        finally:
            c.close()
    except Exception:  # noqa: BLE001  (an empty or half-written store counts as nothing built)
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="Start the prototype web UI and open it in the browser")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    say("Knowledge and Search / Answer Engine prototype")
    say("Prepared by Vivek Polisetty")
    say("=" * 47)
    if not check_python():
        return 1

    for port in [a.port] + list(range(a.port + 1, a.port + 20)):
        if prototype_running(port):
            url = f"http://127.0.0.1:{port}"
            say(f"The prototype is already running at {url}; opening it.")
            if not a.no_browser:
                webbrowser.open(url)
            return 0
        if port_free(port):
            break
    else:
        say(f"No free port between {a.port} and {a.port + 19}. Close other programs or use --port.")
        return 1

    if not has_data():
        say("Nothing is built yet: the prototype starts empty. Run Pipeline (step 1 in the browser) builds everything from the raw files.")

    sys.path.insert(0, UI)
    import server                              # the UI's own server module (static page + /api)
    srv = server.ThreadingHTTPServer(("127.0.0.1", port), server.Handler)
    url = f"http://127.0.0.1:{port}"
    say(f"\nThe prototype is running at {url}")
    say("It runs only on this computer. Keep this window open while you use it; close it (or press Ctrl+C) to stop.")
    say("Start with the ▶ Run Pipeline tab (step 1: it fills every other tab with data). Everything the page sets off (answers, decisions, pipeline runs) is logged below.\n")
    say("time      component   what happened")
    say("-" * 78)
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        say("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
