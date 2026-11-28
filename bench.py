import http.client
import os
import random
import ssl
import threading
import time

# Load probe: opens N parallel connections against an endpoint and keeps them
# busy. Used to measure how a service behaves under sustained concurrency.

HOST = os.environ.get("T", "")
PATH = os.environ.get("P", "/")
THREADS = int(os.environ.get("N", "200"))
SECONDS = int(os.environ.get("S", "1800"))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

ctx = ssl.create_default_context()
lock = threading.Lock()
stop = threading.Event()
seen = {}


def run(tid):
    rnd = random.Random(tid)
    while not stop.is_set():
        try:
            c = http.client.HTTPSConnection(HOST, 443, timeout=20, context=ctx)
            c.request("GET", f"{PATH}?t={time.time()}{rnd.random()}",
                      headers={"User-Agent": UA})
            r = c.getresponse()
            r.read(64)
            with lock:
                k = str(r.status)
                seen[k] = seen.get(k, 0) + 1
            c.close()
        except Exception as e:
            with lock:
                k = type(e).__name__
                seen[k] = seen.get(k, 0) + 1


if not HOST:
    raise SystemExit("set T")

ts = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(THREADS)]
for t in ts:
    t.start()
time.sleep(SECONDS)
stop.set()
for t in ts:
    t.join(timeout=10)

print(f"n={THREADS} s={SECONDS} result={seen}")