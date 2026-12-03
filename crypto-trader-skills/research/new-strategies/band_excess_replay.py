import gzip,json,sys
from hashlib import sha256
from collections import Counter,deque
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/band-excess5710')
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
    candles=data(tape,begin,end);hist=deque(maxlen=20);changes=[];up=down=last=prev=None;known={}
    for t in range(begin,end,1800):
        if t not in candles:
            hist.clear();changes=[];up=down=last=prev=None;continue
        c,v=candles[t];hist.append((c,v))
        if last is not None:
            u=max(c-last,D(0));d=max(last-c,D(0))
            if up is None:
                changes.append((u,d))
                if len(changes)==14:up,down=[sum(x[i] for x in changes)/14 for i in (0,1)]
            else:up=(13*up+u)/14;down=(13*down+d)/14
        last=c
        if len(hist)<20 or up is None or not (up+down)>0:prev=None;continue
        rsi=100*up/(up+down);mid=sum(x[0] for x in hist)/20
        spread=2*(sum((x[0]-mid)**2 for x in hist)/20).sqrt()
        hi=mid+spread;lo=mid-spread
        side=0
        if v*20>sum(x[1] for x in hist):side=1 if rsi<30 and c<lo else -1 if rsi>70 and c>hi else 0
        if prev is not None:
            event=side!=0 and side!=prev
            edge=(lo if side==1 else hi)
            known[t]=dict(side=side if event else 0,c=str(c),edge=str(edge),rsi=str(rsi),room=str(side*(edge-c)) if event else None)
        prev=side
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
            if not anchors:counts['no_first_excursion']+=1;continue
            sides={x['side'] for x in anchors.values()}
            if len(sides)>1:counts['opposed']+=1;continue
            ok=all(D(x['room'])>0 for x in anchors.values()) and any(D(x['room'])>D('.001335')*(D(x['c'])+D(x['edge'])) for x in anchors.values())
            counts['qualified' if ok else 'insufficient_excess']+=1
            events.append(dict(t=t,anchors=anchors,sides=dict.fromkeys(COINS,sides.pop()),ok=ok))
        assert sum(counts.values())==336
        models={};hits={}
        for typ,es in [('gated',[x for x in events if x['ok']]),('all_first',events)]:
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
    source=catalogue()[5710,"BTCUSD","Reference"][0]["source_sha256"]
    assert source=="a6f3d126bf106fbe6340ee8d4df656a471c2e88f19d5c0f301e900e3a792c18a"
    cached=SCRATCH.parent/"openlot-audit"/"5710.md"
    if cached.exists():assert sha256(cached.read_bytes()).hexdigest()==source
    # The original registration ends in CRLF and otherwise contains LF paragraphs.
    doc=(SRC/"band_excess_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert doc.endswith(b"\n")
    protocol=sha256(doc[:-1]+b"\r\n").hexdigest()
    assert protocol=="167ec3b5bd35e8127845edac7d6f5226a787be3ebf232e957e4308f38c3170d1"
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=SCRATCH,prefix="replay-") as run:
        artifact=Path(run)/"result.json.gz"
        seal(artifact,dict(blocks=blocks,source=source,protocol=protocol))
        assert load(artifact)==load(SRC/"band_excess_results.json.gz")
if __name__=='__main__':run()
