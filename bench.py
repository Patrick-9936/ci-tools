import http.client
import os
import random
import ssl
import threading
import time

# Load probe across several endpoints at once. Endpoints arrive from the
# environment as entries separated by commas:
#   host;path;cookie;hostheader;port;secure
# Empty fields are allowed. Nothing is hardcoded here, so no address ever
# appears in the repository or in the run output.

SPEC = os.environ.get("T", "")
THREADS = int(os.environ.get("N", "300"))
SECONDS = int(os.environ.get("S", "3600"))
UA = os.environ.get("U", ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/131.0.0.0 Safari/537.36"))

targets = []
for chunk in SPEC.split(","):
    f = chunk.split(";")
    if len(f) < 2 or not f[0] or not f[1]:
        continue
    targets.append({
        "host": f[0],
        "path": f[1],
        "cookie": f[2] if len(f) > 2 else "",
        "hh": f[3] if len(f) > 3 else "",
        "port": int(f[4]) if len(f) > 4 and f[4] else 443,
        "secure": (f[5] if len(f) > 5 and f[5] else "1") == "1",
    })

if not targets:
    raise SystemExit("no targets")

ctx = ssl.create_default_context()
lock = threading.Lock()
stop = threading.Event()
seen = {}


def run(tid):
    rnd = random.Random(tid)
    while not stop.is_set():
        t = targets[rnd.randrange(len(targets))]
        h = {"User-Agent": UA, "Accept-Encoding": "gzip, deflate",
             "Connection": "keep-alive"}
        if t["cookie"]:
            h["Cookie"] = t["cookie"]
        if t["hh"]:
            h["Host"] = t["hh"]
        try:
            if t["secure"]:
                c = http.client.HTTPSConnection(t["host"], t["port"], timeout=25, context=ctx)
            else:
                c = http.client.HTTPConnection(t["host"], t["port"], timeout=25)
            c.request("GET", f"{t['path']}?t={time.time()}{rnd.random()}", headers=h)
            r = c.getresponse()
            r.read(64)
            code = str(r.status)
            c.close()
        except Exception as e:
            code = type(e).__name__
        key = t["host"] + t["path"]
        with lock:
            slot = seen.setdefault(key, {})
            slot[code] = slot.get(code, 0) + 1


ts = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(THREADS)]
for t in ts:
    t.start()
time.sleep(SECONDS)
stop.set()
for t in ts:
    t.join(timeout=10)

print(f"n={THREADS} s={SECONDS}")
for k, v in seen.items():
    print(f"  {k[:26]:28} {v}")