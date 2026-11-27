# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Background jobs with live output (standard library only).

Long actions (pipeline runs, rebuilds, tests, demo steps) run in a thread. Every line they print is kept in the job and
echoed to the launcher's terminal window, and the page polls /api/jobs/<id>?since=N to show the same lines as they happen.
"""
import os
import subprocess
import sys
import threading
import time
import uuid

JOBS = {}
_MAX_JOBS = 30
_local = threading.local()


def current():
    """The job this thread is running (so anything it reports lands in that job's live output), or None."""
    return getattr(_local, "job", None)


class Job:
    def __init__(self, kind, title):
        self.id = "J-" + uuid.uuid4().hex[:8]
        self.kind, self.title = kind, title
        self.lines, self.done, self.ok, self.result, self.error = [], False, None, None, None
        self.started, self.finished = time.time(), None
        self._lock = threading.Lock()

    def log(self, text, tag=None):
        for line in str(text).splitlines() or [""]:
            with self._lock:
                self.lines.append(line)
            echo(tag or self.kind, line)

    def view(self, since=0):
        with self._lock:
            lines = self.lines[since:]
        return {"job_id": self.id, "kind": self.kind, "title": self.title, "lines": lines, "next": since + len(lines), "done": self.done,
                "ok": self.ok, "result": self.result if self.done else None, "error": self.error,
                "seconds": round((self.finished or time.time()) - self.started, 1)}


def echo(tag, line):
    try:
        print(f"{time.strftime('%H:%M:%S')}  {str(tag)[:11]:<11} {line}", flush=True)
    except (OSError, ValueError):
        pass


def start(kind, title, fn, lock=None):
    """Run fn(job) in a thread (holding `lock` if given). fn returns the job's result; an exception marks it failed."""
    job = Job(kind, title)
    JOBS[job.id] = job
    for old in sorted(JOBS.values(), key=lambda j: j.started)[:-_MAX_JOBS]:
        if old.done:
            JOBS.pop(old.id, None)

    def body():
        _local.job = job
        job.log(f"$ {title}", "job")
        try:
            if lock:
                with lock:
                    job.result = fn(job)
            else:
                job.result = fn(job)
            job.ok = True
        except Exception as e:  # noqa: BLE001 - reported to the page
            job.ok, job.error = False, f"{type(e).__name__}: {e}"
            job.log(f"failed: {job.error}", "job")
        finally:
            job.finished = time.time()
            job.done = True
            job.log(f"{'done' if job.ok else 'stopped'} in {job.finished - job.started:.1f}s", "job")
    threading.Thread(target=body, daemon=True).start()
    return job


def stream(job, args, cwd, timeout=1800, keep=None):
    """Run `python args...` in cwd, sending each output line to the job as it is printed. Returns (exit code, full output)."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                         errors="replace", env=env, bufsize=1)
    out, t0 = [], time.time()
    for line in p.stdout:
        line = line.rstrip("\n")
        out.append(line)
        if keep is None or keep(line):
            job.log(line)
        if time.time() - t0 > timeout:
            p.kill()
            job.log("timed out")
            break
    p.wait()
    p.stdout.close()
    return p.returncode, "\n".join(out)
