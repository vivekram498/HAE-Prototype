# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Launcher tests (standard library only): the double-click launchers and launch_prototype.py.

In a temporary copy of the prototype with nothing built: the first launch builds the knowledge base and serves the UI;
a second launch finds the running copy instead of starting another. The .command / .bat wrappers are checked for shape.
"""
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Answer Engine", "tests"))
from sandbox import Sandbox  # noqa: E402

ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox()                       # nothing built yet: no Storage Layer/data
        cls.port = free_port()
        cls.proc = subprocess.Popen([sys.executable, "launch_prototype.py", "--no-browser", "--port", str(cls.port)], cwd=cls.sb.root,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=ENV)
        cls.up = False
        for _ in range(120):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/api/users", timeout=1) as r:
                    cls.up = isinstance(json.loads(r.read().decode()), list)
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.sb.close()

    def test_first_launch_builds_and_serves(self):
        self.assertTrue(self.up, "the launcher did not start the UI")
        self.assertTrue(os.path.isdir(os.path.join(self.sb.root, "Storage Layer", "data")))
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as r:
            self.assertIn("Answer Engine", r.read().decode("utf-8"))

    def test_first_launch_approves_the_baseline_library(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/overview") as r:
            o = json.loads(r.read().decode())
        self.assertGreater(o["serving_units"], 20, "the baseline library should be serving, so the channels can answer")
        self.assertGreater(o["queues"]["knowledge_reviewer"], 0, "some work is left in the queues on purpose")
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/answer", data=json.dumps(
            {"question": "How long does mail order delivery take?", "channel": "member_chat"}).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(json.loads(r.read().decode())["status"], "answered")

    def test_second_launch_reuses_the_running_copy(self):
        p = subprocess.run([sys.executable, "launch_prototype.py", "--no-browser", "--port", str(self.port)], cwd=self.sb.root,
                           capture_output=True, encoding="utf-8", errors="replace", env=ENV, timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertIn("already running", p.stdout)

    def test_mac_launcher(self):
        path = os.path.join(self.sb.root, "Launch Prototype.command")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("#!/bin/bash"))
        self.assertIn("launch_prototype.py", text)
        if os.name == "posix":
            self.assertTrue(os.access(os.path.join(HERE, "..", "..", "Launch Prototype.command"), os.X_OK), "must be executable")
            self.assertEqual(subprocess.run(["bash", "-n", path]).returncode, 0)

    def test_windows_launcher(self):
        with open(os.path.join(self.sb.root, "Launch Prototype.bat"), "rb") as f:
            raw = f.read()
        text = raw.decode("ascii")                                   # plain ASCII: no code-page surprises in cmd.exe
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), "batch files need Windows (CRLF) line endings")
        self.assertIn('cd /d "%~dp0"', text)
        self.assertIn("launch_prototype.py", text)
        self.assertIn(":run", text)


if __name__ == "__main__":
    unittest.main()
