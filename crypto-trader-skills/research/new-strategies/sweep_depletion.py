"""Signed resting-volume depletion, visible-ladder projection and guarded selection."""
from itertools import product,combinations
import gzip,json,os,time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from aligned_pair_capture import probe,stamp
from aligned_pair import calibrated
from roster_books import FIVE,FIX,ROOT,sha,blob,read,save,terms,fee,DRAG,budget
from roster_books_ioc import inspect,cap_budget
from sweep_depletion_launch import F,T

def tape(path):
    raw=gzip.decompress(path.read_bytes()) if path.suffix=='.gz' else path.read_bytes()
    return [json.loads(x) for x in raw.splitlines(keepends=True) if x.endswith(b'\n')]
def wait(t):
    while time.time()<t:
        if (F/'STOP').exists():raise InterruptedError('owner_or_quota_stop')
        time.sleep(min(.15,max(0,t-time.time())))

def at(epoch,rr,coins,bounds=None,local=False):
    lo,hi=(0,0) if local else bounds or (0,0);g=epoch*1000
    allowed=[r for r in rr if r['wall_ms']+lo<=g];sure=lambda r:r['wall_ms']+1+hi<g
    ack=any(r['message']['type']=='subscriptions' and sure(r) and any(x['name']=='ob_l2' and set(x['symbols'])==set(coins) for x in r['message']['channels']) for r in allowed)
    stopped=any(r['message']['type'] in ('stop','error','capture_stop') for r in allowed)
    result={}
    for s in coins:
        item={}
        for channel,key in [('ob_l2','books'),('mark_price','marks')]:
            src=[r for r in allowed if r['message'].get('type')==channel and r['message'].get('sy')==(s if channel=='ob_l2' else 'MARK:'+s)]
            n=next((i for i in range(len(src)-1,-1,-1) if sure(src[i])),None);selected=[] if n is None else src[n:]
            why=set()
            if not local and bounds is None:why.add('clock')
            if not ack or stopped:why.add('feed')
            if not selected:why.add('missing')
            for r in selected:
                q=r['message'];ex=q.get('lts',q['ts']);pub=q['ts'];receipt=r['wall_ms']
                if ex>pub:why.add('update_after_publish')
                if local:
                    if not 0<=epoch*1000-receipt<=3000 or not 0<=pub-ex<=3_000_000:why.add('age')
                elif not 0<=epoch*10**6-ex<=3_000_000 or receipt*1000+lo*1000<pub:why.add('age_or_clock')
                if channel=='ob_l2':
                    try:
                        ask,bid=levels(q,'a'),levels(q,'b')
                        if not ask or not bid or bid[0][0]>=ask[0][0] or any(p<=0 or v<=0 for p,v in ask+bid) or any(m[0]>=n[0] for m,n in zip(ask,ask[1:])) or any(m[0]<=n[0] for m,n in zip(bid,bid[1:])):why.add('invalid_ladder')
                    except (ValueError,TypeError,KeyError):why.add('invalid_ladder')
                elif D(str(q['p']))<=0:why.add('invalid_mark')
            if any(a['message'].get('lts',a['message']['ts'])>b['message'].get('lts',b['message']['ts']) or a['message']['ts']>b['message']['ts'] for a,b in zip(src,src[1:])):why.add('sequence')
            item[key]=selected;item[key+'_errors']=sorted(why)
        result[s]=item
    return result

def levels(q,key):return [(D(str(p)),D(str(n))) for p,n in q[key]]

def walked(book,already):
    remain=D(3);amount=D(0)
    for price,qty in book:
        skipped=min(already,qty);already-=skipped;qty-=skipped
        take=min(qty,remain);amount+=price*take;remain-=take
        if remain==0:return amount/3
    return None

def project(old,new,p):
    diff={}
    for key in ('a','b'):
        left,right=levels(old,key),levels(new,key)
        cap=min(left[-1][0],right[-1][0]) if key=='a' else max(left[-1][0],right[-1][0])
        valid=lambda px:px<=cap if key=='a' else px>=cap
        removed=sum(q for x,q in left if valid(x))-sum(q for x,q in right if valid(x));diff[key]=max(D(0),removed)
    flow=diff['a']-diff['b'];side=1 if flow>0 else -1 if flow<0 else 0
    if not side:return dict(side=0,reason='balanced',removed={k:str(v) for k,v in diff.items()})
    key='a' if side>0 else 'b';future=walked(levels(new,key),abs(flow));a=D(new['a'][0][0]);b=D(new['b'][0][0]);width=a-b
    predicted=None if future is None else future-side*width
    if predicted is None or predicted<=0:return dict(side=side,reason='outside_displayed_ladder',removed={k:str(v) for k,v in diff.items()})
    from ioc_pilot import price_cap
    cap=price_cap(side,b,a,D(p['tick_size']));qty=3*D(p['contract_value'])
    gross=qty*side*(predicted-cap);cost=qty*(cap+predicted)*(fee(p)+DRAG)*D('1.5')
    return dict(side=side,reason=None,removed={k:str(v) for k,v in diff.items()},projected_exit=str(predicted),entry_cap=str(cap),stressed_room=str(gross-cost))

def top(v):
    qs=[dict(bid=str(r['message']['b'][0][0]),ask=str(r['message']['a'][0][0]),bid_contracts=str(r['message']['b'][0][1]),ask_contracts=str(r['message']['a'][0][1])) for r in v['books'] if r['message']['a'] and r['message']['b']]
    why=list(v['books_errors'])
    if any(min(D(q['bid_contracts']),D(q['ask_contracts']))<3 for q in qs):why.append('depth')
    return dict(books=qs,reasons=why)
def public_checks(phase,products,prior=None):
    return {s:{str(d):inspect(s,d,top(v),[dict(price=q['message']['p']) for q in v['marks']] if not v['marks_errors'] else [],products[s],(prior or {}).get(s,{}).get(str(d),{}).get('caps')) for d in (-1,1)} for s,v in phase.items()}

def decide(anc,latest,products):
    info={};eligible={};base=public_checks(latest,products)
    for s,v in latest.items():
        before=anc[s];js=[];why=None
        if before['books_errors'] or v['books_errors']:why='missing_book'
        else:
            pairs=list(product(before['books'],v['books']))
            if any(a['message']['lts']>=b['message']['lts'] for a,b in pairs):why='unchanged_or_reversed_time'
            else:js=[project(a['message'],b['message'],products[s]) for a,b in pairs]
        sides={p['side'] for p in js};direction=next(iter(sides)) if len(sides)==1 and 0 not in sides else None
        room=min((D(j['stressed_room']) for j in js),default=None) if js and all('stressed_room' in j for j in js) else None
        if why is None:
            if direction is None:why='no_consistent_direction'
            elif room is None:why='outside_displayed_ladder'
            elif room<=0:why='fee_or_spread'
            elif base[s][str(direction)]['reasons']:why='ioc_checks'
            else:eligible[s]=(direction,room)
        info[s]=dict(side=direction,room=str(room) if room is not None else None,reason=why,possibilities=js)
    opts=[]
    for ss in combinations(sorted(eligible),4):
        sides={s:eligible[s][0] for s in ss};risk=cap_budget(ss,sides,base,products)
        if risk:opts.append(dict(roster=list(ss),sides=sides,room=str(sum(eligible[s][1] for s in ss)),risk=risk))
    opts.sort(key=lambda x:(-D(x['room']),x['roster']))
    return dict(legs=info,ioc=base,selected=next(iter(opts),None),fixed=next((o for o in opts if set(o['roster'])==set(FIX)),None))

def collect(t,u):
    wait(u-8);pre=probe();save(F/f'probe-{u}.json',pre);ref=read(F/'source.json')['reference'];off=calibrated(pre,ref,u,True)['range_ms']
    wait(u+1.1);out=at(u,tape(F/'native.jsonl'),FIVE,off);save(F/f'phase-{u}.json',out)
    if u==t-10:
        w=dict(t=t,created=stamp(),decision=decide(read(F/f'phase-{t-70}.json'),out,read(F/'products.json')['products']))
        wf=F/f'witness-{t}.json'
        with wf.open('xb') as fd:fd.write(blob(w));fd.flush();os.fsync(fd.fileno())
        save(F/f'seal-{t}.json',dict(done=stamp(),sha256=sha(wf.read_bytes())))

def observe():
    assert time.time()<T[0]-79;(F/'observe.lock').open('x').close();save(F/'observer.json',dict(pid=os.getpid(),started=stamp(),program=sha((ROOT/'sweep_depletion.py').read_bytes())))
    with ThreadPoolExecutor(8) as pool:
        jobs={u:pool.submit(collect,t,u) for t in T for u in (t-70,t-10,t,t+600)}
        for u,job in jobs.items():
            try:job.result()
            except Exception as exc:save(F/f'failed-{u}.json',dict(reason=type(exc).__name__,detail=str(exc)))
    save(F/'observe-finish.json',dict(done=stamp()))
if __name__=='__main__':observe()
