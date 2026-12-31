"""The 13 findings of issue 13 and four later ones, one by one, on the new model. Everything goes through HTTP."""
import subprocess,http.client
from flow import *
I=dict(who='import')
def sql(q): return subprocess.run(['psql','-qAt','bd_check'+N,'-c',q],check=True,capture_output=True,text=True).stdout.strip()
def ok(r): assert r[0]==200,r; return r[1]
def eq(a,b,what): assert a==b,(what,'jest',a,'ma byc',b)
def new(ch,who='import',approve=()):
    s=ok(c('POST','/v1/sets',{'title':'x','changes':[{'id':e,'patch':p} for e,p in ch.items()]},who=who))['set']
    for w in approve: ok(c('POST',f'/v1/sets/{s}/approve',who=w))
    return s
def go(s,q='',who='import'): return c('POST',f'/v1/sets/{s}/publish{q}',who=who)
def at(e,t): r=c('GET',f'/v1/e/{e}?at={t}'); return r[1].get('data') if r[0]==200 else None
def offer(i,**k): ok(c('PUT',f'/v1/e/offer:{i}',{'name':'A','status':'draft','price':'100',**k},**I)); return f'offer:{i}'
n=[0]
def fresh(**k): n[0]+=1; return offer(f'b{n[0]}',**k)
def bd01():
    a,b=fresh(slug='a1'),fresh(slug='b1'); x=fresh(slug='zajety')
    r=go(new({a:{'name':'Nowa'},b:{'slug':'zajety'}})); eq(r[0],409,'druga czesc koliduje'); eq(c('GET',f'/v1/e/{a}')[1]['data']['name'],'A','pierwsza czesc tez nie weszla')
    T=now()+600; ok(go(new({a:{'slug':'b1'},b:{'slug':'a1'}}),f'?at={T}')); eq((at(a,T-1)['slug'],at(b,T-1)['slug'],at(a,T)['slug'],at(b,T)['slug']),('a1','b1','b1','a1'),'zamiana naraz'); time.sleep(.7)
    eq((c('GET',f'/v1/e/{a}')[1]['data']['slug'],c('GET',f'/v1/e/{b}')[1]['data']['slug']),('b1','a1'),'po zegarze')
def bd02():
    b,x=fresh(slug='b2'),fresh(slug='c2'); T=now()+500; ok(go(new({b:{'slug':'summer'}}),f'?at={T}&until={T+100000}'))
    eq(c('PATCH',f'/v1/e/{x}',{'slug':'summer'},**I)[0],409,'adres obiecany komus innemu'); time.sleep(.6)
    eq(c('GET',f'/v1/e/{b}')[1]['data']['slug'],'summer','nakladka weszla'); eq(c('PATCH',f'/v1/e/{x}',{'name':'Inna'},**I)[0],200,'reszta dziala dalej')
def bd03():
    e=fresh(); T=now()+60000; ok(go(new({e:{'price':'150'}}),f'?at={T}'))
    s=new({e:{'price':'90'}},'anna',['ola']); r=go(s,f'?at={T+1000}&accept=1','anna'); eq((r[0],r[1].get('needed')),(403,2),'150 na 90 to 40%, jedna zgoda nie wystarcza')
    ok(c('POST',f'/v1/sets/{s}/approve',who='jan')); ok(go(s,f'?at={T+1000}&accept=1','anna'))
    e=fresh(); s=new({e:{'price':'90'}},'anna',['ola']); ok(go(s,f'?at={T+1000}','anna'))
    r=go(new({e:{'price':'150'}}),f'?at={T}&accept=1'); eq((r[0],[t['kind'] for t in r[1]['troubles']]),(409,['approval']),'wczesniejszy plan nie moze po cichu powiekszyc obnizki')
def bd04():
    es=[fresh(price=p,name='Lista04') for p in ('100','200','300')]; T=now()+60000
    ok(go(new(dict(zip(es,({'price':'300'},{'price':'50'},{'price':'100'})))),f'?at={T}'))
    L=lambda **k:[x['id'] for x in ok(c('POST','/v1/list',{'in':'offer','search':'Lista04','sort':'price',**k}))['items']]
    eq(L(limit=2,at=T),es[1:],'dwie najtansze jutro'); eq(L(limit=2),es[:2],'dwie najtansze dzis'); eq(L(at=T,where=[{'field':'price','below':60}]),[es[1]],'filtr na jutro')
    r=ok(c('POST','/v1/list',{'in':'offer','search':'Lista04','sort':'price','at':T,'limit':2})); eq([x['id'] for x in ok(c('POST','/v1/list',{'in':'offer','search':'Lista04','sort':'price','at':T,'limit':2,'after':r['next']}))['items']],[es[0]],'kolejna strona')
def bd05():
    e=fresh(); T=now()+700; ok(go(new({e:{'price':'80'}}),f'?until={T}'))
    ok(c('PATCH',f'/v1/e/{e}',{'name':'Inna nazwa'},**I)); eq((at(e,T)['price'],at(e,T)['name']),('100','Inna nazwa'),'po promocji stara cena i nowa nazwa')
    r=c('PUT',f'/v1/e/{e}',{'name':'X','status':'draft','price':'85'},**I); eq((r[0],r[1]['troubles'][0]['kind']),(409,'conflict'),'inna cena w trakcie promocji to pytanie, nie zgadywanie')
    ok(c('PUT',f'/v1/e/{e}',{'name':'X','status':'draft','price':'80'},**I)); eq(at(e,T)['price'],'100','ta sama cena niczego nie zmienia')
def bd06():
    e=fresh(); v=c('GET',f'/v1/e/{e}')[1]['version']; T=now()+300; ok(go(new({e:{'name':'Z planu'}}),f'?at={T}')); time.sleep(.4)
    v2=c('GET',f'/v1/e/{e}')[1]['version']; assert v2>v,'zmiana z planu zmienia wersje'
    eq(match('PATCH',e,{'name':'Q'},str(v))[0],412,'stara wersja'); eq(match('PATCH',e,{'name':'Q'},str(v2))[0],200,'biezaca wersja')
def match(m,e,b,v):
    h=http.client.HTTPConnection('127.0.0.1',8100+int(N)); h.request(m,f'/v1/e/{e}',json.dumps(b),{'X-Author':'import','If-Match':v}); r=h.getresponse(); return r.status,json.loads(r.read())
STATE="select md5(string_agg(t,'|' order by t)) from (select e::text t from entity e union all select e::text from cset e union all select e::text from change e union all select e::text from refs e union all select e::text from outbox e union all select e::text from ix_offer e union all select e::text from ix_variant e union all select e::text from approval e) x"
def bd07():
    e=fresh(); s=new({e:{'name':'Proba','slug':'proba'}}); a=sql(STATE)
    eq(go(s,'?dry_run=1')[0],200,'proba'); eq(go(s,f'?dry_run=1&at={now()+5000}&until={now()+9000}')[0],200,'proba na pozniej'); eq(c('PATCH',f'/v1/e/{e}?dry_run=1',{'name':'x'},**I)[0],200,'proba zapisu'); eq(sql(STATE),a,'baza bez zmian')
def bd08():
    a,b=fresh(),fresh(); T=now()+300; ok(go(new({a:{'name':'1'}}),f'?at={T}')); ok(go(new({b:{'name':'2'}}),f'?at={T}')); c('GET',f'/v1/e/{a}'); c('GET',f'/v1/e/{b}'); time.sleep(.35)
    eq((c('GET',f'/v1/e/{b}')[1]['data']['name'],c('GET',f'/v1/e/{a}')[1]['data']['name']),('2','1'),'pierwszy odczyt po terminie widzi nowa tresc')
def rss(): return int([l for l in open(f'/proc/{open(f"/tmp/bd_check/{N}.pid").read().strip()}/status') if l.startswith('VmRSS')][0].split()[1])
def bd09():
    e=fresh()
    def many(k):
        for i in range(k): c('PATCH',f'/v1/e/{e}',{'name':str(i)},**I); c('GET',f'/v1/e/{e}')
    many(1500); a=rss(); many(4000); b=rss(); assert b-a<8000,('pamiec rosnie',a,b)
def bd10():
    e=fresh(); sql('alter table entity rename to entity_x')
    try: x=c('GET',f'/v1/e/{e}')[0],c('POST','/v1/list',{'in':'offer','full':True})[0],c('PATCH',f'/v1/e/{e}',{'name':'b'},**I)[0]
    finally: sql('alter table entity_x rename to entity')
    eq(x,(503,503,503),'blad bazy to blad, nie pusta odpowiedz'); eq(c('GET',f'/v1/e/{e}')[1]['data']['name'],'A','i dziala dalej')
def bd13():
    eq(match('PUT','offer:brak',{'name':'n','status':'draft'},'*')[0],412,'nie ma czego zmienic'); eq(c('GET','/v1/e/offer:brak')[0],404,'nic nie powstalo'); eq(match('PATCH',fresh(),{'name':'n'},'*')[0],200,'istnieje')
def usuniety_element():
    e=fresh(variants=[{'id':'v','sku':'1'},{'id':'w','sku':'2'}]); T=now()+400; ok(go(new({e:{'variants':[{'id':'v','$gone':True}]}}),f'?at={T}'))
    eq(c('PATCH',f'/v1/e/{e}',{'variants':[{'id':'v','color':'red'}]},**I)[0],409,'element ma zniknac, wiec zmiana w nim to konflikt'); time.sleep(.5)
    eq(c('PATCH',f'/v1/e/{e}',{'variants':[{'id':'v','color':'red'}]},**I)[0],409,'nie wraca bez wymaganych pol')
def prosta_lista():
    e=fresh(attributes=[{'id':'a','label':'L','tags':['x']}]); p=lambda *t:{e:{'attributes':[{'id':'a','tags':list(t)}]}}; a,b=new(p('x','y')),new(p('x','z')); ok(go(a)); eq(go(b)[0],409,'druga zmiana tej samej listy to konflikt')
def usunieta_marka():
    for b in ('m1','m2'): ok(c('PUT',f'/v1/e/brand:{b}',{'name':b,'active':True},**I))
    e=fresh(brand='brand:m1',status='active'); ok(go(new({e:{'brand':'brand:m2'}}),f'?until={now()+100000}')); eq(c('DELETE','/v1/e/brand:m1',**I)[0],409,'oferta do niej wroci')
def kampanie():
    a,b=fresh(slug='k1'),fresh(slug='k2'); T=now()+300
    ok(go(new({a:{'slug':'k3'},b:{'slug':'k1'}}),f'?at={T}&until={T+200}')); ok(go(new({a:{'name':'w tej samej chwili'}}),f'?at={T}')); ok(go(new({b:{'name':'na styku'}}),f'?at={T+200}'))
    time.sleep(.6); eq([c('GET',f'/v1/e/{x}')[1]['data'][k] for x,k in ((a,'slug'),(a,'name'),(b,'slug'),(b,'name'))],['k1','w tej samej chwili','k2','na styku'],'kilka zestawow w tej samej milisekundzie'); eq(sql("select count(*) from cset where state='planned' and at_ms<=now_ms()"),'0','zegar nie stanal')
if __name__=='__main__':
    bad=0
    for name,f in [(k,v) for k,v in list(globals().items()) if callable(v) and (k.startswith('bd') or k in ('usuniety_element','prosta_lista','usunieta_marka','kampanie'))]:
        try: f(); print('ok   ',name,flush=True)
        except AssertionError as x: bad+=1; print('BLAD ',name,str(x)[:600],flush=True)
    sys.exit(bad)
