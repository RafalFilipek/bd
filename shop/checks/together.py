"""Many clients at once on the real server; what they saw goes to lin/order.bin. together.py HISTORIES [kill]"""
import threading,random,json,sys,time,subprocess,os,http.client,signal
from flow import C,N,now
ENV={**os.environ,'BD_PORT':str(8100+int(N)),'PGDATABASE':'bd_check'+N}; H=int(sys.argv[1]); KILL=len(sys.argv)>2; I=dict(who='import'); t0=time.perf_counter_ns(); clock=lambda:time.perf_counter_ns()-t0
def ok(r): assert r[0]==200,r; return r[1]
def again():
    while True:   # like any supervisor: the port is free a moment after the old process is gone
        q=subprocess.Popen(['/tmp/bd_check/shop'],env=ENV,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(.15)
        if q.poll() is None: return q
def history(h,seed):
    r0=random.Random(seed); a=C(); O=[f'offer:h{h}-{i}' for i in range(3)]; B=f'brand:h{h}'; X=f'brand:x{h}'
    for b in (B,X): ok(a('PUT','/v1/e/'+b,{'name':b,'active':True},**I))
    for o in O: ok(a('PUT','/v1/e/'+o,{'name':f'hist{h}hist','status':'draft','price':'0'},**I))
    log=[]; lock=threading.Lock(); 
    def client(k):
        r=random.Random(seed*100+k); c=C(); c.c=http.client.HTTPConnection('127.0.0.1',PORTS[k%len(PORTS)])
        for _ in range(9):
            o=r.randrange(3); x=r.random(); f=clock(); op=None
            try:
                if x<.09:
                    p,q=r.sample(range(3),2); op=['copy',p,q]; s,j=c('POST','/v1/batch?publish=1',{'title':'','script':f'change {O[p]}\n  price = @{O[q]}.price + 1'},**I); assert s in(200,503) or j['problems'][0]['code']=='nothing',(s,j); s=200 if s==422 else s
                elif x<.16: op=['raise']; s,j=c('POST','/v1/batch?publish=1',{'title':'','script':f'in offer where name has "hist{h}hist"\n  price = price + 1'},**I); assert s in(200,503),(s,j)
                elif x<.22: v=r.randint(1,9); op=['price',o,v]; s,j=c('PATCH','/v1/e/'+O[o],{'price':str(v)},**I); assert s in(200,503),(s,j)
                elif x<.33:
                    p,q=r.sample(range(3),2); v=r.randint(10,19); j=ok(c('POST','/v1/sets',{'title':'','changes':[{'id':O[p],'patch':{'price':str(v)}},{'id':O[q],'patch':{'price':str(v)}}]},**I)); f=clock(); op=['two',p,q,v]; s,_=c('POST',f"/v1/sets/{j['set']}/publish?accept=1",**I); assert s in(200,503),s
                elif x<.52: v=r.randint(0,2); op=['slug',o,v,1]; s,j=c('PATCH','/v1/e/'+O[o],{'slug':f's{h}-{v}' if v else None},**I); op[3]=int(s==200)
                elif x<.64: v=r.randint(0,1); op=['brand',o,v,1]; s,j=c('PATCH','/v1/e/'+O[o],{'brand':B if v else None},**I); op[3]=int(s==200)
                elif x<.70: op=['kill',1]; s,j=c('DELETE','/v1/e/'+B,**I); op[1]=int(s==200); s=200 if s==404 else s; op=op if j.get('error')!='not_found' else None
                elif x<.76: op=['make']; s,j=c('PUT','/v1/e/'+B,{'name':'n','active':True},**I); assert s in(200,503),(s,j)
                elif x<.9: s,j=c('GET','/v1/e/'+O[o]); d=ok((s,j))['data']; op=['see',o,int(float(d['price'])),int(d.get('slug','-0')[-1]),int('brand' in d)]
                else:
                    s,j=c('POST','/v1/list',{'in':'offer','search':f'hist{h}hist','sort':'id'}); it=ok((s,j))['items']; assert len(it)==3,it; op=['list']+[int(float(z['fields']['price'])) for z in it]; op=None if s!=200 else op
                e=clock()
                if s==503: op=None
            except (http.client.HTTPException,OSError):
                e=-1; c=C(); c.c=http.client.HTTPConnection('127.0.0.1',PORTS[k%len(PORTS)]); time.sleep(.25)
                # The server died under this request: it may have happened or not. An answer that never came is taken as yes.
                if op and op[0] in('see','list'): op=None
                if op:
                    with lock: log.append([k+100*len(log),f,-1]+op)
                op=None
            if op:
                with lock: log.append([k,f,e]+op)
    ts=[threading.Thread(target=client,args=(k,)) for k in range(6)]; [t.start() for t in ts]
    if KILL: time.sleep(r0.uniform(.01,.08)); os.kill(P[0],signal.SIGKILL); q=again(); P[0]=q.pid; open(f'/tmp/bd_check/{N}.pid','w').write(str(q.pid))
    [t.join() for t in ts]
    for _ in range(50):
        try: a=C(); a('GET','/v1/e/'+B); break
        except (http.client.HTTPException,OSError): time.sleep(.1)
    f=clock()
    for o in range(3): d=ok(a('GET','/v1/e/'+O[o]))['data']; log.append([99,f,clock(),'see',o,int(float(d['price'])),int(d.get('slug','-0')[-1]),int('brand' in d)]); f=clock()
    return log
PORTS=[8100+int(x) for x in os.environ.get('SERVERS',N).split(',')]
P=[int(open(f'/tmp/bd_check/{N}.pid').read())]
out=[history(f'{sys.argv[1]}{"k" if KILL else ""}{i}',i) for i in range(H)]
kinds={}
for l in out:
    for x in l: k=x[3]+(' ?' if x[2]<0 else ' nie' if x[3] in('slug','brand') and x[6]==0 or x[3]=='kill' and x[4]==0 else ''); kinds[k]=kinds.get(k,0)+1
print(kinds)
open(f'/tmp/bd_check/hist{N}.jsonl','w').write('\n'.join(json.dumps(l) for l in out)+'\n')
