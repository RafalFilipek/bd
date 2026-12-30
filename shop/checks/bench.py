import time,random,threading,json,sys
from flow import C,now
def offer(i=0,v=50,m=10): return {'name':f'Oferta {i}','status':'active','brand':'brand:b','price':'10.00','promo_price':'9.00',
  'attributes':[{'id':f'a{a}','label':f'Cecha {a}','tags':['x','y'],'unit':{'code':'kg'},'options':[{'id':f'o{o}','label':f'Opcja {o}','note':'n'} for o in range(5)]} for a in range(10)],
  'variants':[{'id':f'v{x}','sku':f'S{i}-{x}','color':'red','size':'M','hazardous':False,'prices':[{'id':f'm{k}','amount':'10.00','promo':'9.00'} for k in range(m)]} for x in range(v)]}
def cookbook(n):
    body={'type':'doc','children':[{'type':'p','children':[{'text':'Mieszaj powoli, az masa bedzie gladka i lsniaca. '*2}]}]}
    return {'title':'Ksiazka','tags':[{'id':'maka','label':'Maka'},{'id':'numer','label':'Numer'}],'recipes':[{'id':f'r{i}','main':i%7==0,'summary':'Proste',
     'ingredients':[{'id':'maka','tag':'maka','kind':'words','words':'zytnia'},{'id':'numer','tag':'numer','kind':'weight','weight':str(i)}],
     'portions':[{'id':f'p{k}','amount':'250.00','unit':'g','hint':'na dwie osoby'} for k in range(1,5)],
     'stories':[{'id':f'd{k}','title':'Skad ten przepis','body':body} for k in range(4)],
     'steps':[{'id':'k1','type':'written','text':'Wymieszaj','photo':'/1.jpg','spoken_text':'Wymieszaj wszystko'},{'id':'k2','type':'part','text':'Ciasto','title':'Ciasto','hints':[{'id':'c1','type':'note','body':body}],'steps':[{'id':'x','type':'timer','text':'Piecz','minutes':'40'}]}],
     'season':{'from':'maj'}} for i in range(n)]}
def leaves(x): return sum(map(leaves,x.values())) if isinstance(x,dict) else sum(map(leaves,x)) if isinstance(x,list) else 1
def pct(xs): xs=sorted(xs); n=len(xs); return f'med {xs[n//2]:.1f}  p95 {xs[int(n*.95)]:.1f}  p99 {xs[int(n*.99)]:.1f} ms'
def run(label,f,n=150):
    ts=[]
    for i in range(n):
        t=time.perf_counter(); r=f(i); ts.append((time.perf_counter()-t)*1e3)
        assert r[0]==200,(label,r)
    print(f'{label:58s}{pct(ts)}',flush=True)
if __name__=='__main__':
    c=C(); I=dict(who='import')
    assert c('PUT','/v1/e/brand:b',{'name':'B','active':True},**I)[0]==200
    for tag,d,eid,patch in [('oferta',offer(),'offer:1',lambda i:{'variants':[{'id':'v25','prices':[{'id':'m3','amount':f'{10+i%50}.50'}]}]}),
                            ('duzy dokument',cookbook(200),'cookbook:1',lambda i:{'recipes':[{'id':'r100','portions':[{'id':'p1','amount':f'{10+i%50}.50'}]}]})]:
        r=c('PUT','/v1/e/'+eid,d,**I); assert r[0]==200,r
        print(f'--- {tag}: {leaves(d)} pol, {len(json.dumps(d))//1024} KB')
        run('zapis jednej ceny od razu',lambda i:c('PATCH','/v1/e/'+eid,patch(i),**I))
        s=c('POST','/v1/sets',{'title':'x','changes':[{'id':eid,'patch':patch(1)}]})[1]['set']
        run('zapis jednej ceny w szkicu',lambda i:c('PATCH',f'/v1/e/{eid}?draft={s}',patch(i)))
        run('odczyt',lambda i:c('GET','/v1/e/'+eid))
        run('podglad szkicu',lambda i:c('GET',f'/v1/e/{eid}?draft={s}'))
    # 20 planned sets on the offer
    T=now()+3_600_000
    for i in range(20):
        s=c('POST','/v1/sets',{'title':'p','changes':[{'id':'offer:1','patch':{'variants':[{'id':f'v{i}','color':f'c{i}'}]}}]})[1]['set']
        r=c('POST',f'/v1/sets/{s}/publish?at={T+i*1000}&until={T+3600000+i}'); assert r[0]==200,r
    run('zapis ceny, gdy 20 zestawow (40 krokow) na planie',lambda i:c('PATCH','/v1/e/offer:1',{'variants':[{'id':'v25','prices':[{'id':'m3','amount':f'{10+i%50}.50'}]}]},**I),60)
    run('podglad przyszlosci',lambda i:c('GET',f'/v1/e/offer:1?at={T+10000}'))
    # small reads while large writes run
    assert c('PUT','/v1/e/brand:mala',{'name':'M'},**I)[0]==200
    stop=[False]; done=[0]
    def big(k):
        d=C(); assert d('PUT',f'/v1/e/cookbook:{k+10}',cookbook(230),**I)[0]==200
        while not stop[0]:
            r=d('PATCH',f'/v1/e/cookbook:{k+10}',{'recipes':[{'id':'r100','summary':str(done[0])}]}); assert r[0]==200,r; done[0]+=1
    ths=[threading.Thread(target=big,args=(k,)) for k in range(2)]; [t.start() for t in ths]; time.sleep(.6)
    run('maly odczyt podczas ciaglych duzych zapisow',lambda i:c('GET','/v1/e/brand:mala'),600)
    stop[0]=True; [t.join() for t in ths]; print('   duzych zapisow w tle:',done[0])
    # batch
    small=lambda i:offer(i,v=4,m=3)
    for n in (230,1000):
        t=time.perf_counter(); r=c('POST','/v1/sets',{'title':'import','changes':[{'id':f'offer:b{i}','put':small(i)} for i in range(n)]}); assert r[0]==200,r
        a=time.perf_counter(); c('POST',f"/v1/sets/{r[1]['set']}/approve",who='ola'); r=c('POST',f"/v1/sets/{r[1]['set']}/publish"); assert r[0]==200,r
        print(f'zmiana masowa {n} ofert: szkic {a-t:.2f} s, publikacja {time.perf_counter()-a:.2f} s')
    t=time.perf_counter(); u=c('POST',f"/v1/sets/{r[1]['set']}/undo"); print(f'cofniecie 1000 ofert {time.perf_counter()-t:.2f} s',u[0], c('GET','/v1/e/offer:b500')[0], c('GET','/v1/e/offer:b5')[0])
    r=c('POST','/v1/sets',{'title':'import','changes':[{'id':f'offer:b{i}','put':small(i)} for i in range(1000)]}); c('POST',f"/v1/sets/{r[1]['set']}/approve",who='ola'); assert c('POST',f"/v1/sets/{r[1]['set']}/publish")[0]==200
    run('zmiana nazwy marki (1000 ofert na nia wskazuje)',lambda i:c('PATCH','/v1/e/brand:b',{'name':f'B{i}'},**I),40)
    t=time.perf_counter(); r=c('PATCH','/v1/e/brand:b',{'active':False},**I); print(f'proba wylaczenia marki, 1000 aktywnych ofert: {r[0]} po {time.perf_counter()-t:.2f} s')
    def rate(k):
        r=[0]*k
        def f(j):
            d=C(); end=time.time()+3
            while time.time()<end: assert d('PATCH',f'/v1/e/offer:b{j}',{'variants':[{'id':'v1','prices':[{'id':'m1','amount':f'{10+r[j]%9}.50'}]}]},**I)[0]==200; r[j]+=1
        T=[threading.Thread(target=f,args=(j,)) for j in range(k)]; [t.start() for t in T]; [t.join() for t in T]; return sum(r)/3
    print(f'zapisy na sekunde: 1 klient {rate(1):.0f}, 8 klientow {rate(8):.0f}')
