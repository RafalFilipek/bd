"""Somebody changes a price after a script has read it and before the script writes. The moment is forced: the database
holds the offer, the script comes to it and waits, the price changes, the offer is let go."""
import subprocess,threading,time
from flow import C,N
I=dict(who='import'); c=C()
def ok(x): assert x[0]==200,x; return x[1]
ok(c('PUT','/v1/e/brand:b',{'name':'B','active':True},**I))
def price(e): return ok(c('GET','/v1/e/offer:'+e))['data']['price']
def meanwhile(held,script):
    db=subprocess.Popen(['psql','-qAt','bd_check'+N],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True); out=[]
    say=lambda q:(db.stdin.write(q+'\n'),db.stdin.flush())
    say(f"begin; select 'held' from entity where id='offer:{held}' for update;"); assert db.stdout.readline().strip()=='held'
    t=threading.Thread(target=lambda:out.append(C()('POST','/v1/batch?publish=1',{'title':'','script':script},**I))); t.start()
    for _ in range(100):      # until the script stands at the held offer
        if int(subprocess.run(['psql','-qAt','bd_check'+N,'-c',"select count(*) from pg_locks l join pg_stat_activity a using(pid) where not granted and a.datname=current_database()"],capture_output=True,text=True,check=True).stdout): break
        time.sleep(.02)
    else: raise SystemExit('the script did not wait for the held offer')
    say(f"update entity set doc=replace(doc::text,'\"10\"','\"50\"') where id='offer:{held}'; commit;"); db.stdin.close(); db.wait(); t.join(); ok(out[0])
for k,(held,script,want) in enumerate([('a','change offer:a\n  price = price + 1','51.00'),('b','change offer:a\n  price = @offer:b.price + 1','51.00')]):
    for e in 'ab': ok(c('PUT','/v1/e/offer:'+e,{'name':e,'status':'draft','brand':'brand:b','price':'10'},**I))
    meanwhile(held,script); got=price('a'); assert float(got)==float(want),f'{script!r} gave {got}, expected {want}'
print('ok')
