import gzip,json,sys
from hashlib import sha256
from collections import Counter,deque
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/stack-reclaim4994')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,COINS,utc_date
from grid_release import load,seal
from openlot_replay import catalogue
from openlot_802_transfer import evaluate
def data(series,a,b):
    rows={}
    for t in range(a,b,1800):
        part=[series.get(k) for k in range(t,t+1800,60)]
        if not all(part):continue
        active=[r for r in part if r['volume']>0]
        if active:rows[t]=(D(str(active[-1]['close'])),sum(D(str(r['volume'])) for r in active))
    return rows
def series(tape,begin,end):
    candles=data(tape,begin,end);emas=None;age=0;last_full=0;peak=None;pending=None;known={}
    for t in range(begin,end,1800):
        if t not in candles:
            emas=None;age=0;last_full=0;peak=None;pending=None;continue
        c,_=candles[t];age+=1
        emas=[c,c,c] if emas is None else [p+(c-p)*D(2)/D(n+1) for p,n in zip(emas,(3,7,13))]
        if age<13:continue
        f,m,s=emas;order=1 if f>m>s else -1 if f<m<s else 0
        full=order if order*(c-f)>0 else 0
        shallow=order!=0 and order*(c-f)<=0 and order*(c-s)>0
        signal=0;ref=None;prior=None
        if full:
            if pending and pending[0]==full:
                signal,ref,prior=pending
            pending=None
            peak=c if last_full!=full else (max(peak,c) if full==1 else min(peak,c))
            last_full=full
        else:
            if not shallow or pending and pending[0]!=order:pending=None
            if shallow and last_full==order:pending=(order,peak,t)
            last_full=0;peak=None
        known[t]=dict(side=signal,c=str(c),edge=str(ref) if ref is not None else None,first_interruption=prior,room=str(signal*(ref-c)) if signal else None)
    return known

def run():
    meta=load(SRC/'openlot_802_market.json.gz')['products'];blocks={}
    for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        begin=utc_date(date);end=begin+864000;maps,hs=archives(label,prod)
        source={s:series(maps['demo','1m',s],begin,end) for s in ('BTCUSD','ETHUSD')}
        events=[];counts=Counter()
        for t in range(begin+259200+300,end,1800):
            ts=t-2100
            if any(ts not in inp for inp in source.values()):counts['unknown_source']+=1;continue
            anchors={s:x[ts] for s,x in source.items() if x[ts]['side']}
            if not anchors:counts['no_reclaim']+=1;continue
            sides={x['side'] for x in anchors.values()}
            if len(sides)>1:counts['opposed']+=1;continue
            ok=all(D(x['room'])>0 for x in anchors.values()) and any(D(x['room'])>D('.001335')*(D(x['c'])+D(x['edge'])) for x in anchors.values())
            counts['qualified' if ok else 'insufficient_room']+=1
            events.append(dict(t=t,anchors=anchors,sides=dict.fromkeys(COINS,sides.pop()),ok=ok))
        assert sum(counts.values())==336
        models={};hits={}
        for typ,es in [('gated',[x for x in events if x['ok']]),('mechanical',events)]:
            models[typ]={v:{a:evaluate(es,meta[v],maps,v,a) for a in ('candidate','reversed','all_long')} for v in ('demo','production')}
            hits[typ]={}
            for v in ('demo','production'):
                h=Counter()
                for e in es:
                    for s,rec in e['anchors'].items():
                        path=[maps[v,'1m',s].get(u) for u in range(e['t'],e['t']+600,60)]
                        edge=D(rec['edge']);ds=rec['side']
                        reached=any(ds*(D(str(q['high' if ds==1 else 'low']))-edge)>=0 for q in path if q and q['volume']>0)
                        key='reached' if reached else 'no_touch' if all(p and p['volume']>0 for p in path) else 'unknown'
                        h[key]+=1
                hits[typ][v]=h
        blocks[label]=dict(counts=counts,events=events,hits=hits,models=models,archive_hashes=hs)
        print(label,counts,hits)
        for key in models:
            for v,m in models[key].items():print(key,v,m['candidate']['account'],m['reversed']['account']['terminal_net'],m['all_long']['account']['terminal_net'])
    ref=catalogue()[4994,"BTCUSD","Reference"][0]
    source=ref["source_sha256"]
    assert source=="ccf59e30f7d08898cd9606f03f579bacf6c66698825d520132ba977ba2e592c0"
    cached=SCRATCH.parent/"openlot-audit"/"4994.md"
    if cached.is_file():assert sha256(cached.read_bytes()).hexdigest()==source
    # Reconstruct the original registration's final Windows newline after any Git checkout.
    raw=(SRC/"stack_reclaim_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert raw.endswith(b"\n")
    protocol=sha256(raw[:-1]+b"\r\n").hexdigest()
    assert protocol=="0039abcd9286f054285efa5843edd453a5dc0f71279dc318abc1f478d9c4868d"
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=SCRATCH,prefix="verify-") as tmp:
        fresh=Path(tmp)/"result.json.gz"
        seal(fresh,dict(blocks=blocks,source=source,protocol=protocol))
        assert load(fresh)==load(SRC/"stack_reclaim_results.json.gz")
if __name__=='__main__':run()
