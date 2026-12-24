import hashlib
import json
import os
import subprocess
import time
import urllib.request

# Job runner with a remote control plane.
#
# The control document holds an "on" switch and a script. Whenever the script
# changes, the running process is replaced with the new one within a few
# seconds; flipping "on" to false stops everything. The script itself is plain
# JavaScript and runs under node, so a task can be anything: HTTP, raw sockets,
# proxies, whatever the situation needs.

CONTROL = os.environ.get("C", "")
TOKEN = os.environ.get("G", "")   # читаем через API: gist raw кэшируется надолго
WORK = "/tmp/job.js"

if not CONTROL:
    raise SystemExit("no control")


def fetch():
    req = urllib.request.Request(CONTROL, headers={
        "Authorization": f"token {TOKEN}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "ci",
    })
    with urllib.request.urlopen(req, timeout=15) as r:
        doc = json.loads(r.read())
    return json.loads(doc["files"]["control.json"]["content"])


def log(*a):
    print(*a, flush=True)


log("runner up")
proc = None
current = ""
last_check = 0

while True:
    try:
        doc = fetch()
    except Exception as e:
        log(f"control error {type(e).__name__}")
        time.sleep(25)
        continue

    on = bool(doc.get("on", True))
    js = doc.get("js", "") or ""
    sig = hashlib.sha1(js.encode()).hexdigest()[:12]

    if not on or not js:
        if proc and proc.poll() is None:
            proc.kill()
            log("stopped")
        proc = None
        current = ""
        time.sleep(25)
        continue

    if sig != current:
        if proc and proc.poll() is None:
            proc.kill()
        with open(WORK, "w") as f:
            f.write(js)
        proc = subprocess.Popen(["node", WORK], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        current = sig
        log(f"job {sig} started")

    if proc and proc.poll() is not None:
        log(f"job {sig} exited {proc.returncode}")
        proc = None
        current = ""

    time.sleep(10)