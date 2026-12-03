import sys
from collections import Counter,deque
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/floor-break5392')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,COINS,utc_date
from runner_tranche import bars
from grid_release import load,seal
from openlot_replay import catalogue
from openlot_802_transfer import evaluate

def classify(window,start,end):
    table={item['openTime']//1000:item for seg in window for item in seg}
    history=deque(maxlen=20);state=None;signals={};audit=Counter()
    for t in range(start,end,900):
        bar=table.get(t)
        if bar is None or bar['volume']<=0:
            if state:audit['gap_aborts']+=1
            history.clear();state=None
            continue
        history.append((D(str(bar['close'])),D(str(bar['low']))))
        close=history[-1][0]
        if state:
            setup,floor,risk=state
            if close>=floor+2*risk:
                state=None;audit['target_close']+=1
            elif close<floor:
                dest=floor-risk
                signals[t]=dict(at=setup,floor=str(floor),risk=str(risk),close=str(close),dest=str(dest),room=str(close-dest))
                state=None;audit['floor_close']+=1
            continue
        if len(history)!=20:continue
        weighted=sum(p for p,_ in history)
        if 20*history[-2][0]<=weighted<20*close:
            floor=min(x[1] for x in list(history)[-7:]);risk=close-floor
            if risk>0:state=(t,floor,risk);audit['armed']+=1
    if state:audit['pending_end']+=1
    return signals,audit,table

def frozen_digest():
    # Original scratch receipt has LF-separated paragraphs and a final Windows line ending.
    raw=(SRC/'floor_break_protocol.md').read_bytes().replace(b"\r\n",b"\n")
    assert raw.endswith(b"\n")
    digest=sha256(raw[:-1]+b"\r\n").hexdigest()
    assert digest=="bfd6119a1b511143ae4705d27c8577aa2b9241ec4cb767309044c412e2eecbc4"
    return digest


def run():
    terms=load(SRC/'openlot_802_market.json.gz')['products']
    out={}
    for period,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        start=utc_date(date);end=start+864000
        tape,hashes=archives(period,prod);series={s:classify(bars(tape['demo','1m',s],start,end),start,end) for s in ('BTCUSD','ETHUSD')}
        states=Counter();events=[]
        for t in range(start+259200,end,300):
            if t%3600 not in (300,1200,2100):continue
            ts=t-1200
            if any(ts not in table or table[ts]['volume']<=0 for _,_,table in series.values()):states['missing_anchor']+=1;continue
            seen={s:events_[ts] for s,(events_,_,_) in series.items() if ts in events_}
            if not seen:states['no_breakdown']+=1;continue
            ok=all(D(z['room'])>0 for z in seen.values()) and any(D(z['room'])>D('.001335')*(D(z['dest'])+D(z['close'])) for z in seen.values())
            states['qualified' if ok else 'room_veto']+=1
            events.append(dict(t=t,anchors=seen,ok=ok,sides=dict.fromkeys(COINS,-1)))
        assert sum(states.values())==504
        policies={}
        for selector,rows in [('gated',[x for x in events if x['ok']]),('mechanical',events)]:
            policies[selector]={v:{a:evaluate(rows,terms[v],tape,v,a) for a in ('candidate','all_long')} for v in ('demo','production')}
        out[period]=dict(events=events,counts=dict(states),source={s:dict(c) for s,(_,c,_) in series.items()},models=policies,archives=hashes)
    ref,_=catalogue()[5392,"BTCUSD","Reference"]
    original_digest=ref["source_sha256"]
    assert original_digest=="12b74884ad6d19079d6c3ac5e400dfd9850dd3d1a1a68a72d63f4a501e84fd50"
    local=SCRATCH.parent/"openlot-audit"/"5392.md"
    if local.is_file():
        assert sha256(local.read_bytes()).hexdigest()==original_digest
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="verify-",dir=SCRATCH) as tmp:
        new=Path(tmp)/"results.json.gz"
        seal(new,dict(protocol=frozen_digest(),source=original_digest,blocks=out))
        assert load(new)==load(SRC/"floor_break_results.json.gz")

    for label,n in out.items():
        print(label,n['counts'],n['source'])
        for k in ('gated','mechanical'):
            for v,arms in n['models'][k].items():print(k,v,arms['candidate']['account'], 'long',arms['all_long']['account']['terminal_net'])
if __name__=='__main__':run()
