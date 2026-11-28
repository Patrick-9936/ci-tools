import http.client, ssl, sys, threading, time
from collections import Counter
H="kzgdz.com"; P="/"
N=int(sys.argv[1]); S=int(sys.argv[2])
ctx=ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
c=Counter(); stop=threading.Event(); lat=[]
def w():
    while not stop.is_set():
        t=time.time()
        try:
            k=http.client.HTTPSConnection(H,443,timeout=15,context=ctx)
            k.request("GET",P,headers={"User-Agent":"Mozilla/5.0","Connection":"close"})
            r=k.getresponse(); r.read(64); c[str(r.status)]+=1; lat.append(time.time()-t); k.close()
        except Exception as e: c[type(e).__name__]+=1
ts=[threading.Thread(target=w,daemon=True) for _ in range(N)]
for t in ts: t.start()
time.sleep(S); stop.set(); time.sleep(1)
lat.sort()
p50 = lat[len(lat)//2]*1000 if lat else 0
print("коды:",dict(c)," rps≈%.0f"%(sum(v for k,v in c.items() if k.isdigit())/S)," p50=%.0fms"%p50)
