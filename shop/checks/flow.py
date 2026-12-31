import http.client,json,time,sys,os
N=os.environ.get('N','0')
class C:
    def __init__(s): s.c=http.client.HTTPConnection('127.0.0.1',8100+int(N))
    def __call__(s,m,p,b=None,who='anna'):
        s.c.request(m,p,None if b is None else json.dumps(b),{'X-Author':who}); r=s.c.getresponse(); t=r.read(); return r.status,json.loads(t or b'{}')
c=C()
def show(l,*a,**k): print(l,*c(*a,**k))
now=lambda:int(time.time()*1000)
if __name__=='__main__':
    show('brand','PUT','/v1/e/brand:b',{'name':'B','active':True},who='import')
    show('offer','PUT','/v1/e/offer:1',{'name':'A','status':'active','brand':'brand:b','price':'10.00','variants':[{'id':'v1','sku':'S1','prices':[{'id':'pl','amount':'10','promo':'9'},{'id':'de','amount':'5'}]}]},who='import')
    show('nested promo bad','PATCH','/v1/e/offer:1',{'variants':[{'id':'v1','prices':[{'id':'pl','promo':'11'}]}]})
    show('price needs approval','PATCH','/v1/e/offer:1',{'price':'9'})
    show('brand off refused','PATCH','/v1/e/brand:b',{'active':False})
    show('brand delete refused','DELETE','/v1/e/brand:b')
    s1=c('POST','/v1/sets',{'title':'promo','changes':[{'id':'offer:1','patch':{'price':'8.00'}}]})[1]['set']
    s2=c('POST','/v1/sets',{'title':'big','changes':[{'id':'offer:1','patch':{'name':'New','price':'7.00'}}]})[1]['set']
    show('own approve',"POST",f'/v1/sets/{s1}/approve')
    show('approve',"POST",f'/v1/sets/{s1}/approve',who='ola')
    t=now()+1500
    show('plan',"POST",f'/v1/sets/{s1}/publish?at={t}&until={t+1500}')
    show('urgent name fix','PATCH','/v1/e/offer:1',{'name':'Fixed'})
    show('compare big','GET',f'/v1/sets/{s2}')
    c('POST',f'/v1/sets/{s2}/approve',who='ola')
    show('big conflicts',"POST",f'/v1/sets/{s2}/publish')
    show('future','GET',f'/v1/e/offer:1?at={t}')
    show('later','GET',f'/v1/e/offer:1?at={t+1500}')
    time.sleep(1.6); show('live promo','GET','/v1/e/offer:1')
    time.sleep(1.5); show('promo ended','GET','/v1/e/offer:1')
    show('big, accepted',"POST",f'/v1/sets/{s2}/publish?accept=1')
    show('after big','GET','/v1/e/offer:1')
    show('undo',"POST",f'/v1/sets/{s2}/undo')
    show('after undo','GET','/v1/e/offer:1')
