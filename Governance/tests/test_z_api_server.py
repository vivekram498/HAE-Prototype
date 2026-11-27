# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Smoke test for the real local API server (runs last: it loads networking modules, which the agents' guardrails forbid
in their own processes, so it must not share a process with a governance agent being started afterwards)."""
import os
import unittest

GOV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ApiServer(unittest.TestCase):
    def test_server_serves_the_feed_on_localhost_only(self):
        import json
        import subprocess
        import sys
        import time
        import urllib.request
        proc = subprocess.Popen([sys.executable, os.path.join(GOV, "ui_api.py"), "--port", "0", "--no-apply"], cwd=GOV,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                                env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
        try:
            line = proc.stdout.readline()
            self.assertIn("http://127.0.0.1:", line)
            port = int(line.split("127.0.0.1:")[1].split("/")[0])
            time.sleep(0.2)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api", timeout=5) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("endpoints", json.loads(r.read()))
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
