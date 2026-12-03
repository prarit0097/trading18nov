"""Supplemental IOC-ready public roster and strictly prospective pre-entry hash witness."""
from time import time, sleep
from os import fsync
from basket_replay import levels
from ioc_pilot import price_cap
from aligned_pair_capture import stamp
from roster_books import *

def marks_tape(directory):
    p,=directory.glob('run-*');out=[]
    for file in sorted([*p.glob('*.jsonl.gz'),*p.glob('*.open.jsonl')]):
        raw=gzip.decompress(file.read_bytes()) if file.suffix=='.gz' else file.read_bytes()
        for line in raw.splitlines(keepends=True):
            if line.endswith(b'\n') and (b'"kind":"mark"' in line or b'"kind":"control"' in line):out.append(json.loads(line))
    return out

def marks_at(t,tape,off):
    if not off:return {s:[] for s in FIVE}
    lo,hi=off;g=t*1000
    certain=lambda r:r['received_ms']+1-g+hi<0
    before=[r for r in tape if r['received_ms']-g+lo<=0]
    acks=[r for r in before if certain(r) and r['kind']=='control' and r['event']=='subscribed' and any(c['name']=='mark_price' and sorted(c['symbols'])==sorted('MARK:'+s for s in FIVE) for c in r['channels'])]
    if not acks:return {s:[] for s in FIVE}
    base=[r for r in before if r['observation_seq']>acks[-1]['observation_seq']]
    if any(r['kind']=='control' and r['event'] in ('connection_open','connection_end','subscription_error') for r in base):return {s:[] for s in FIVE}
    possible={}
    for s in FIVE:
        bad=max((r['observation_seq'] for r in base if r['kind']=='control' and r['event']=='invalid_market_message' and r.get('symbol') in (s,'MARK:'+s,None) and r.get('channel')=='mark_price'),default=0)
        rr=[r for r in base if r['kind']=='mark' and r['symbol']==s and r['observation_seq']>bad]
        idx=next((i for i in reversed(range(len(rr))) if certain(rr[i])),None)
        opt=[] if idx is None else rr[idx:]
        if any(a['publish_us']>b['publish_us'] for a,b in zip(rr,rr[1:])):opt=[]
        if any(r['exchange_us']!=r['publish_us'] or not 0<=t*10**6-r['exchange_us']<=3000000 or (r['received_ms']*1000-r['publish_us'])/1000+lo<0 for r in opt):opt=[]
        possible[s]=opt
    return possible

def inspect(s,d,book,marks,p,decision_caps=None):
    reasons=set(book['reasons']);caps=[];tick=D(p['tick_size'])
    if not marks:reasons.add('mark_unverified')
    spreads=[]
    for q in book['books']:
        b,a=D(q['bid']),D(q['ask'])
        spreads.append((a-b)/b*10000)
        if (a-b)>b*D('.003'):reasons.add('spread_above_30bp')
        if b%tick or a%tick:reasons.add('price_off_tick');continue
        cap=price_cap(d,b,a,tick);caps.append(cap)
        low,high=sorted(levels(cap,tick,d))
        if any(not low<D(r['price'])<high for r in marks):reasons.add('mark_outside_bracket')
        if decision_caps and any(d*(cap-D(prev))>0 for prev in decision_caps):reasons.add('would_chase_original_cap')
    return dict(reasons=sorted(reasons),caps=list(map(str,sorted(set(caps)))),spread_bp=list(map(str,spreads)))

def cap_budget(roster,side,diag,p):
    as_books={s:{'books':[dict(ask=c,bid=c) for c in diag[s][str(side[s])]['caps']]} for s in roster}
    return budget(roster,side,as_books,p)

def score(selection,ph,marks,p,prior=None):
    diag={s:{str(d):inspect(s,d,ph[s],marks[s],p[s],(prior or {}).get(s,{}).get(str(d),{}).get('caps')) for d in (-1,1)} for s in FIVE}
    arm=[]
    for o in selection['options']:
        ss=o['roster'];sd=o['side']
        reasons={s:diag[s][str(sd[s])]['reasons'] for s in ss if diag[s][str(sd[s])]['reasons']}
        risk=None if reasons else cap_budget(ss,sd,diag,p)
        arm.append(dict(roster=ss,side=sd,room=o['room'],reasons=reasons,cap_budget=risk,
                        eligible=o['eligible'] and not reasons and risk is not None))
    passed=sorted((o for o in arm if o['eligible']),key=lambda o:(-D(o['room']),o['roster']))
    return dict(diag=diag,options=arm,selected=next(iter(passed),None),fixed=next((o for o in passed if set(o['roster'])==set(FIX)),None),
                omit_btc=next((o for o in passed if 'BTCUSD' not in o['roster']),None))

def live():
    (SCRATCH/'ioc.lock').open('x').close();save(SCRATCH/'ioc-worker.json',dict(start=stamp(),protocol=sha((ROOT/'roster_books_ioc_protocol.md').read_bytes())))
    for t in SLOTS:
        while time()<t-1 and not (SCRATCH/f'witness-seal-{t}.json').exists():
            if (SCRATCH/'STOP').exists():return
            sleep(.08)
        if time()>=t-1:continue
        worker=read(SCRATCH/'worker.json')
        off=calibrated(read(SCRATCH/f'probe-{t-10}.json'),worker['reference'],t-10,True)['range_ms']
        marks=marks_at(t-10,marks_tape(SCRATCH),off)
        rec=read(SCRATCH/f'witness-{t}.json')['selection'];p=read(SCRATCH/'products.json')['products']
        which=score(rec,read(SCRATCH/f'phase-{t-10}.json'),marks,p)
        path=SCRATCH/f'ioc-witness-{t}.json'
        with path.open('xb') as fh:fh.write(blob(dict(slot=t,selection=which,created=stamp())));fh.flush();fsync(fh.fileno())
        save(SCRATCH/f'ioc-seal-{t}.json',dict(finished=stamp(),sha256=sha(path.read_bytes())))
    save(SCRATCH/'ioc-finish.json',dict(done=stamp()))
if __name__=='__main__':live()
