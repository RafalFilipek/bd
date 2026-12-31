"""Random stories over HTTP against an independent, naive description of what should happen.
The description keeps whole documents and walks the whole plan from the start every time."""
import random,sys,copy,json,subprocess,multiprocessing as mp
from decimal import Decimal
from flow import C,N
def sql(q): subprocess.run(['psql','-q','bd_check'+N,'-c',q],check=True,capture_output=True)
NOROW='norow'
def get(d,p):
    if p==(): return copy.deepcopy(d)
    d=d or {}
    if len(p)==1: return copy.deepcopy(d.get(p[0]))
    row=d.get('variants',{}).get(p[1])
    if row is None: return NOROW
    return copy.deepcopy(row) if len(p)==2 else row.get(p[2])
def put(d,p,v):
    if p==(): return copy.deepcopy(v)
    d=copy.deepcopy(d) or {}
    if len(p)==1:
        if v is None: d.pop(p[0],None)
        else: d[p[0]]=copy.deepcopy(v)
    else:
        rows=d.setdefault('variants',{})
        if len(p)==2:
            if v is None or v==NOROW: rows.pop(p[1],None)
            else: rows[p[1]]=copy.deepcopy(v)
        else:
            r=rows.setdefault(p[1],{})
            if v is None: r.pop(p[2],None)
            else: r[p[2]]=v
        if not rows: d.pop('variants')
    return d or None
def was_of(d,ops): return [get(d,p) for p,_ in ops]
def do(d,ops):
    for p,v in ops: d=put(d,p,v)
    return d
def undo_ops(ops,was):
    out=[]
    for (p,_),w in zip(ops,was):
        if w==NOROW: q=(p[:2],None); 
        else: q=(p,w)
        if q not in out: out.append(q)
    return out
def valid(docs):
    slugs=[d['slug'] for d in docs.values() if d and 'slug' in d]
    if len(set(slugs))!=len(slugs): return False
    for e,d in docs.items():
        if d is None: continue
        if e.startswith('brand'):
            if 'name' not in d: return False
            continue
        if 'name' not in d or 'status' not in d: return False
        if 'price' in d and 'promo_price' in d and Decimal(d['promo_price'])>Decimal(d['price']): return False
        b=d.get('brand'); bd=docs.get(b) if b else None
        if b and bd is None: return False
        if d['status']=='active' and (not b or bd.get('active') is not True): return False
        skus=[r.get('sku') for r in d.get('variants',{}).values()]
        if None in skus or len(set(skus))!=len(skus): return False
    return True
def need(a,b):
    """How many people must agree to a change of one entity from a to b: two when a price moves by a fifth or more."""
    x=(a or {}).get('price'); y=(b or {}).get('price')
    if x is None or x==y: return 0
    if y is None: return 1
    x,y=Decimal(x),Decimal(y); return 0 if x==y else 2 if abs(x-y)*5>=x else 1
class Step:
    def __init__(s,id,at,changes,was=None,of=None,agreed=10**6): s.id,s.at,s.changes,s.was,s.of,s.agreed=id,at,changes,was,of,agreed; s.undo=s.mark=None
class World:
    def __init__(s): s.docs={}; s.plan=[]; s.sets={}; s.now=1000
    def copy(s): return copy.deepcopy(s)
def take(docs,st,accept,by):
    ok=True
    if isinstance(st.of,int) and st.of in by:
        src=by[st.of]; st.changes=src.undo; 
        if st.was is None: st.was=src.mark
    now={e:was_of(docs.get(e),ops) for e,ops in st.changes.items()}
    if now!=st.was:
        if accept: st.was=now
        else: ok=False
    for e,ops in st.changes.items():
        b=do(docs.get(e),ops)
        if st.of is None and need(docs.get(e),b)>st.agreed: ok=False; st.short=True
        docs[e]=b
    st.undo={e:undo_ops(ops,now[e]) for e,ops in st.changes.items()}
    st.mark={e:was_of(docs.get(e),st.undo[e]) for e in st.changes}
    return ok
def walk(w,accept,until=None):
    docs=copy.deepcopy(w.docs); by=dict(w.sets); ok=valid(docs)
    for st in w.plan:
        if until is not None and st.at>until: break
        s2=st if accept or until is None else copy.deepcopy(st)
        keep=s2.was
        good=take(docs,s2,accept or until is not None,by)
        if not accept: s2.was=keep if st.of is None else keep
        by[st.id]=s2
        if until is None: ok=ok and good and valid(docs)
    return ok,docs
def catch(w):
    while w.plan and w.plan[0].at<=w.now:
        st=w.plan.pop(0); take(w.docs,st,True,w.sets); w.sets[st.id]=st
def order(w): w.plan.sort(key=lambda s:s.at)
V=lambda r,xs:r.choice(xs)
def ask(r,docs,e):
    """A random change: (json request, ops)."""
    d=docs.get(e)
    if e.startswith('brand'):
        k=r.random()
        if k<.5: v=r.random()<.6; return ('patch',{'active':v}),[(('active',),v)]
        if k<.7: return ('delete',None),[((),None)]
        v=r.random()<.7; return ('put',{'name':'B','active':v}),[((),{'name':'B','active':v})]
    k=r.random()
    if k<.12 or d is None and k<.8:
        x={'name':r.choice('xyz'),'status':r.choice(['active','draft']),'brand':r.choice(['brand:a','brand:b']),'price':str(r.randint(3,9))}
        if r.random()<.5: x['promo_price']=str(r.randint(1,6))
        if r.random()<.5: x['slug']=r.choice('uw')
        rows={v:{'sku':r.choice('pqs')} for v in ('v1','v2') if r.random()<.6}
        o=dict(x)
        if rows:
            x['variants']=[{'id':v,**f} for v,f in rows.items()]
            o['variants']={v:{**f,'$pos':i+1} for i,(v,f) in enumerate(rows.items())}
        return ('put',x),[((),o)]
    if k<.17: return ('delete',None),[((),None)]
    ops=[];b={}
    for f in r.sample(['name','status','brand','price','promo_price','variants','slug'],r.choice([1,1,2,3])):
        if f=='variants':
            rows=[];have=(d or {}).get('variants',{});last=max([x['$pos'] for x in have.values()],default=0)
            for v in sorted(r.sample(['v1','v2','v3'],r.choice([1,1,2]))):
                if r.random()<.3: rows.append({'id':v,'$gone':True}); ops.append((('variants',v),None)); continue
                row={}
                if r.random()<.7: row['sku']=r.choice('pqst')
                if r.random()<.5 or not row: row['color']=r.choice(['red','blue'])
                rows.append({'id':v,**row}); 
                if v not in have: last+=1; ops.append((('variants',v,'$pos'),last))
                ops+=[(('variants',v,a),x) for a,x in row.items()]
            b[f]=rows
        else:
            v={'name':r.choice('xyz'),'status':r.choice(['active','draft']),'brand':r.choice(['brand:a','brand:b',None]),'price':str(r.randint(3,9)),'promo_price':r.choice([None,str(r.randint(1,6))]),'slug':r.choice(['u','w','u','w',None])}[f]
            b[f]=v; ops.append(((f,),v))
    return ('patch',b),ops
def asked(r,docs):
    """A random list question and its answer, worked out from whole documents."""
    q={'in':'offer','limit':r.choice([1,2,20])}; tests=[]; w=[]
    if r.random()<.4: v=r.choice(['active','draft']); w.append({'field':'status','is':v}); tests.append(lambda d:d.get('status')==v)
    if r.random()<.4: n=r.randint(3,8); w.append({'field':'price','at_least':n}); tests.append(lambda d:'price' in d and Decimal(d['price'])>=n)
    if r.random()<.2: w.append({'field':'promo_price','empty':True}); tests.append(lambda d:'promo_price' not in d)
    if r.random()<.2: b=r.choice(['brand:a','brand:b']); w.append({'field':'brand','not':b}); tests.append(lambda d:d.get('brand')!=b)
    if r.random()<.4:
        s,col=r.choice('pqst'),r.choice(['red','blue',None]); inner=[{'field':'sku','is':s}]+([{'field':'color','is':col}] if col else [])
        w.append({'each':'variant','where':inner}); tests.append(lambda d:any(v.get('sku')==s and (col is None or v.get('color')==col) for v in d.get('variants',{}).values()))
    if r.random()<.2: x=r.choice('xyz'); q['search']=x.upper(); tests.append(lambda d:x in d.get('name',''))
    if w: q['where']=w
    hit=[(e,d) for e,d in docs.items() if e.startswith('offer') and d and all(f(d) for f in tests)]; hit.sort()
    k=r.choice(['price','name','promo_price',None]); desc=r.random()<.5
    if k: q['sort']=k
    if desc: q['desc']=True
    num=(lambda v:Decimal(v)) if k in('price','promo_price') else (lambda v:v)
    if k: have=sorted([(num(d[k]),e) for e,d in hit if k in d],reverse=desc); hit=[e for _,e in have]+sorted([e for e,d in hit if k not in d],reverse=desc)
    else: hit=sorted([e for e,_ in hit],reverse=desc)
    return q,hit
def shape(d):
    if d is None: return None
    d=json.loads(json.dumps(d))
    if isinstance(d.get('variants'),dict): d['variants']=[{'id':k,**{a:b for a,b in v.items() if a!='$pos'}} for k,v in sorted(d['variants'].items(),key=lambda kv:(kv[1].get('$pos',0),kv[0]))]
    return d
E=['offer:1','offer:2','brand:a','brand:b']
def was_multi(docs,ch): return {e:was_of(docs.get(e),o) for e,o in ch.items()}
def story(seed,n,c,setclock,pre):
    r=random.Random(seed); w=World(); setclock(w.now); log=[]; stat={'ok':0,'no':0}
    drafts={}
    names={e:e for e in E}; back={v:k for k,v in names.items()}
    ren=lambda x:json.loads(json.dumps(x).replace('"brand:a"',f'"{names["brand:a"]}"').replace('"brand:b"',f'"{names["brand:b"]}"'))
    def http(m,p,b=None,who='import'):
        s,j=c(m,p,None if b is None else ren(b),who=who); log.append((m,p,b,s,j)); return s,j
    def expect(code,want,what):
        got=code==200; stat['ok' if want else 'no']+=1
        assert got==want,(seed,what,'expected',want,'got',code)
    def commit(sid,ch,was,at,until,accept,of=None,agreed=10**6):
        """Returns the next world when allowed."""
        x=w.copy(); st=Step(sid,at,copy.deepcopy(ch),copy.deepcopy(was),of,agreed); good=True
        if at<=x.now:
            good=take(x.docs,st,accept,x.sets); x.sets[sid]=st
        else: x.plan.append(st)
        if until: x.plan.append(Step(('end',sid),until,{},None,of=sid))
        order(x); ok,_=walk(x,accept); return x,good and ok
    for i in range(n):
        k=r.random(); catch(w)
        if k<.12:                                       # the clock, often exactly on a tick
            ts=[s.at for s in w.plan if s.at>w.now]; w.now=r.choice(ts+[w.now+5]) if ts else w.now+5; setclock(w.now); log.append(('clock',w.now)); catch(w)
        elif k<.5:                                      # one change at once
            e=r.choice(E); (kind,b),ops=ask(r,w.docs,e); acc=r.random()<.25
            if ops==[((),None)] and w.docs.get(e) is None: continue
            me=r.choice(['import','import','anna']); x,ok=commit(('t',i),{e:ops},was_multi(w.docs,{e:ops}),w.now,None,acc,agreed=0 if me=='anna' else 10**6)
            s,j=http({'patch':'PATCH','put':'PUT','delete':'DELETE'}[kind],f'/v1/e/{names[e]}'+('?accept=1' if acc else ''),b,who=me)
            expect(s,ok,(kind,e,b,j))
            if ok: x.sets[j['set']]=x.sets.pop(('t',i)); x.sets[j['set']].id=j['set']; w=x
        elif k<.66:                                     # a draft over one or two entities
            es=r.sample(E,r.choice([1,2])); ch={};body=[]
            for e in es:
                (kind,b),ops=ask(r,w.docs,e); ch[e]=ops; body.append({'id':names[e],**({'delete':True} if kind=='delete' else {kind:b})})
            s,j=http('POST','/v1/sets',{'title':'x','changes':body},who='anna'); assert s==200,(j,seed)
            n_ok=r.choice([0,1,1,2,2,2]); drafts[j['set']]=(ch,was_multi(w.docs,ch),n_ok); assert http('POST',f"/v1/sets/{j['set']}/approve",who='anna')[0]==422,(seed,'autor zatwierdzil sam siebie'); [http('POST',f"/v1/sets/{j['set']}/approve",who=p) for p in ['ola','jan'][:n_ok]]
        elif k<.70 and drafts:                          # more in a draft: whoever agreed before has to agree again
            sid=r.choice(list(drafts)); ch,was,_=drafts[sid]; free=[e for e in E if e not in ch]
            if not free: continue
            e=r.choice(free); (kind,b),ops=ask(r,w.docs,e)
            s,j=http('POST',f'/v1/sets/{sid}/changes',{'changes':[{'id':names[e],**({'delete':True} if kind=='delete' else {kind:b})}]}); assert s==200,(seed,j)
            n_ok=r.choice([0,0,1,2]); drafts[sid]=({**ch,e:ops},{**was,**was_multi(w.docs,{e:ops})},n_ok); [http('POST',f'/v1/sets/{sid}/approve',who=p) for p in ['ola','jan'][:n_ok]]; stat['dopisane']=stat.get('dopisane',0)+1
        elif k<.85 and drafts:                          # publish: now, later, for a time
            sid=r.choice(list(drafts)); ch,was,n_ok=drafts[sid]; at=w.now if r.random()<.35 else w.now+r.choice([5,10,15]); until=at+r.choice([5,10]) if r.random()<.45 else None; acc=r.random()<.25; dry=r.random()<.15
            x,ok=commit(sid,ch,was,at,until,acc,agreed=n_ok)
            s,j=http('POST',f'/v1/sets/{sid}/publish?at={at}'+(f'&until={until}' if until else '')+('&accept=1' if acc else '')+('&dry_run=1' if dry else ''))
            expect(s,ok,('publish',sid,j))
            if ok and not dry: w=x; drafts.pop(sid)
        elif k<.89 and drafts:        # one attribute of a draft goes its own way
            sid=r.choice(list(drafts)); ch,was,n_ok=drafts[sid]; e=r.choice(list(ch)); tops=[p for p,_ in ch[e] if len(p)==1]
            if len(ch[e])<2 or not tops: continue
            p=r.choice(tops); k2=[i for i,(q,_) in enumerate(ch[e]) if q==p][0]
            s,j=http('POST',f'/v1/sets/{sid}/split',{'title':'y','changes':[{'id':names[e],'places':[p[0]]}]}); assert s==200,(seed,j)
            drafts[j['set']]=({e:[ch[e][k2]]},{e:[was[e][k2]]},n_ok)
            drafts[sid]=({**ch,e:[x for i,x in enumerate(ch[e]) if i!=k2]},{**was,e:[x for i,x in enumerate(was[e]) if i!=k2]},n_ok); stat['split']=stat.get('split',0)+1
        elif k<.93 and any(isinstance(s.id,int) for s in w.plan):
            sid=r.choice([s.id for s in w.plan if isinstance(s.id,int)]); x=w.copy(); st=[s for s in x.plan if s.id==sid][0]
            x.plan=[s for s in x.plan if s.id!=sid and s.of!=sid]; ok,_=walk(x,False)
            s,j=http('POST',f'/v1/sets/{sid}/withdraw'); expect(s,ok,('withdraw',sid,j))
            if ok: w=x; drafts[sid]=(st.changes,st.was,0)
        else:                                           # undo something published
            live=[i for i in w.sets if isinstance(i,int)]
            if not live: continue
            sid=r.choice(live[-6:]); src=w.sets[sid]; acc=r.random()<.3
            keep=w; w=w.copy(); w.plan=[s for s in w.plan if s.of!=sid]
            x,ok=commit(('t',i),src.undo,src.mark,w.now,None,acc,of='undo'); w=keep
            s,j=http('POST',f'/v1/sets/{sid}/undo'+('?accept=1' if acc else '')); expect(s,ok,('undo',sid,j))
            if ok: x.sets[j['set']]=x.sets.pop(('t',i)); x.sets[j['set']].id=j['set']; w=x
        for t in [w.now]+r.sample(sorted({s.at for s in w.plan}|{w.now+1}),k=min(2,len({s.at for s in w.plan}|{w.now+1}))):
            _,docs=walk(w,False,until=t); q,want=asked(r,docs); got=[]; stat['lists']=stat.get('lists',0)+1
            if t!=w.now: q['at']=t
            while True:
                s,j=c('POST','/v1/list',q); assert s==200,(seed,q,j); got+=[x['id'] for x in j['items']]
                if 'next' not in j: break
                q['after']=j['next']
            if got!=want: raise AssertionError((seed,'step',i,'list',q,'got',got,'want',want,log[-6:]))
        for t in [w.now]+sorted({s.at for s in w.plan})[:3]+[10**9]:
            _,docs=walk(w,False,until=t); assert t>w.now or docs==w.docs
            for e in E:
                s,j=c('GET',f'/v1/e/{names[e]}'+('' if t==w.now else f'?at={t}')); got=j.get('data') if s==200 else None
                want=shape(docs.get(e)); want=ren(want) if want else None
                if got!=want: raise AssertionError((seed,'step',i,'time',t,e,'got',got,'want',want,log[-6:]))
    return stat
if __name__=='__main__':
    a,b,n=map(int,sys.argv[1:4]); c=C()
    sql("create table if not exists test_clock(at bigint); delete from test_clock; insert into test_clock values(1000); create or replace function now_ms() returns bigint language sql volatile as 'select at from test_clock'")
    import atexit
    p=subprocess.Popen(['psql','-q','bd_check'+N],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def setclock(t): p.stdin.write(f"update test_clock set at={t};\n\\echo ok\n"); p.stdin.flush(); p.stdout.readline()
    tot={'ok':0,'no':0};bad=0
    for s in range(a,b):
        # Stories share the database: what an earlier one left on the plan must not fall due in this one's time.
        sql("truncate entity,cset,change,approval,refs,outbox,ix_offer,ix_variant,ix_variant_price,ix_brand")
        try:
            r=story(s,n,c,setclock,''); tot={k:tot.get(k,0)+r.get(k,0) for k in {**tot,**r}}
        except AssertionError as e:
            bad+=1; print('FAIL',str(e)[:1500],flush=True)
            if bad>=int(sys.argv[4] if len(sys.argv)>4 else 2): break
    print('stories',b-a,'accepted',tot['ok'],'refused',tot['no'],'failed',bad,tot)
    sys.exit(bool(bad))
