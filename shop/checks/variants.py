"""Markets and segments: one pattern of the application, on top of the same drafts, plan and rules."""
from flow import C,now
from bench import offer
c=C(); I=dict(who='import'); e='/v1/e/offer:v'
A='variants[v1].prices[m1].amount'; P='variants[v1].prices[m1].promo'
def same(what,got,want): assert got==want,f'{what}: {got}, expected {want}'
def price(q=''):
    x=c('GET',e+q)[1]['data']; return x['name'],[p for v in x['variants'] if v['id']=='v1' for p in v['prices'] if p['id']=='m1'][0]['amount']
def draft(p):
    s=c('POST','/v1/sets',{'title':'s','changes':[{'id':'offer:v','patch':p}]},who='anna')[1]['set']; same('approved',c('POST',f'/v1/sets/{s}/approve',who='ola')[0],200); return s
def publish(s,q=''): return c('POST',f'/v1/sets/{s}/publish{q}')[0]
to=lambda i,p,v:{'variants_for':[{'id':i,'set':[{'id':p,'to':v}]}]}
base=lambda f,v:{'variants':[{'id':'v1','prices':[{'id':'m1',f:v}]}]}
PL,B2B='?for=market:pl','?for=market:pl,segment:b2b'

same('brand',c('PUT','/v1/e/brand:b',{'name':'B','active':True},**I)[0],200)
d=offer(); d['variants_for']=[{'id':'pl','when':[{'id':'market','is':'pl'}],'set':[{'id':A,'to':'9.50'}]},
 {'id':'pl-b2b','when':[{'id':'market','is':'pl'},{'id':'segment','is':'b2b'}],'set':[{'id':A,'to':'9.20'},{'id':'name','to':'Dla firm'}]}]
same('offer',c('PUT',e,d,**I)[0],200)
same('nobody in particular',price(),('Oferta 0','10.00'))
same('a market',price(PL),('Oferta 0','9.50'))
same('a market and a segment, one more thing known',price(B2B+',login:yes'),('Dla firm','9.20'))
same('a segment of another market',price('?for=market:de,segment:b2b'),('Oferta 0','10.00'))

r=c('PATCH',e,base('promo','9.30'))
same('a promotion too high for one kind of reader only',(r[0],len(r[1]['troubles'])),(409,1))
same('a variant a market points at',c('PATCH',e,{'variants':[{'id':'v1','$gone':True}]},**I)[0],409)

a,b,g=draft(to('pl',A,'9.40')),draft(to('pl-b2b',A,'9.10')),draft({'name':'Nowa',**base('amount','11.00')})
z=draft(to('pl',A,'9.45'))
same('three drafts: market, segment, base',[publish(s) for s in (a,b,g)],[200]*3)
same('a second draft of the same price of the same market',publish(z),409)
T=now()+10**7; same('a market price for some time',publish(draft(to('pl',A,'9.05')),f'?at={T}&until={T+10**6}'),200)
same('a promotion in the base that would break that',c('PATCH',e,base('promo','9.08'),**I)[0],409)
same('the end',(price(),price(PL),price(B2B),price(PL+f'&at={T}')),(('Nowa','11.00'),('Nowa','9.40'),('Dla firm','9.10'),('Nowa','9.05')))
s=draft(to('pl-b2b',A,'9.01')); same('a draft, as one reader sees it',(price(B2B+f'&draft={s}'),price(PL+f'&draft={s}')),(('Dla firm','9.01'),('Nowa','9.40')))
print('ok')
