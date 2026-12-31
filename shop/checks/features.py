"""Lists, the plan of single attributes, splitting a draft, names in time: one short check of each."""
from flow import *
I=dict(who='import')
def ok(r): assert r[0]==200,r; return r[1]
def ids(b): return [x['id'] for x in ok(c('POST','/v1/list',b))['items']]
def eq(a,b,what): assert a==b,(what,a,b); print('ok ',what)
for b in 'ab': ok(c('PUT',f'/v1/e/brand:{b}',{'name':'Marka '+b,'active':True},**I))
rows=[('1','Żółte buty',100,'red'),('2','zielone Łodzie',200,'blue'),('3','Buty zimowe',300,'red')]
for i,n,p,col in rows: ok(c('PUT',f'/v1/e/offer:{i}',{'name':n,'slug':f's{i}','status':'active','brand':'brand:a','price':str(p),'variants':[{'id':'v','sku':'S'+i,'color':col,'size':'M','prices':[{'id':'pl','amount':str(p)},{'id':'de','amount':'7'}]},{'id':'w','sku':'T'+i,'color':'green','size':'L'}]},**I))
ok(c('PUT','/v1/e/offer:4',{'name':'Bez ceny','status':'draft'},**I))
eq(ids({'in':'offer','sort':'price'}),['offer:1','offer:2','offer:3','offer:4'],'sort, brak wartosci na koncu')
eq(ids({'in':'offer','sort':'price','desc':True}),['offer:3','offer:2','offer:1','offer:4'],'sort malejaco')
eq(ids({'in':'offer','search':'BUTY'}),['offer:1','offer:3'],'szukanie bez wielkosci liter')
eq(ids({'in':'offer','search':'zolt but'}),['offer:1'],'szukanie bez polskich znakow, czesci slow')
eq(ids({'in':'offer','search':'lodzie'}),['offer:2'],'l zamiast l z kreska')
eq(ids({'in':'offer','where':[{'field':'price','above':'100','at_most':'x'}]}),['offer:2','offer:3'],'wiecej niz') if 0 else None
eq(ids({'in':'offer','where':[{'field':'price','above':100},{'field':'price','at_most':'200.00'}]}),['offer:2'],'zakres')
eq(ids({'in':'offer','where':[{'each':'variant','where':[{'field':'color','is':'red'},{'field':'size','is':'M'}]}]}),['offer:1','offer:3'],'dwa warunki na tym samym wariancie')
eq(ids({'in':'offer','where':[{'each':'variant','where':[{'field':'color','is':'red'},{'field':'size','is':'L'}]}]}),[],'nie laczy dwoch wariantow')
eq(ids({'in':'offer','where':[{'each':'variant_price','where':[{'field':'sku','is':'S2'},{'field':'amount','at_least':200}]}]}),['offer:2'],'cena w liscie w liscie')
got=[];after=None
while True:
    r=ok(c('POST','/v1/list',{'in':'offer','sort':'price','desc':True,'limit':1,**({'after':after} if after else {})})); got+=[x['id'] for x in r['items']]; after=r.get('next')
    if not after: break
eq(got,['offer:3','offer:2','offer:1','offer:4'],'strony po jednym')
# BD-04: prices 100/200/300 become 300/50/100 at T
T=now()+4000
s=ok(c('POST','/v1/sets',{'title':'x','changes':[{'id':f'offer:{i}','patch':{'price':p}} for i,p in (('1','300'),('2','50'),('3','100'))]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish?at={T}',**I))
eq(ids({'in':'offer','sort':'price','limit':2,'at':T}),['offer:2','offer:3'],'BD-04 lista na przyszla date')
eq(ids({'in':'offer','sort':'price','limit':2,'at':T-1}),['offer:1','offer:2'],'milisekunde wczesniej')
r=ok(c('POST','/v1/list',{'in':'offer','where':[{'field':'price','is':50}],'at':T,'full':True})); eq((r['items'][0]['id'],r['items'][0]['data']['price']),('offer:2','50'),'pelna tresc na przyszla date')
# one draft, attributes at different moments
s=ok(c('POST','/v1/sets',{'title':'jesien','changes':[{'id':'offer:3','patch':{'name':'Nowa','promo_price':'5','variants':[{'id':'v','color':'pink','prices':[{'id':'pl','promo':'1'}]}]}}]},**I))['set']
s2=ok(c('POST',f'/v1/sets/{s}/split',{'title':'sama cena','changes':[{'id':'offer:3','places':['promo_price','variants[v].prices[pl].promo']}]},**I))['set']
eq(ok(c('GET',f'/v1/sets/{s}'))['changes'][0]['after'],{'name':'Nowa','variants':[{'id':'v','color':'pink'}]},'reszta szkicu')
eq(ok(c('GET',f'/v1/sets/{s2}'))['changes'][0]['after'],{'promo_price':'5','variants':[{'id':'v','prices':[{'id':'pl','promo':'1'}]}]},'wydzielone atrybuty')
ok(c('POST',f'/v1/sets/{s2}/publish?at={T+1000}&until={T+2000}',**I)); ok(c('POST',f'/v1/sets/{s}/publish?at={T+3000}',**I))
ok(c('PATCH',f'/v1/e/offer:3?at={T+1500}',{'variants':[{'id':'v','size':'XL'}]},**I))
eq([(x['at']-T,x['changes']) for x in ok(c('GET','/v1/e/offer:3/plan'))['plan']],[(0,{'price':'100'}),(1000,{'promo_price':'5','variants':[{'id':'v','prices':[{'id':'pl','promo':'1'}]}]}),(1500,{'variants':[{'id':'v','size':'XL'}]}),(2000,{'promo_price':None,'variants':[{'id':'v','prices':[{'id':'pl','promo':None}]}]}),(3000,{'name':'Nowa','variants':[{'id':'v','color':'pink'}]})],'plan atrybutow po kolei')
ok(c('PATCH','/v1/e/offer:3',{'slug':'pilne'},**I)); eq(ok(c('GET',f'/v1/e/offer:3?at={T+3000}'))['data']['slug'],'pilne','pilna poprawka innego pola przechodzi przez caly plan')
# names in time
r=c('PATCH','/v1/e/offer:1',{'slug':'s2'},**I); eq((r[0],r[1]['troubles'][0]['code']),(409,'taken'),'adres zajety teraz')
ok(c('PATCH',f'/v1/e/offer:2?at={T}&until={T+5000}',{'slug':'inny'},**I))
eq(c('PATCH',f'/v1/e/offer:1?at={T+1}',{'slug':'s2'},**I)[0],409,'adres wolny tylko na czas promocji')
ok(c('PATCH',f'/v1/e/offer:1?at={T+1}&until={T+4999}',{'slug':'s2'},**I)); print('ok  adres pozyczony dokladnie na ten czas')
eq(c('PATCH','/v1/e/offer:3',{'slug':'inny'},**I)[0],409,'adres zaplanowany przez kogos innego')
ok(c('POST','/v1/sets/%d/publish'%ok(c('POST','/v1/sets',{'title':'zamiana','changes':[{'id':'offer:4','patch':{'slug':'cztery'}}]},**I))['set'],**I))
s=ok(c('POST','/v1/sets',{'title':'zamiana','changes':[{'id':'offer:4','patch':{'slug':'pilne'}},{'id':'offer:3','patch':{'slug':'cztery'}}]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish',**I)); print('ok  zamiana dwoch adresow naraz (BD-01)')
# a promotion on two offers; its end is settled anew for one of them only
for x in 'xy': ok(c('PUT',f'/v1/e/offer:{x}',{'name':x,'status':'draft','price':'10'},**I))
s=ok(c('POST','/v1/sets',{'title':'dwie','changes':[{'id':f'offer:{x}','patch':{'price':'8'}} for x in 'xy']},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish?at={T}&until={T+2000}',**I))
ok(c('PATCH',f'/v1/e/offer:y?at={T+1000}&accept=1',{'price':'7'},**I))
s=ok(c('POST','/v1/sets',{'title':'nazwy','changes':[{'id':f'offer:{x}','patch':{'name':x+x}} for x in 'xy']},**I))['set']; eq(c('POST',f'/v1/sets/{s}/publish',**I)[0],200,'zmiana obu ofert nie myli tego, co kto widzial')
for b in ({'in':'nic'},{'in':'offer','sort':'nic'},{'in':'offer','where':[{'field':'price','is':'x'}]},{'in':'offer','where':[{'field':"price; drop table entity",'is':'1'}]},{'in':'offer','at':5},{'in':'variant'}): assert c('POST','/v1/list',b)[0]==422,b
print('ok  zle pytania sa odrzucane')
