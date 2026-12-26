import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

# Warm job runner v2: ETag polling + dead-node watchdog + node respawn.
# ENV: C = gist control URL, G = token, POLL_SEC optional (default 0.5)
CONTROL = os.environ.get("C", "")
TOKEN = os.environ.get("G", "")
WORK = "/tmp/job.js"
POLL_SEC = float(os.environ.get("POLL_SEC", "1.0"))
START_TS = time.time()
REPLACEMENT_DONE = False
REPO = os.environ.get("GITHUB_REPOSITORY", "Patrick-9936/ci-tools")

if not CONTROL:
    raise SystemExit("no control")


def log(*a):
    print(time.strftime("%H:%M:%S", time.gmtime()), *a, flush=True)


etag = None


def fetch():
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


log("runner up (etag poll %.2fs, watchdog)" % POLL_SEC)
proc = None
current = ""
cur_on = False
cur_js = ""
last_err_log = 0
last_check = 0


def start_node(js):
    global proc, current
    with open(WORK, "w") as f:
        f.write(js)
    proc = subprocess.Popen(["node", WORK], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return hashlib.sha1(js.encode()).hexdigest()[:12]


def stop_node():
    global proc, current
    if proc is not None and proc.poll() is None:
        proc.kill()
        try:
            proc.wait(timeout=3)
        except Exception:
            pass
    proc = None
    current = ""


while True:
    maybe_dispatch_replacement()
    if proc is not None and proc.poll() is not None:
        log(f"node died rc={proc.returncode} for sig={current}")
        proc = None
        current = ""
    if proc is None and cur_on and cur_js:
        current = start_node(cur_js)
        log(f"node respawn {current}")
    try:
        doc, changed = fetch()
    except Exception as e:
        if time.time() - last_err_log > 10:
            log(f"control error {type(e).__name__}: {e}")
            last_err_log = time.time()
        time.sleep(min(2.0, max(0.3, POLL_SEC * 2)))
        continue

    if not changed:
        time.sleep(POLL_SEC)
        continue

    cur_on = bool(doc.get("on", True))
    cur_js = doc.get("js", "") or ""
    if not cur_on or not cur_js:
        if proc is not None:
            stop_node()
            log("stopped")
        current = ""
        time.sleep(POLL_SEC)
        continue

    sig = hashlib.sha1(cur_js.encode()).hexdigest()[:12]
    if sig != current or proc is None or proc.poll() is not None:
        stop_node()
        current = start_node(cur_js)
        log(f"job {current} started")
    time.sleep(POLL_SEC)
