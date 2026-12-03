"""Frozen signal, roster selection, and witness for two prospective testnet windows."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
import os,time
from urllib.parse import urlencode
from urllib.request import urlopen
from aligned_pair_capture import probe,stamp
from roster_books import FIVE,FIX,ROOT,D,blob,sha,read,save,calibrated,rows,phase,terms,fee,DRAG,budget
from roster_books_ioc import marks_tape,marks_at,score
from lead_roster_socket import F,T

BASES={'spot':'https://api.binance.com/api/v3/klines','futures':'https://fapi.binance.com/fapi/v1/klines'}
def wait(epoch):
    while time.time()<epoch:
        if (F/'STOP').exists():raise InterruptedError('owner_or_quota_stop')
        time.sleep(min(.2,max(0,epoch-time.time())))

def fetch(job):
    t,s,v=job;boundary=(t//60)*60-60
    url=BASES[v]+'?'+urlencode(dict(symbol=s+'T',interval='1m',startTime=(boundary-240)*1000,endTime=boundary*1000-1,limit=4))
    obs=dict(url=url,begin=stamp())
    try:
        with urlopen(url,timeout=6) as res:payload=res.read()
        obs.update(receipt=stamp(),raw=payload.decode('utf8'),sha256=sha(payload))
    except (OSError,TimeoutError,ValueError) as exc:obs.update(receipt=stamp(),error=str(exc))
    return s,v,obs

def panel(t):
    wait(t-50)
    with ThreadPoolExecutor(10) as pool:res=list(pool.map(fetch,[(t,s,v) for s in FIVE for v in BASES]))
    d={s:{v:o for a,v,o in res if a==s} for s in FIVE}
    save(F/f'binance-{t}.json',d)

def feature(obs,t,offset,ref):
    import json
    b=(t//60)*60-60
    seen=obs['receipt']
    if 'raw' not in obs or offset is None or seen[0]/1e9+offset[1]/1000>=t-10 or abs((seen[0]-ref[0])-(seen[1]-ref[1]))>10_000_000:return dict(available=False,reason='source_or_timing_unverified')
    if sha(obs['raw'].encode())!=obs['sha256']:raise ValueError('Binance content hash changed')
    a=json.loads(obs['raw']);expected=list(range(b-240,b,60))
    if len(a)!=4 or any(r[0]!=u*1000 or r[6]!=u*1000+59999 or len(r)<11 for r,u in zip(a,expected)):return dict(available=False,reason='bar_grid')
    if any(not 0<D(r[3])<=min(D(r[1]),D(r[4]))<=max(D(r[1]),D(r[4]))<=D(r[2]) or not D(r[5])>0 or not 0<D(r[10])<D(r[7]) for r in a):return dict(available=False,reason='ohlcv')
    ret=lambda r:D(r[-1][4])/D(r[0][1])-1
    imb=lambda r:2*sum(D(q[10]) for q in r)/sum(D(q[7]) for q in r)-1
    number=lambda x:1 if x>0 else -1 if x<0 else 0
    pair=[(ret(a[:2]),imb(a[:2])),(ret(a[2:]),imb(a[2:]))]
    signs=[number(x) for group in pair for x in group]
    return dict(available=True,side=signs[0] if all(i==signs[0] for i in signs) else 0,return4=str(ret(a)),
                blocks=[dict(move=str(i),imbalance=str(j)) for i,j in pair])

def choose(t,data,books,marks,products,offset,ref):
    per={};candidate={}
    for s in FIVE:
        metrics={v:feature(data[s][v],t,offset,ref) for v in BASES}
        row=dict(venues=metrics,side=None,projected_fraction=None,room=None);per[s]=row
        if not all(k['available'] for k in metrics.values()):row['veto']='source_unavailable';continue
        a,b=metrics.values()
        if not a['side'] or a['side']!=b['side']:row['veto']='two_venue_direction_or_aggression';continue
        side=a['side'];move=min(abs(D(a['return4'])),abs(D(b['return4'])));row.update(side=side,projected_fraction=str(move))
        if books[s]['reasons']:row['veto']='native_book';continue
        qs=books[s]['books'];gross=move*min((D(q['ask'])+D(q['bid']))/2 for q in qs)
        spread=max(D(q['ask'])-D(q['bid']) for q in qs)
        cost=max(D(q['ask']) for q in qs)*3*(fee(products[s])+DRAG)
        room=terms(s,products)*(gross-spread-cost);row.update(room=str(room),veto=None if room>0 else 'individual_cost_floor')
        if room>0:candidate[s]=row
    opt=[]
    for roster in combinations(sorted(candidate),4):
        sides={s:candidate[s]['side'] for s in roster}
        check=budget(roster,sides,books,products)
        opt.append(dict(roster=list(roster),side=sides,room=str(sum(D(candidate[s]['room']) for s in roster)),risk=check,eligible=check is not None))
    bas=dict(legs=candidate,options=opt)
    ioc=score(bas,books,marks,products)
    return dict(per_coin=per,pre_ioc=bas,ioc=ioc,selected=ioc['selected'],fixed=ioc['fixed'])

def clock(t,kind):
    u={'selection':t-10,'entry':t,'exit':t+600}[kind]
    wait(u-8);before=probe();save(F/f'probe-{u}.json',before);ref=read(F/'source.json')['reference']
    off=calibrated(before,ref,u,True)['range_ms'];wait(u+1.1)
    ph=phase(u,rows(F),off);ms=marks_at(u,marks_tape(F),off);save(F/f'phase-{u}.json',dict(books=ph,marks=ms))
    if kind=='selection':
        source=F/f'binance-{t}.json';p=read(F/'products.json')['products']
        data=read(source)
        chosen=choose(t,data,ph,ms,p,off,ref)
        witness=dict(t=t,created=stamp(),binance_sha256=sha(blob(data)),value=chosen)
        wf=F/f'witness-{t}.json'
        with wf.open('xb') as fd:fd.write(blob(witness));fd.flush();os.fsync(fd.fileno())
        save(F/f'seal-{t}.json',dict(finished=stamp(),sha256=sha(wf.read_bytes())))

def main():
    (F/'observer.lock').open('x').close()
    assert time.time()<T[0]-54
    save(F/'observer.json',dict(pid=os.getpid(),start=stamp(),code_sha256=sha((ROOT/'lead_roster.py').read_bytes())))
    with ThreadPoolExecutor(8) as pool:
        jobs=[]
        for t in T:
            jobs.append((f'source-{t}',pool.submit(panel,t)))
            jobs.extend((f'{k}-{t}',pool.submit(clock,t,k)) for k in ('selection','entry','exit'))
        for key,process in jobs:
            try:process.result()
            except Exception as exc:save(F/f'failed-{key}.json',dict(reason=type(exc).__name__,detail=str(exc)))
    save(F/'observer-finish.json',dict(finished=stamp()))
if __name__=='__main__':main()
