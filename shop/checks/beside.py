"""What other people feel while a script changes 10 thousand offers."""
import threading,time
from flow import C
from bench import pct
c=C(); I=dict(who='import'); stop=[False]; out={'odczyt':[], 'zapis':[]}
c('PUT','/v1/e/brand:z',{'name':'z','active':True},**I); c('PUT','/v1/e/offer:zz',{'name':'zz','status':'draft','price':'7'},**I)
def go(k,f):
    d=C(); i=0
    while not stop[0]: t=time.perf_counter(); r=f(d,i); assert r[0]==200,r; out[k].append((time.perf_counter()-t)*1000); i+=1; time.sleep(.005)
F={'odczyt':lambda d,i:d('GET','/v1/e/offer:o5'),'zapis':lambda d,i:d('PUT','/v1/e/brand:z',{'name':f'z{i}','active':True},**I)}
def show(l): print(l,{k:f'med {sorted(v)[len(v)//2]:.1f} p95 {sorted(v)[int(len(v)*.95)]:.1f} max {max(v):.0f} ms ({len(v)})' for k,v in out.items()}); [v.clear() for v in out.values()]
ts=[threading.Thread(target=go,args=x) for x in F.items()]; [t.start() for t in ts]; time.sleep(3); show('spokojnie')
t=time.time(); r=c('POST','/v1/batch?publish=1&accept=1',{'title':'','script':'in offer where price above 8\n  price = price + 1'},**I); print('skrypt',r[0],r[1].get('changed'),f'{time.time()-t:.1f} s'); show('w trakcie skryptu'); stop[0]=True; [t.join() for t in ts]
