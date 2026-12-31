from flow import C,now
from lists import *
import time
def b(l,s,q='',n=5):
    ts=[]
    for i in range(n): t=time.perf_counter(); r=c('POST','/v1/batch'+q,{'title':'t','script':s.replace('$i',str(i+2))},who='import'); ts.append((time.perf_counter()-t)*1000); assert r[0]==200,r
    print(f'{l:48s} {sorted(ts)[n//2]:7.0f} ms   zmienionych {r[1]["changed"]}'); return r[1]['set']
b('jedna marka (200 ofert), szkic','in offer where brand is "brand:3"\n  price = price - 15%')
b('jedna marka, od razu','in offer where brand is "brand:3"\n  price = price + $i','?publish=1')
s=b('10 tys. ofert, szkic','in offer\n  price = price - 15%',n=3)
t=time.time(); r=c('POST',f'/v1/sets/{s}/publish?accept=1',who='import'); assert r[0]==200,r; print('publikacja tego szkicu',r[0],f'{time.time()-t:.1f} s')
b('10 tys. ofert, ceny czerwonych wariantow, od razu','in offer\n  variants[color is "red"].prices[*].amount = round(amount * 0.9, 0) - 0.0$i','?publish=1',2)
T=now()+3*86400_000; b('10 tys. ofert, za trzy dni','in offer\n  promo_price = price - $i%',f'?publish=1&at={T}',1)
