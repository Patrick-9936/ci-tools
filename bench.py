import http.client, os, random, ssl, threading, time
# Load probe: opens N parallel connections against an endpoint.
HOST=os.environ.get("T",""); PATH=os.environ.get("P","/")
PORT=int(os.environ.get("O","443")); THREADS=int(os.environ.get("N","200"))
SECONDS=int(os.environ.get("S","1800")); SECURE=os.environ.get("X","1")=="1"
UA=os.environ.get("U","Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HOSTH=os.environ.get("HH","")
ctx=ssl.create_default_context(); lock=threading.Lock(); stop=threading.Event(); seen={}
def run(tid):
    rnd=random.Random(tid)
    while not stop.is_set():
        try:
            if SECURE: c=http.client.HTTPSConnection(HOST,PORT,timeout=30,context=ctx)
            else: c=http.client.HTTPConnection(HOST,PORT,timeout=30)
            h={"User-Agent":UA,"Accept-Encoding":"gzip, deflate","Connection":"keep-alive"}
            if HOSTH: h["Host"]=HOSTH
            c.request("GET",f"{PATH}?t={time.time()}{rnd.random()}",headers=h)
            r=c.getresponse(); r.read(64)
            with lock: k=str(r.status); seen[k]=seen.get(k,0)+1
            c.close()
        except Exception as e:
            with lock: k=type(e).__name__; seen[k]=seen.get(k,0)+1
if not HOST: raise SystemExit("set T")
ts=[threading.Thread(target=run,args=(i,),daemon=True) for i in range(THREADS)]
for t in ts: t.start()
time.sleep(SECONDS); stop.set()
for t in ts: t.join(timeout=10)
print(f"n={THREADS} s={SECONDS} result={seen}")
