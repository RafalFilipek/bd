"""Lists over 10 thousand offers: time seen by one client, now and at a future moment."""
import random,time,sys
from flow import C,N,now
from bench import run,pct
c=C(); I=dict(who='import'); R=random.Random(7)
W='buty kurtka czapka rower namiot plecak lampa stolik krzeslo kubek zolty czarny zimowy letni miejski gorski lekki duzy maly nowy'.split()
def ok(r): assert r[0]==200,str(r)[:500]; return r[1]
def off(i): return {'name':' '.join(R.sample(W,3)).capitalize()+f' {i}','slug':f'o-{i}','status':R.choice(['active']*4+['draft']),'brand':f'brand:{i%50}','price':f'{R.randint(10,900)}.99',
  'variants':[{'id':f'v{k}','sku':f'S{i}-{k}','color':R.choice(['red','blue','green','black']),'size':R.choice('SML'),'prices':[{'id':m,'amount':f'{R.randint(10,900)}.00'} for m in ('pl','de','cz')]} for k in range(5)]}
if __name__=='__main__':
    size=int(sys.argv[1]) if len(sys.argv)>1 else 10000
    if c('GET','/v1/e/offer:o1')[0]!=200:
        for b in range(50): ok(c('PUT',f'/v1/e/brand:{b}',{'name':f'Marka {b}','active':True},**I))
        t=time.time()
        for at in range(0,size,500):
            s=ok(c('POST','/v1/sets',{'title':'import','changes':[{'id':f'offer:o{i}','put':off(i)} for i in range(at,at+500)]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish',**I))
        print(f'import {size} ofert: {time.time()-t:.1f} s')
        T=now()+86400_000; ch=[{'id':f'offer:o{i}','patch':{'price':f'{R.randint(10,900)}.50'}} for i in range(0,size,5)]
        t=time.time()
        for at in range(0,len(ch),500): s=ok(c('POST','/v1/sets',{'title':'jutro','changes':ch[at:at+500]},**I))['set']; ok(c('POST',f'/v1/sets/{s}/publish?at={T}',**I))
        print(f'plan na jutro dla {len(ch)} ofert: {time.time()-t:.1f} s')
    T=now()+90000_000; L=lambda b:(lambda i:c('POST','/v1/list',{'in':'offer',**(b(i) if callable(b) else b)}))
    A={'field':'status','is':'active'}
    Q=[('pierwsza strona po cenie',lambda i:{'sort':'price'}),
       ('aktywne, marka, cena malejaco',lambda i:{'where':[A,{'field':'brand','is':f'brand:{i%50}'}],'sort':'price','desc':True}),
       ('zakres ceny, po nazwie',lambda i:{'where':[A,{'field':'price','at_least':100+i,'at_most':300+i}],'sort':'name'}),
       ('szukanie dwoch slow',lambda i:{'search':f'{W[i%20][:4]} {W[(i+7)%20][:4]}','sort':'price'}),
       ('szukanie czestego kawalka "i"',lambda i:{'search':'i','sort':'name'}),
       ('czerwony wariant M tanszy niz x',lambda i:{'where':[{'each':'variant','where':[{'field':'color','is':'red'},{'field':'size','is':'M'}]},{'each':'variant_price','where':[{'field':'amount','below':20+i%30}]}],'sort':'price'}),
       ('jeden SKU',lambda i:{'where':[{'each':'variant','where':[{'field':'sku','is':f'S{i*37%10000}-3'}]}]}),
       ('dziesiata tysieczna: gleboka strona',lambda i:{'sort':'price','after':['880.99','offer:o1']}),
       ('nic nie pasuje, po cenie',lambda i:{'where':[{'field':'brand','is':'brand:nie'}],'sort':'price'})]
    for n,b in Q:
        run(n,L(b)); run('   to samo jutro',L(lambda i,b=b:{**b(i),'at':T}))
    run('20 pelnych tresci',L(lambda i:{'sort':'price','full':True})); run('   to samo jutro',L(lambda i:{'sort':'price','full':True,'at':T}))
