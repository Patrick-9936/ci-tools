import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

# Warm job runner with ETag control polling.
# - Polls the control gist with If-None-Match every POLL_SEC seconds.
# - 304 Not Modified does not count against GitHub API rate limit.
# - When "on" is true and js changes, replaces the running node job within ~POLL_SEC.
# - When "on" is false or js is empty, kills the job and stays alive waiting for next job.

CONTROL = os.environ.get("C", "")
TOKEN = os.environ.get("G", "")
WORK = "/tmp/job.js"
POLL_SEC = 2.0
START_TS = time.time()
REPLACEMENT_DONE = False
REPO = os.environ.get('GITHUB_REPOSITORY', 'Patrick-9936/ci-tools')

if not CONTROL:
    raise SystemExit("no control")


def log(*a):
    print(time.strftime("%H:%M:%S", time.gmtime()), *a, flush=True)


etag = None


def fetch():
    """Returns (doc_or_None, changed). Raises on network / hard errors."""
    global etag
    headers = {
        "Authorization": f"token {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "ci-fast",
    }
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(CONTROL, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read()
            new_etag = r.headers.get("ETag")
            doc = json.loads(raw)
            etag = new_etag
            return json.loads(doc["files"]["control.json"]["content"]), True
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, False
        raise


log("runner up (fast etag poll %.1fs)" % POLL_SEC)
proc = None
current = ""
last_err_log = 0


def maybe_dispatch_replacement():
    global REPLACEMENT_DONE
    if REPLACEMENT_DONE or time.time() - START_TS < 5 * 3600 + 30 * 60:
        return
    REPLACEMENT_DONE = True
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/actions/workflows/build.yml/dispatches",
            data=json.dumps({"ref": "master"}).encode(),
            headers={
                "Authorization": f"token {TOKEN}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "ci-fast",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            log(f"replacement dispatched http={r.status}")
    except Exception as e:
        log(f"replacement dispatch error {type(e).__name__}: {e}")

while True:
    maybe_dispatch_replacement()
    try:
        doc, changed = fetch()
    except Exception as e:
        now = time.time()
        if now - last_err_log > 10:
            log(f"control error {type(e).__name__}: {e}")
            last_err_log = now
        time.sleep(5)
        continue

    if not changed:
        time.sleep(POLL_SEC)
        continue

    on = bool(doc.get("on", True))
    js = doc.get("js", "") or ""
    sig = hashlib.sha1(js.encode()).hexdigest()[:12] if js else ""

    if not on or not js:
        if proc is not None and proc.poll() is None:
            proc.kill()
            log("stopped")
        proc = None
        current = ""
        time.sleep(POLL_SEC)
        continue

    if sig != current:
        if proc is not None and proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
        with open(WORK, "w") as f:
            f.write(js)
        proc = subprocess.Popen(["node", WORK], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        current = sig
        log(f"job {sig} started")

    if proc is not None and proc.poll() is not None:
        log(f"job {sig} exited {proc.returncode}")
        proc = None
        current = ""
        time.sleep(1)

    time.sleep(POLL_SEC)
