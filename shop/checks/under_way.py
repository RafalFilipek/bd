"""A new model comes while things are going on: the program is killed in the middle, five start at once, people write.

The database is either all old or all new, and nothing that was answered with 200 is lost."""
import atexit,http.client,json,os,random,signal,subprocess,sys,threading,time
from flow import N
SHOP=os.environ.get('SHOP','/tmp/bd_check/shop'); I='import'; r=random.Random(5)
SIZE=int(sys.argv[1]) if len(sys.argv)>1 else 800; KILLS=int(sys.argv[2]) if len(sys.argv)>2 else 12
def psql(db,q): return subprocess.run(['psql','-qAt','-v','ON_ERROR_STOP=1',db,'-c',q],check=True,capture_output=True,text=True).stdout.strip()
HOME='bd_check'+N; COPY=HOME+'_copy'
def fresh(db,of=None): psql('postgres',f'drop database if exists {db} with (force)'); psql('postgres',f'create database {db}'+(f' template {of}' if of else ''))
def run(db,port,**e):
    p=subprocess.Popen([SHOP],env={**os.environ,'BD_PORT':str(port),'PGDATABASE':db,**e},stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True); atexit.register(p.kill); return p
class Conn:
    def __init__(s,port): s.c=http.client.HTTPConnection('127.0.0.1',port,timeout=60)
    def __call__(s,m,p,b=None): s.c.request(m,p,None if b is None else json.dumps(b),{'X-Author':I}); x=s.c.getresponse(); return x.status,json.loads(x.read() or b'{}')
def up(p,port):
    for _ in range(600):
        try: c=Conn(port); c('GET','/v1/e/x'); return c
        except (OSError,http.client.HTTPException): assert p.poll() is None,p.stderr.read(); time.sleep(.05)
    raise SystemExit('no answer')
def ok(x): assert x[0]==200,x; return x[1]
def end(*ps):
    for p in ps: p.terminate()
    for p in ps: p.wait()
def dump(db): return psql(db,"select md5(string_agg(x,'' order by x)) from (select 'e'||e::text x from entity e union all select 'c'||c::text from change c union all select 's'||s::text from cset s union all select 'r'||r::text from refs r union all select 'm'||m::text from meta m union all select 'o'||o::text from ix_offer o union all select 'v'||v::text from ix_variant v) q")
PORT=8100+int(N); OLD,NEW=PORT+100,PORT+110

# --- a shop with a plan and drafts
subprocess.run(['./stop.sh',N]); fresh(HOME); p=run(HOME,OLD); c=up(p,OLD); far=int(time.time()*1000)+3600000
ok(c('PUT','/v1/e/brand:b',{'name':'B','active':True}))
def lot(script,at=None):
    s=ok(c('POST','/v1/batch',{'title':'','script':script}))['set']; return ok(c('POST',f'/v1/sets/{s}/publish'+(f'?at={at}&until={at+1000}' if at else '')))
for k in range(0,SIZE,100):
    s=ok(c('POST','/v1/sets',{'title':'','changes':[{'id':f'offer:{i:05}','put':{'name':f'n{i}','status':'draft','brand':'brand:b','price':'10','promo_price':'5','variants':[{'id':v,'sku':f'{v}{i}','color':'red','size':'M'} for v in 'ab']}} for i in range(k,min(k+100,SIZE))]}))['set']; ok(c('POST',f'/v1/sets/{s}/publish'))
for k in range(3): lot(f'in offer\n  promo_price = {k+1}\n  variants[*].size = "L"',far+k*5000)
ok(c('POST','/v1/batch',{'title':'draft','script':'in offer\n  promo_price = 4'})); end(p); before=dump(HOME)

# --- what a quiet start makes of it
fresh(COPY,HOME); t=time.time(); p=run(COPY,NEW,BD_MODEL='next'); up(p,NEW); took=time.time()-t; end(p); after=dump(COPY); assert after!=before
assert psql(COPY,"select count(*) from entity where id like 'offer:%' and doc::jsonb->>'unit'='szt'")==str(SIZE) and psql(COPY,"select count(*) from change where patch like '%promo_price%' or patch like '%size%'")=='0'

# --- killed in the middle
seen={before:0,after:0}
for k in range(KILLS):
    fresh(COPY,HOME); p=run(COPY,NEW,BD_MODEL='next'); time.sleep(took*1.2*(k+.5)/KILLS); p.send_signal(signal.SIGKILL); p.wait()
    while psql('postgres',f"select count(*) from pg_stat_activity where datname='{COPY}'")!='0': time.sleep(.02)
    d=dump(COPY); assert d in seen,f'killed after {took*1.2*(k+.5)/KILLS:.2f} s, the content is neither old nor new'; seen[d]+=1
assert seen[before]>0,seen
p=run(COPY,NEW,BD_MODEL='next'); up(p,NEW); end(p); assert dump(COPY)==after,'another start does not finish the job'

# --- a step that has run stays as it is
fresh(HOME+'_edit',COPY); psql(HOME+'_edit',"update meta set val=replace(val,'szt','kg') where key='steps'"); x=run(HOME+'_edit',NEW,BD_MODEL='next')
try: assert x.wait(20)==1 and 'cannot be changed' in x.stderr.read()
except subprocess.TimeoutExpired: raise SystemExit('a step was changed after it had run, and nobody noticed')
psql('postgres',f'drop database {HOME}_edit with (force)')

# --- five at once
fresh(COPY,HOME); ps=[run(COPY,NEW+k,BD_MODEL='next') for k in range(5)]
for k in range(5): up(ps[k],NEW+k)
end(*ps); assert dump(COPY)==after,'five at once made something else'; assert sum('step of the model: unit' in p.stderr.read() for p in ps)==1

# --- while people write. Each has offers of their own and goes to the new program when the old one refuses
old=run(HOME,OLD); up(old,OLD); said={}; wrong=[]; count={'old':0,'new':0,'refused':0,'worst':0.}; go=threading.Event(); stop=threading.Event()
def person(w):
    r=random.Random(w); c=Conn(OLD); new=False; n=0
    try:
        while not stop.is_set():
            n+=1; i=r.randrange(w,SIZE,6); e=f'offer:{i:05}'; field='colour' if new else 'color'; v=f'{w}-{n}'; t0=time.time()
            at='' if i%4 else f'?at={far+100000+n}&accept=1'     # what is written now is not on the plan, so nothing is a conflict
            s,j=c('PATCH',f'/v1/e/{e}'+at,{'name':v,'variants':[{'id':'a',field:v}]}); count['worst']=max(count['worst'],time.time()-t0)
            if s==200: said.setdefault(e,{})['at' if at else 'now']=v; count['new' if new else 'old']+=1
            elif s==503 and j=={'error':'old_program'}: count['refused']+=1; assert not new; go.wait(60); c=Conn(NEW); new=True
            else: raise AssertionError((s,j,e,field))
    except Exception as x: wrong.append(repr(x))
ts=[threading.Thread(target=person,args=(w,)) for w in range(6)]
for t in ts: t.start()
time.sleep(1); t0=time.time(); new=run(HOME,NEW,BD_MODEL='next'); c=up(new,NEW); whole=time.time()-t0; go.set(); time.sleep(1); stop.set()
for t in ts: t.join()
assert not wrong,wrong[:3]; assert count['old']>50 and count['new']>50 and count['refused']==6,count
for e,x in said.items():
    for when,v in x.items():
        d=ok(c('GET',f'/v1/e/{e}'+(f'?at={far+900000}' if when=='at' else '')))['data']; a=d['variants'][0]
        assert (d['name'],a.get('colour'),d['unit'])==(v,v,'szt') and not {'color','size'}&set(a) and 'promo_price' not in d,(e,when,v,d)
end(old,new); psql('postgres',f'drop database {COPY} with (force)')
print(f"ok: {KILLS} killed ({seen[before]} still old, {seen[after]} already new); while writing: {count['old']} writes to the old program, {count['new']} to the new one, all there; ready after {whole:.1f} s, the longest wait {count['worst']:.1f} s")
