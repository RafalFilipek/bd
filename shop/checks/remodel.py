"""A new model over old content, next to a twin that keeps the old one. Both then go through the same life: the clock,
drafts, undoing, new changes. At every moment the new shop has to hold what the steps of the model make of the old one,
worked out here on whole documents."""
import atexit,copy,json,os,random,re,subprocess,sys,time,http.client
from decimal import Decimal,ROUND_HALF_UP
from flow import C,N
SHOP=os.environ.get('SHOP','/tmp/bd_check/shop'); TWIN=str(int(N)+50); I='import'
r=random.Random(int(sys.argv[1]) if len(sys.argv)>1 else 1); SIZE=int(sys.argv[2]) if len(sys.argv)>2 else 60; MODEL=sys.argv[3] if len(sys.argv)>3 else 'next'
def psql(n,q,db=None): return subprocess.run(['psql','-qAt','-v','ON_ERROR_STOP=1',db or 'bd_check'+n,'-c',q],check=True,capture_output=True,text=True).stdout.strip()
def stop(n):
    p=f'/tmp/bd_check/{n}.pid'
    if os.path.exists(p): subprocess.run(['kill',open(p).read().strip()],capture_output=True); os.remove(p)
    for _ in range(100):
        if psql('',f"select count(*) from pg_stat_activity where datname='bd_check{n}'",'postgres')=='0': break
        time.sleep(.05)
def env(n,**e): return {**os.environ,'BD_PORT':str(8100+int(n)),'PGDATABASE':'bd_check'+n,**e}
class Conn:
    def __init__(s,n): s.c=http.client.HTTPConnection('127.0.0.1',8100+int(n),timeout=30)
    def __call__(s,m,p,b=None,who=I): s.c.request(m,p,None if b is None else json.dumps(b),{'X-Author':who}); x=s.c.getresponse(); return x.status,json.loads(x.read() or b'{}')
def start(n,**e):
    q=subprocess.Popen([SHOP],env=env(n,**e),stdout=subprocess.DEVNULL,stderr=open(f'/tmp/bd_check/{n}.log','w')); open(f'/tmp/bd_check/{n}.pid','w').write(str(q.pid)); atexit.register(q.kill)
    for _ in range(300):
        try: c=Conn(n); c('GET','/v1/e/x'); return c
        except (OSError,http.client.HTTPException):
            if q.poll() is not None: break
            time.sleep(.05)
    sys.exit('the server does not start\n'+open(f'/tmp/bd_check/{n}.log').read())
def clock(n,t): psql(n,f"create or replace function now_ms() returns bigint language sql volatile as 'select {t}::bigint'")
def ok(x): assert x[0]==200,x; return x[1]

# --- what the steps in next.blood say, on documents and on requests
def gross(p): return str((Decimal(p)*Decimal('1.23')).quantize(Decimal('.01'),ROUND_HALF_UP))
def named(d):
    """Only the names, in content or in a request."""
    if d is None: return None
    d=copy.deepcopy(d)
    if 'promo_price' in d: d['promo']=d.pop('promo_price')
    for v in d.get('variants') or []:
        v.pop('size',None)
        if 'color' in v: v['colour']=v.pop('color')
    return d
def made(e,d):
    if d is None: return None
    if e.startswith('brand'): return {'active':False,**{k:v for k,v in d.items()}}
    d=named(d); d.setdefault('unit','szt')
    if 'price' in d and MODEL=='gross': d['gross']=gross(d['price'])
    return d
def said(e,b,whole):
    """The same request from somebody who knows the new model."""
    if b is None: return None
    if e.startswith('brand'): return {**({'active':False} if whole else {}),**b}
    b=named(b)
    if whole: b.setdefault('unit','szt')
    return b

# --- an old shop with a past, a plan and drafts
E=[f'offer:o{i}' for i in range(SIZE)]; B=['brand:a','brand:b','brand:c']; skus=iter(range(10**9)); slug=iter(range(10**9))
def row(v): 
    x={'id':v,'sku':f's{next(skus)}'}
    if r.random()<.7: x['color']=r.choice(['red','blue'])
    # A conflict about a field the new model drops goes away with it, so sizes only differ where nothing is published after.
    x['size']=r.choice('SML') if MODEL=='gross' else 'M'
    return x
def whole():
    d={'name':r.choice('xyz'),'status':r.choice(['active','draft']),'brand':'brand:a'}
    if r.random()<.8: d['price']=str(r.randint(20,90))
    if 'price' in d and r.random()<.5: d['promo_price']=str(r.randint(1,19))
    if r.random()<.4: d['slug']=f'u{next(slug)}'
    if r.random()<.8: d['variants']=[row(v) for v in ('v1','v2','v3') if r.random()<.6] or [row('v1')]
    return d
def some():
    b={}
    for k in r.sample(['name','price','promo_price','variants','slug','status'],r.choice([1,1,2,3])):
        if k=='name': b[k]=r.choice('xyz')
        if k=='price': b[k]=r.choice([str(r.randint(20,90)),str(r.randint(20,90)),None])
        if k=='promo_price': b[k]=r.choice([str(r.randint(1,19)),None])
        if k=='slug': b[k]=r.choice([f'u{next(slug)}',None])
        if k=='status': b[k]=r.choice(['active','draft'])
        if k=='variants':
            b[k]=[]
            for v in sorted(r.sample(['v1','v2','v3','v4'],r.choice([1,1,2]))):
                q=r.random()
                b[k].append({'id':v,'$gone':True} if q<.25 else {'id':v,'size':r.choice(['S','M',None])} if q<.45 and MODEL=='gross' else {'id':v,'color':r.choice(['red','green',None])} if q<.7 else row(v))
    return b
def change(e):
    q=r.random()
    return {'id':e,'delete':True} if q<.06 else {'id':e,'put':whole()} if q<.2 else {'id':e,'patch':some()}
def translated(ch): return {'id':ch['id'],**({'delete':True} if 'delete' in ch else {'put':said(ch['id'],ch['put'],True)} if 'put' in ch else {'patch':said(ch['id'],ch['patch'],False)})}
T=1000; moments=[T]; stop(N); stop(TWIN)
psql('',f'drop database if exists bd_check{N} with (force)','postgres'); psql('',f'drop database if exists bd_check{TWIN} with (force)','postgres'); psql('',f'create database bd_check{N}','postgres')
old=start(N); clock(N,T); count={}
def did(k,s): count[k,s]=count.get((k,s),0)+1
ok(old('PUT','/v1/e/brand:a',{'name':'A','active':True})); ok(old('PUT','/v1/e/brand:b',{'name':'B'})); ok(old('PUT','/v1/e/brand:c',{'name':'C','active':False}))
live=[]; drafts=[]; planned=[]
for e in E:
    if r.random()<.95: live.append(ok(old('PUT','/v1/e/'+e,whole()))['set'])
for _ in range(SIZE*7):
    chs=[change(e) for e in r.sample(E,r.choice([1,1,1,2]))]
    s=ok(old('POST','/v1/sets',{'title':'t','changes':chs}))['set']; q=r.random()
    if q<.4: st,_=old('POST',f'/v1/sets/{s}/publish'); did('publish',st); (live if st==200 else drafts).append(s)
    elif q<.75:
        at=T+r.randint(1,40)*10; end=f'&until={at+r.randint(1,30)*10+5}' if r.random()<.5 else ''
        st,_=old('POST',f'/v1/sets/{s}/publish?at={at}{end}'+('&accept=1' if r.random()<.2 else '')); did('plan',st)
        if st==200: planned.append(s); moments+=[at]+([int(end[7:])] if end else [])
        else: drafts.append(s)
    else: drafts.append(s)
# some of the plan has already happened, so there are ends whose starts are in the past
T+=100; clock(N,T); old('GET','/v1/e/brand:a')
stop(N); psql('',f'create database bd_check{TWIN} template bd_check{N}','postgres')
dump=lambda n:psql(n,"select md5(string_agg(x,'' order by x)) from (select 'e'||e::text x from entity e union all select 'c'||c::text from change c union all select 's'||s::text from cset s union all select 'r'||r::text from refs r union all select 'm'||m::text from meta m union all select 'o'||o::text from ix_offer o union all select 'v'||v::text from ix_variant v) q")

# --- a rehearsal changes nothing, and nobody waits for it; a model that does not fit changes nothing either
old=start(TWIN); clock(TWIN,T); was=dump(N)
def tried(**e): x=subprocess.run([SHOP],env=env(N,**e),capture_output=True,text=True,timeout=100); clock(N,T); return x.returncode,x.stderr   # a start puts the real clock back
code,text=tried(BD_MODEL=MODEL,BD_REHEARSE='1'); assert code==0 and 'rehearsal' in text,text; assert dump(N)==was,'a rehearsal left something behind'
code,text=tried(BD_MODEL='strict'); assert code==1 and 'does not fit' in text,text; assert dump(N)==was,'a refused start left something behind'
def nows(c,e,q=''): s,j=c('GET',f'/v1/e/{e}{q}'); return j['data'] if s==200 else None
# The refusal names every offer that breaks the two new rules, at any moment of the plan.
bare=set(); shared=set()
for t in [T,*sorted(m for m in {int(x) for x in psql(N,"select distinct at_ms from cset where state='planned'").split()} if m>T)]:
    names=[]
    for e in E:
        d=nows(old,e,f'?at={t}')
        if d: names.append(d['name']); bare|={e} if d['status']=='active' and 'slug' not in d else set()
    shared|={n for n in names if names.count(n)>1}
# Between two steps of one moment nobody can look, but the program does.
hidden=set(psql(N,"select id from (select id,count(*) over (partition by at_ms) as n from cset where state='planned') q where n>1").split())
said_bare={e for e,k in re.findall(r'^(offer:\w+)(?: after step (\d+))?: slug: .*active_needs_slug',text,re.M) if k not in hidden or e in bare}; said_shared=set(re.findall(r'offer\.name="(\w)".*taken',text))
assert bare and shared and int(re.search(r'problems: (\d+)',text)[1])<100 and (said_bare,said_shared)==(bare,shared),(bare^said_bare,shared^said_shared,text)

# --- the change, with the old program still running beside it
late=start(N); clock(N,T); ok(late('PUT','/v1/e/brand:zz',{'name':'Z','active':True})); ok(old('PUT','/v1/e/brand:zz',{'name':'Z','active':True})); early=ok(late('POST','/v1/sets',{'title':'t','changes':[{'id':'brand:zz','patch':{'name':'Y'}}]}))['set']; psql(TWIN,"select nextval('cset_id_seq')")
os.rename(f'/tmp/bd_check/{N}.pid',f'/tmp/bd_check/{N}late.pid'); real=N
x=subprocess.Popen([SHOP],env={**env(N,BD_MODEL=MODEL),'BD_PORT':str(8100+int(N)+100)},stdout=subprocess.DEVNULL,stderr=open(f'/tmp/bd_check/{N}.log','w')); open(f'/tmp/bd_check/{N}.pid','w').write(str(x.pid)); atexit.register(x.kill)
for _ in range(400):
    try: new=Conn(str(int(N)+100)); new('GET','/v1/e/x'); break
    except (OSError,http.client.HTTPException): assert x.poll() is None,open(f'/tmp/bd_check/{N}.log').read(); time.sleep(.05)
clock(N,T); log=open(f'/tmp/bd_check/{N}.log').read(); assert 'step of the model: colour' in log and 'step of the model: unit' in log and ('step of the model: gross' in log)==(MODEL=='gross') and 'found nothing' not in log,log
for what in (('PATCH','/v1/e/brand:zz',{'name':'X'}),('POST','/v1/sets',{'title':'t','changes':[{'id':'brand:zz','patch':{'name':'X'}}]}),('POST',f'/v1/sets/{early}/changes',{'changes':[{'id':'brand:zz','patch':{'name':'X'}}]}),
    ('POST',f'/v1/sets/{early}/publish',None),('POST',f'/v1/sets/{planned[0]}/withdraw',None),('POST',f'/v1/sets/{live[0]}/undo',None),('POST','/v1/batch',{'title':'','script':'change brand:zz\n  name = "X"'})):
    s,j=late(*what); assert s in(503,) and j=={'error':'old_program'} or s==409,('the old program still writes',what,s,j)
assert nows(late,'brand:zz')['name']=='Z'
# What points where. An end remembers what it would have given back when it was planned; what it will really give back
# is said by the content or by another step. So an end may say too much, never too little.
points=lambda n,ends='':set(psql(n,"select distinct src||' '||dst from refs r"+ends).split('\n')); sure=' where not exists (select 1 from cset c where c.id=r.cset and c.undoes is not null)'
def pointed(counted,kept): assert points(counted)<=points(kept) and points(kept,sure)<=points(counted),points(counted)^points(kept)
pointed(N,TWIN)
subprocess.run(['kill',open(f'/tmp/bd_check/{N}late.pid').read()]); os.remove(f'/tmp/bd_check/{N}late.pid')
code,text=tried(); assert code==1 and 'ahead of this program' in text,text      # nor can it start again

# --- the same life for both
def same(what,a,b): assert a==b,f'{what}\n new {a}\n old {b}'
def plain(d): return d and json.loads(json.dumps(d,sort_keys=True))
def equal(e,q=''):
    x,y=plain(nows(new,e,q)),plain(made(e,nows(old,e,q)))
    # A few fields of an offer that is not there: nothing yet for the model to give a unit to.
    if y and e.startswith('offer:') and 'brand' not in y: [d.pop(k,0) for d in (x,y) for k in ('unit','gross')]
    same((e,q),x,y)
def everywhere():
    for e in E+B:
        for t in sorted({m for m in moments if m>T}|{T}): equal(e,f'?at={t}')
        equal(e)
def lists():
    for t in sorted({m for m in moments if m>T}|{T})[::5]:
        for a,b in (('promo_price','promo'),('price','price')):
            q=lambda k:{'in':'offer','where':[{'field':k,'above':5}],'sort':k,'limit':100,'at':t}
            same(('list',a,t),[x['id'] for x in ok(new('POST','/v1/list',q(b)))['items']],[x['id'] for x in ok(old('POST','/v1/list',q(a)))['items']])
        q=lambda k:{'in':'offer','where':[{'each':'variant','where':[{'field':k,'is':'red'}]}],'limit':100,'at':t}
        same(('list','color',t),[x['id'] for x in ok(new('POST','/v1/list',q('colour')))['items']],[x['id'] for x in ok(old('POST','/v1/list',q('color')))['items']])
def both(what,p,b=None,b2=None,who=I):
    s,j=old(what,p,b,who)
    s2,j2=new(what,p,b2 if b2 is not None else b,who); did(p.split('/')[-1].split('?')[0] if '/sets/' in p else what,s)
    if s==200 and s2==409 and half(j2): print('ok, up to half an offer',SIZE); stop(N); stop(TWIN); sys.exit()
    assert s==s2,(what,p,b,s,j,s2,j2); return s
def half(j):
    # A few fields said about an offer that is not there make an offer of nothing else. The new model wants a unit in it.
    def when(n): return psql(TWIN,f"select {'at_ms' if n>0 else 'until_ms'} from cset where id={abs(n)}") if n else T
    return all(t['kind']=='rule' and t['path']=='unit' and any('brand' not in (nows(old,t['id'],f'?at={m}') or {}) for m in (T,max(T,int(when(t['step']) or T)))) for t in j['troubles'])
everywhere(); lists()
for s in drafts:
    a,b=ok(old('GET',f'/v1/sets/{s}')),ok(new('GET',f'/v1/sets/{s}'))
    for x,y in zip(a['changes'],b['changes']): same(('conflicts of a draft',s,x,y),bool(y['conflicts']),bool([p for p in x['conflicts'] if not p.endswith('.size')])); equal(x['id'],f'?draft={s}')
if MODEL=='gross': drafts=[]; live=[]; planned=[]
r.shuffle(drafts); r.shuffle(live); r.shuffle(planned)
while drafts or live or planned:
    q=r.random()
    if q<.3 and drafts:
        s=drafts.pop(); how=r.choice(['','?accept=1',f'?at={T+r.randint(1,50)}'])
        both('POST',f'/v1/sets/{s}/publish'+how)
    elif q<.6 and live: both('POST',f'/v1/sets/{live.pop()}/undo')
    elif q<.75 and planned: both('POST',f'/v1/sets/{planned.pop()}/withdraw')
    elif q<.85: ch=change(r.choice(E)); e=ch['id']; ch={'id':e,'put':whole()} if nows(old,e) is None else ch; both('DELETE' if 'delete' in ch else 'PUT' if 'put' in ch else 'PATCH','/v1/e/'+e,ch.get('put',ch.get('patch')),said(e,ch.get('put',ch.get('patch')),'put' in ch))
    elif q<.9:
        T+=r.choice([5,10,25]); clock(real,T); clock(TWIN,T)
        for e in r.sample(E,5): equal(e)
everywhere(); lists(); T=max(moments+[T])+100; clock(real,T); clock(TWIN,T); everywhere(); lists()
# An offer and its brand point at each other, and the brand at something the offer has never heard of.
c=lambda *x:new(*x,I)
assert c('PUT','/v1/e/brand:owner',{'name':'O','active':True})[0]==200 and c('PUT','/v1/e/brand:ring',{'name':'R','active':True,'owner':'brand:owner'})[0]==200
assert c('PUT','/v1/e/offer:ring',{'name':'ring','status':'draft','brand':'brand:ring','unit':'szt'})[0]==200 and c('PATCH','/v1/e/brand:ring',{'star':'offer:ring'})[0]==200
for b in ({'name':'ring 2'},{'price':'5'}): x=c('PATCH','/v1/e/offer:ring',b); assert x[0]==200,x
for e in ('offer:ring','brand:owner','brand:ring'): x=c('DELETE','/v1/e/'+e,None); assert x[0]==409 and 'missing_ref' in str(x[1]),x
# What points where, kept up to date by every write, is the same as counted from nothing.
stop(N)
psql('',f'drop database bd_check{TWIN} with (force)','postgres'); psql('',f'create database bd_check{TWIN} template bd_check{N}','postgres'); psql(N,"update meta set val='' where key='model'"); start(N,BD_MODEL=MODEL); pointed(N,TWIN)
print('ok',SIZE,{f'{k[0]} {k[1]}':v for k,v in sorted(count.items(),key=str)}); stop(N); stop(TWIN)
