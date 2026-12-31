"""Lists made again from content and plan have to be the same as lists kept up to date write by write."""
import os,random,subprocess,sys,time,http.client
from flow import C,N,now
from stories import sql
from lists import off
T=['ix_offer','ix_variant','ix_variant_price','ix_brand']; I=dict(who='import'); r=random.Random(5)
def ask(q): return subprocess.run(['psql','-qAt','bd_check'+N,'-c',q],check=True,capture_output=True,text=True).stdout
def look(): return {t:sorted(ask(f'select x::text from {t} x').split('\n')) for t in T}
def start(lists):
    p=f'/tmp/bd_check/{N}.pid'; subprocess.run(['kill',open(p).read().strip()]); time.sleep(.5)
    q=subprocess.Popen([os.environ.get('SHOP','/tmp/bd_check/shop')],env={**os.environ,'BD_PORT':str(8100+int(N)),'PGDATABASE':'bd_check'+N,'BD_LISTS':lists},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); open(p,'w').write(str(q.pid))
    for _ in range(200):
        try: return C()('GET','/v1/e/x') and None
        except (OSError,http.client.HTTPException): time.sleep(.1)
    sys.exit('the server does not answer')
def ok(x): assert x[0]==200,x; return x[1]
c=C(); n=1300
for b in range(50): ok(c('PUT',f'/v1/e/brand:{b}',{'name':f'Marka {b}','active':True},**I))
s=ok(c('POST','/v1/sets',{'title':'x','changes':[{'id':f'offer:o{i}','put':off(i)} for i in range(n)]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish',**I))
at=now()+3600000
for k in range(60):
    es=r.sample(range(n),r.randint(1,30)); a=at+r.randint(0,9)*1000
    p=lambda:r.choice([{'price':str(r.randint(1,99))},{'name':f'N{r.random()}'},{'variants':[{'id':'v1','$gone':True}]},{'variants':[{'id':'v2','color':'x'}]},{'variants':[{'id':'v3','prices':[{'id':'pl','amount':'3'}]}]}])
    s=ok(c('POST','/v1/sets',{'title':'x','changes':[{'id':f'offer:o{e}','patch':p()} for e in es]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish?accept=1&at={a}'+(f'&until={a+r.randint(1,9)*700}' if r.random()<.6 else ''),**I))
assert any([c('DELETE',f'/v1/e/offer:o{e}',**I)[0]==200 for e in r.sample(range(n),60)])   # refused where something is planned
kept=look(); assert len(kept['ix_offer'])>n
start('few'); assert ask("select count(*) from pg_tables where tablename like 'ix\\_%'").strip()=='1'
x=ok(C()('POST','/v1/list',{'in':'offer','where':[{'field':'slug','is':'o-7'}]}))['items']; assert len(x)<=1
start(''); again=look()
bad=[t for t in T if kept[t]!=again[t]]
for t in bad: print(t,'only kept',[z for z in kept[t] if z not in again[t]][:3],'only made',[z for z in again[t] if z not in kept[t]][:3])
# A program with other lists starts beside this one, which from then on cannot write: it would keep the wrong lists.
x=subprocess.Popen([os.environ.get('SHOP','/tmp/bd_check/shop')],env={**os.environ,'BD_PORT':str(8300+int(N)),'PGDATABASE':'bd_check'+N,'BD_LISTS':'few'},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for _ in range(200):
    code=C()('PATCH','/v1/e/brand:1',{'name':'Marka 1'},**I)[0]
    if code!=200: break
    time.sleep(.05)
x.kill(); assert code==503,'an old program writes to new lists'
print('rows',{t:len(kept[t]) for t in T},'different tables',bad); sys.exit(bool(bad))
