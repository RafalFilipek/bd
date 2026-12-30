"""Every order of events of the model, done on the real server and the real Postgres. conform.py PART OF"""
import json,sys,subprocess,time
from flow import C,N
from old_bugs import STATE
part,of=int(sys.argv[1]),int(sys.argv[2]); c=C()
S=[json.loads(l) for l in open('/tmp/bd_check/model.jsonl')]
T='entity cset change approval refs outbox ix_offer ix_variant ix_variant_price ix_brand test_clock'.split()
p=subprocess.Popen(['psql','-qAt','bd_check'+N],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def sql(q):
    p.stdin.write(q+';\n\\echo =\n'); p.stdin.flush(); out=[]
    while (l:=p.stdout.readline())!='=\n': assert l,q; out.append(l.strip())
    return out
sql("set client_min_messages=error; create table if not exists test_clock(at bigint); delete from test_clock; insert into test_clock values(1000); create or replace function now_ms() returns bigint language sql volatile as 'select at from test_clock'")
for t in T[:-1]: sql(f'delete from {t}')
sql('drop schema if exists snap cascade; create schema snap')
for t in T: sql(f'create unlogged table snap.{t} as select 0 as snap,x.* from {t} x where false')
cols={t:','.join('"'+x+'"' for x in sql(f"select attname from pg_attribute where attrelid='{t}'::regclass and attnum>0 and not attisdropped order by attnum")) for t in T}
def save(d): sql('begin; '+'; '.join(f'delete from snap.{t} where snap={d}; insert into snap.{t} select {d},x.* from {t} x' for t in T)+'; commit')
back={}
def restore(d): sql(back.setdefault(d,'begin; '+'; '.join(f'delete from {t}' for t in ['approval','change']+[x for x in T if x not in('approval','change')])+'; '+'; '.join(f'insert into {t}({cols[t]}) select {cols[t]} from snap.{t} where snap={d}' for t in T)+'; commit'))
AT=lambda t:1000+10*t; I=dict(who='import')
def ok(r): assert r[0]==200,r; return r[1]
ok(c('PUT','/v1/e/brand:a',{'name':'a','active':True},**I)); ok(c('PUT','/v1/e/brand:b',{'name':'b','active':True},**I))
ok(c('PUT','/v1/e/offer:1',{'name':'A','status':'active','brand':'brand:a','price':'100','variants':[{'id':'v','sku':'s'}]},**I))
D=[ok(c('POST','/v1/sets',{'title':str(i),'changes':[{'id':'offer:1','patch':x}]},who='anna'))['set'] for i,x in enumerate([{'price':'110','variants':[{'id':'v','sku':'x'}]},{'brand':'brand:b'},{'price':'105'}])]
def act(a,t):
    w=a.split()
    if w[0]=='tick': sql(f'update test_clock set at={AT(t+1)}'); return c('GET','/v1/e/offer:1')[0]
    if w[0]=='agree': return c('POST',f'/v1/sets/{D[int(w[1])]}/approve',who='ola')[0]
    if w[0]=='publish': x,l=t+int(w[2]),int(w[3]); return c('POST',f'/v1/sets/{D[int(w[1])]}/publish?at={AT(x)}'+(f'&until={AT(x+l)}' if l else ''),who='anna')[0]
    if w[0] in('withdraw','undo'): return c('POST',f'/v1/sets/{D[int(w[1])]}/{w[0]}',who='anna')[0]
    if w[0]=='fix': return c('PATCH','/v1/e/offer:1',{'variants':[{'id':'v','sku':'y'}]},**I)[0]
    if w[0]=='kill': return c('DELETE','/v1/e/brand:b',**I)[0]
    return c('PUT','/v1/e/brand:b',{'name':'b','active':True},**I)[0]
P={'100':0,'110':1,'105':2}
def look(t):
    out=[]
    for x in range(t,4):
        q='' if x==t else f'?at={AT(x)}'; d=ok(c('GET','/v1/e/offer:1'+q))['data']; b=c('GET','/v1/e/brand:b'+q)[0]
        v=[P[d['price']],'sxy'.index(d['variants'][0]['sku']),'ab'.index(d['brand'][-1]),int(b!=200)]
        l=ok(c('POST','/v1/list',{'in':'offer','where':[{'each':'variant','where':[{'field':'sku','is':'sxy'[v[1]]}]}],**({} if x==t else {'at':AT(x)})}))['items']
        assert [(i['fields']['price'],i['fields']['brand']) for i in l]==[({0:100,1:110,2:105}[v[0]],'brand:'+'ab'[v[2]])],('lista',x,l,v); out.append(v)
    return out
# a tree over all states; this process walks its share
kids={}; seen={0}; q=[0]
for s in q:
    for a,to in S[s]['acts']:
        if to>=0 and to not in seen: seen.add(to); q.append(to); kids.setdefault(s,{})[a]=to
def size(s): return 1+sum(size(x) for x in kids.get(s,{}).values())
heads=[]; 
def cut(s,d,path):
    if d==2 or not kids.get(s): heads.append((size(s),s,path)); return
    heads.append((1,s,path+['only'])); [cut(to,d+1,path+[(a,s)]) for a,to in kids[s].items()]
cut(0,0,[]); heads.sort(key=lambda h:-h[0]); load=[0]*of; mine=[]
for h in heads:
    i=load.index(min(load)); load[i]+=h[0]
    if i==part: mine.append(h)
n={'stany':0,'przejscia':0,'odmowy':0}; bad=0; began=time.time()
def visit(s,d,path,deep):
    global bad
    save(d); n['stany']+=1; t=S[s]['state']['t']; clean=False; h=None
    for a,to in S[s]['acts']:
        if not clean: restore(d); clean=True
        got=act(a,t)
        try:
            if to<0:
                n['odmowy']+=1; assert got!=200,'serwer przyjal, model odmawia'
                if n['odmowy']%5==0: h=h or None; x=sql(STATE); restore(d); assert x==sql(STATE),'odmowa cos zapisala'
            else:
                n['przejscia']+=1; clean=False; assert got==200,('serwer odmawia, model przyjmuje',got); v=look(S[to]['state']['t']); assert v==S[to]['state']['views'],(v,S[to]['state']['views'])
                if deep and kids.get(s,{}).get(a)==to: visit(to,d+1,path+[a],True); clean=False
        except AssertionError as x:
            bad+=1; print('ROZNICA',path+[a],str(x)[:300],flush=True); clean=False
            if bad>=3: sys.exit(1)
save(0)
for _,s,path in mine:
    restore(0); only=path and path[-1]=='only'; path=[x for x in path if x!='only']
    for a,x in path: assert act(a,S[x]['state']['t'])==200,path
    visit(s,1,[a for a,_ in path],not only)
print(part,n,'roznic',bad,f'{time.time()-began:.0f} s'); sys.exit(bool(bad))
