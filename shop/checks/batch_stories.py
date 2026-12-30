"""Random scripts against an independent evaluation in Python (exact fractions). batch_stories.py FROM TO"""
import random,sys,copy,json
from fractions import Fraction as F
from flow import C,N,now
from stories import sql
A,B=int(sys.argv[1]),int(sys.argv[2]); I=dict(who='import')
class No(Exception): pass
def num(v):
    try: return F(v) if isinstance(v,str) and v.replace('.','',1).replace('-','',1).isdigit() else (_ for _ in()).throw(No())
    except ValueError: raise No()
def rnd(x,n): q=10**n; y=abs(x)*q; k=(2*y.numerator+y.denominator)//(2*y.denominator); return F(k if x>=0 else -k,q)
same=lambda a,b: a==b or (isinstance(a,str) and isinstance(b,str) and tryn(a) is not None and tryn(a)==tryn(b))
def tryn(v):
    try: return num(v)
    except No: return None
# expressions: (text, function(here, top, others) -> value as text; None for null)
def path(r):
    x=r.random()
    if x<.45: return 'HERE',lambda f,h,t,o:h.get(f)
    if x<.7: return '$.price',lambda f,h,t,o:t.get('price')
    if x<.85: return '@offer:0.price',lambda f,h,t,o:o['offer:0'].get('price')
    return '@offer:1.variants["v0"].prices["m0"].amount',lambda f,h,t,o:next((p['amount'] for v in o['offer:1'].get('variants',[]) if v['id']=='v0' for p in v.get('prices',[]) if p['id']=='m0'),None)
def expr(r,field,d=0):
    """number-valued: text, precedence, function -> Fraction"""
    x=r.random()
    if d>2 or x<.35:
        if r.random()<.4: v=r.choice(['3','0.5','12.34','100','7.005']); return v,3,lambda *a:F(v)
        t,g=path(r); t=field if t=='HERE' else t
        def f(h,top,o):
            v=g(field,h,top,o)
            if v is None: raise No()
            return num(v)
        return t,3,f
    if x<.5:
        a,p,f=expr(r,field,d+1); q=r.choice([15,10,7.5]); s=r.choice('+-'); return f"{a} {s} {q}%",1,lambda *z:f(*z)*(1+(F(str(q))/100)*(1 if s=='+' else -1))
    if x<.62:
        a,_,f=expr(r,field,d+1); n=r.randrange(3); return f"round({a}, {n})",3,lambda *z:rnd(f(*z),n)
    if x<.72:
        a,_,f=expr(r,field,d+1); b,_,g=expr(r,field,d+1); w=r.choice(['min','max']); return f"{w}({a}, {b})",3,lambda *z:(min if w=='min' else max)(f(*z),g(*z))
    a,p,f=expr(r,field,d+1); b,q,g=expr(r,field,d+1); s=r.choice('+-*')
    lv=1 if s in '+-' else 2
    if p<lv: a=f'({a})'
    if q<=lv: b=f'({b})'
    return f'{a} {s} {b}',lv,lambda *z:{'+':lambda u,v:u+v,'-':lambda u,v:u-v,'*':lambda u,v:u*v}[s](f(*z),g(*z))
def rhs(r,field):
    if r.random()<.12: v=r.choice(['5','8.80']); return f'"{v}"',lambda *z:v,False
    if r.random()<.1: 
        def f(h,t,o):
            if t.get('price') is None: raise No()
            return t['price']
        return '$.price',f,False
    t,_,f=expr(r,field)
    while t.replace('.','').isdigit() or t[-1] in '"' or t in(field,'$.price','@offer:0.price','@offer:1.variants["v0"].prices["m0"].amount'): t,_,f=expr(r,field)
    outer=t.startswith('round(') and closes(t)
    return t,f,not outer
def closes(t):
    d=0
    for i,c in enumerate(t):
        d+=(c=='(')-(c==')')
        if d==0 and c==')': return i==len(t)-1
def show(x,two):
    if isinstance(x,str): return x
    return rnd(x,2) if two else x
def cond(r,fields):
    f,vals=r.choice(fields); k=r.random()
    if vals=='num':
        h=r.choice(['below','at_most','above','at_least','is','not']); v=r.choice(['10','50.5','75'])
        fn=lambda d:({'below':lambda a,b:a<b,'at_most':lambda a,b:a<=b,'above':lambda a,b:a>b,'at_least':lambda a,b:a>=b,'is':lambda a,b:a==b,'not':lambda a,b:a!=b}[h](num(d[f]),F(v)) if f in d else h=='not')
        return f'{f} {h} {v}',fn
    if k<.4: v=r.choice(vals); return f'{f} is "{v}"',lambda d:d.get(f)==v
    if k<.6: v=r.choice(vals); return f'{f} not "{v}"',lambda d:d.get(f)!=v
    if k<.8: vs=r.sample(vals,min(2,len(vals))); return f'{f} in [{", ".join(json.dumps(v) for v in vs)}]',lambda d:d.get(f) in vs
    return (f'{f} is null',lambda d:f not in d) if k<.9 else (f'{f} not null',lambda d:f in d)
def conds(r,fields):
    cs=[cond(r,fields) for _ in range(r.randint(1,2))]; return ', '.join(c[0] for c in cs),lambda d:all(c[1](d) for c in cs)
VF=[('color',['red','blue']),('sku',['s0','s1','s2'])]; PF=[('amount','num'),('promo','num')]; OF=[('price','num'),('brand',['brand:a','brand:b']),('status',['draft']),('promo_price','num')]
def rows(r,name,fields,ids):
    x=r.random()
    if x<.4: return f'{name}[*]',lambda d:True,None
    if x<.6: i=r.choice(ids); return f'{name}["{i}"]',lambda d:d['id']==i,i
    t,f=conds(r,fields); return f'{name}[{t}]',f,None
def line(r):
    """-> text, function(new doc, old doc, others, places) """
    x=r.random()
    if x<.3:
        f=r.choice(['price','promo_price','name'])
        if f=='name': return 'name = "N%d"'%r.randrange(3),None,lambda n,d,o,pl:setv(n,'name',(lambda t: 'N'+t)(L[0]),pl,'name')
        t,g,two=rhs(r,f); return f'{f} = {t}',None,lambda n,d,o,pl:setv(n,f,show(g(d,d,o),two),pl,f)
    vt,vf,vi=rows(r,'variants',VF,['v0','v1','v2'])
    if x<.4:
        def rm(n,d,o,pl):
            hit=[v['id'] for v in d.get('variants',[]) if vf(v)]
            if vi and not hit: raise No()
            for i in hit: put(pl,('variants',i)); n['variants']=[v for v in n.get('variants',[]) if v['id']!=i]
        return f'{vt} = null',None,rm
    if x<.5:
        c=r.choice(['"red"','null','"blue"'])
        def col(n,d,o,pl):
            hit=[v for v in d.get('variants',[]) if vf(v)]
            if vi and not hit: raise No()
            for v in hit:
                w=json.loads(c)
                if v.get('color')==w: continue
                put(pl,('variants',v['id'],'color')); m=next((z for z in n.get('variants',[]) if z['id']==v['id']),{}); m.pop('color',None)
                if w: m['color']=w
        return f'{vt}.color = {c}',None,col
    pt,pf,pi=rows(r,'prices',PF,['m0','m1']); f=r.choice(['amount','promo']); t,g,two=rhs(r,f)
    def pr(n,d,o,pl):
        hit=[v for v in d.get('variants',[]) if vf(v)]
        if vi and not hit: raise No()
        for v in hit:
            hp=[p for p in v.get('prices',[]) if pf(p)]
            if pi and not hp: raise No()
            for p in hp:
                w=show(g(p,d,o),two)
                if w is not None and f in p and num(p[f])==(num(w) if isinstance(w,str) else w): continue
                put(pl,('variants',v['id'],'prices',p['id'],f))
                for v2 in n.get('variants',[]):
                    if v2['id']==v['id']:
                        for p2 in v2['prices']:
                            if p2['id']==p['id']: p2[f]=w
    return f'{vt}.{pt}.{f} = {t}',None,pr
class Twice(Exception): pass
def put(pl,p):
    for q in pl:
        if q[:len(p)]==p or p[:len(q)]==q: raise Twice()
    pl.append(p)
def setv(n,f,w,pl,k):
    if f in n and pl.get0(f) is not None: pass
L=['']
def norm(x):
    if isinstance(x,dict): return {k:norm(v) for k,v in x.items() if norm(v) not in({},[],None)}
    if isinstance(x,list): return [norm(v) for v in x]
    if isinstance(x,F): return ('n',x)
    v=tryn(x) if isinstance(x,str) else None
    return ('n',v) if v is not None else x
def doc(r):
    p=lambda:str(r.choice([5,9.99,10,50.5,75,120,33.33]))
    d={'name':'N','status':'draft','brand':r.choice(['brand:a','brand:b'])}
    if r.random()<.85: d['price']=p()
    if r.random()<.3 and 'price' in d: d['promo_price']='1'
    vs=[]
    for i in range(r.randrange(4)):
        v={'id':f'v{i}','sku':f's{i}'}
        if r.random()<.8: v['color']=r.choice(['red','blue'])
        v['prices']=[dict(id=f'm{k}',amount=p(),**({'promo':'2'} if r.random()<.4 else {})) for k in range(r.randint(1,3))]
        vs.append(v)
    if vs: d['variants']=vs
    return d
def rule_ok(d):
    try:
        if 'promo_price' in d and 'price' in d and num2(d['promo_price'])>num2(d['price']): return False
        for v in d.get('variants',[]):
            for p in v['prices']:
                if 'amount' not in p: return False
                if 'promo' in p and num2(p['promo'])>num2(p['amount']): return False
        return True
    except No: return False
num2=lambda v:v if isinstance(v,F) else num(v)
def story(n):
    r=random.Random(n); c=C(); sql('truncate entity,cset,change,refs,approval,outbox,ix_offer,ix_variant,ix_variant_price,ix_brand cascade')
    for b in 'ab': assert c('PUT','/v1/e/brand:'+b,{'name':b,'active':True},**I)[0]==200
    docs={f'offer:{i}':doc(r) for i in range(4)}
    for k,d in docs.items(): x=c('PUT','/v1/e/'+k,d,**I); assert x[0]==200,x
    res=[]
    for step in range(12):
        text=[]; jobs=[]; made=set()
        for _ in range(r.randint(1,3)):
            ls=[]
            for _ in range(r.randint(1,2)):
                while True:
                    t,_,f=line(r)
                    if not t.startswith(('name','price =','promo_price')): break
                    if t.startswith('name'):
                        w=t.split('"')[1]
                        def f(n,d,o,pl,w=w):
                            if d.get('name')!=w: put(pl,('name',)); n['name']=w
                        break
                    k=t.split(' = ')[0]; tx,g,two=rhs(r,k); t=f'{k} = {tx}'
                    def f(n,d,o,pl,k=k,g=g,two=two):
                        w=show(g(d,d,o),two)
                        if k in d and num(d[k])==(num(w) if isinstance(w,str) else w): return
                        put(pl,(k,)); n[k]=w
                    break
                ls.append((t,f))
            x=r.random()
            if x<.7:
                ct,cf=conds(r,OF); head=f'in offer where {ct}'; 
                if r.random()<.3:
                    it,if_=conds(r,VF); head+=f', some variant({it})'; cf0=cf; cf=lambda d,cf0=cf0,if_=if_:cf0(d) and any(if_(v) for v in d.get('variants',[]))
                who=lambda docs,cf=cf:[k for k in sorted(docs) if cf(docs[k])]
            else: i=f'offer:{r.randrange(4)}'; head='change '+i; who=lambda docs,i=i:[i]
            text+=[head]+['  '+t for t,_ in ls]; jobs.append((who,ls))
        script='\n'.join(text); new=copy.deepcopy(docs); why='ok'
        try:
            pl={k:[] for k in docs}; order=[]
            for who,ls in jobs:
                for k in who(docs):
                    for _,f in ls: f(new[k],docs[k],docs,pl[k])
            if not any(pl.values()): why='nothing'
        except No: why='invalid'
        except Twice: why='twice'
        # a mistake and a clash can both be there: either answer is right
        if why=='ok' and not all(rule_ok(d) for d in new.values()): why='rule'
        s,j=c('POST','/v1/batch?publish=1',{'title':'t','script':script},**I)
        want={'ok':200,'nothing':422,'invalid':422,'twice':422,'rule':409}[why]
        if s!=want: return [f'{n}/{step} {why} oczekiwane {want} jest {s} {json.dumps(j)[:400]}\n{script}\n'+json.dumps(docs)]
        if why=='ok': docs=json.loads(json.dumps(new,default=lambda x:str(dec(x))))
        for k in docs:
            got=c('GET','/v1/e/'+k)[1]['data']
            if norm(got)!=norm(docs[k]): return [f'{n}/{step} {why} {k} rozna tresc\n{script}\njest  {got}\nma byc {docs[k]}\nbylo {docs}']
        res.append(why)
    return res
from decimal import Decimal,getcontext; getcontext().prec=60
dec=lambda x:format(Decimal(x.numerator)/Decimal(x.denominator),'f')
if __name__=='__main__':
    cnt={}; bad=0
    for n in range(A,B):
        for x in story(n):
            if x in('ok','nothing','invalid','twice','rule'): cnt[x]=cnt.get(x,0)+1
            else:
                bad+=1; print(x)
        if bad>2: break
    print(A,B,cnt,'roznic',bad)
    sys.exit(bool(bad))
