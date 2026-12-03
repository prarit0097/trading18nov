from pathlib import Path
from collections import Counter,deque
from statistics import mean
from hashlib import sha256
import sys,math
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/divergent-add4530')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,COINS,utc_date
from grid_release import load,seal
from openlot_replay import catalogue
from openlot_802_transfer import evaluate
def classify(tape,t0,end):
    rows={};price=deque(maxlen=21)
    def empty():return deque(maxlen=3),deque(maxlen=3),None,None,None,None
    st,ks,a,b,first,seq=empty()
    for t in range(t0,end,1800):
        mm=[tape.get(j) for j in range(t,t+1800,60)]
        act=[r for r in mm if r and r['volume']>0]
        if not all(mm) or not act:
            price.clear();st,ks,a,b,first,seq=empty();continue
        c=act[-1]['close'];price.append((max(x['high'] for x in act),min(x['low'] for x in act)))
        if len(price)<21:continue
        hi=max(x[0] for x in price);lo=min(x[1] for x in price)
        if hi==lo:st,ks,a,b,first,seq=empty();continue
        st.append(100*(c-lo)/(hi-lo))
        if len(st)<3:continue
        k=mean(st);ks.append(k)
        if len(ks)<3:continue
        d=mean(ks);old,oldb=a,b;v=(k+d)/2;a=v if a is None else (a+v)/2;b=a if b is None else (a+b)/2
        if old is None:continue
        side=1 if old<oldb and a>b and b<20 else -1 if old>oldb and a<b and b>80 else 0
        if first and (b>80 if first['side']==1 else b<20):first=seq=None
        record=None
        if side:
            if not first or first['side']!=side:
                first=dict(t=t,side=side,close=c,b=b);seq=1
            else:seq+=1
            record=dict(ordinal=seq,side=side,first=first,close=c,b=b,room=side*(first['close']-c),osc_change=side*(b-first['b']))
        rows[t]=record
    return rows
def run():
    terms=load(SRC/'openlot_802_market.json.gz')['products'];out={}
    for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        begin=utc_date(date);end=begin+864000;tape,hs=archives(label,prod)
        states={s:classify(tape['demo','1m',s],begin,end) for s in ('BTCUSD','ETHUSD')}
        counts={x:Counter() for x in ('first','second')};rows={x:[] for x in counts}
        for t in range(begin+259500,end,1800):
            k=t-2100
            for which,number in [('first',1),('second',2)]:
                cs=counts[which]
                if any(k not in m for m in states.values()):cs['unknown_source']+=1;continue
                anchors={s:m[k] for s,m in states.items() if m[k] and m[k]['ordinal']==number}
                if not anchors:cs['absent']+=1;continue
                side={x['side'] for x in anchors.values()}
                if len(side)>1:cs['conflicted']+=1;continue
                favorable=all(x['room']>0 and x['osc_change']>0 for x in anchors.values())
                large=any(x['room']>.001335*(x['close']+x['first']['close']) for x in anchors.values())
                ok=which=='first' or favorable and large
                cs['selected' if ok else 'divergence_failed' if not favorable else 'room_failed']+=1
                rows[which].append(dict(t=t,ok=ok,anchors=anchors,sides=dict.fromkeys(COINS,side.pop())))
        assert all(sum(x.values())==336 for x in counts.values())
        models={}
        for which,items in [('first',rows['first']),('second',rows['second']),('gated',[e for e in rows['second'] if e['ok']])]:
            models[which]={v:{a:evaluate(items,terms[v],tape,v,a) for a in ('candidate','reversed','all_long')} for v in ('demo','production')}
        out[label]=dict(counts=counts,events=rows,models=models,archive_hashes=hs)
        print(label,counts)
        for which,vs in models.items():
            for v,arms in vs.items():
                x=arms['candidate'];print(which,v,x['account']['statuses'],x['account']['terminal_net'],x['standalone']['closed'],x['standalone']['wins'],x['standalone']['totals']['net'],x['standalone']['totals']['stress'],arms['reversed']['standalone']['totals']['net'])
    source=catalogue()[4530,"BTCUSD","Reference"][0]["source_sha256"]
    assert source=="6e30ab28e1a38e0b2533522927e8e4b48d83640c5818dbcca4709f007ae6faae"
    cached=SCRATCH.parent/"openlot-audit"/"4530.md"
    if cached.exists():assert sha256(cached.read_bytes()).hexdigest()==source
    # Original registration has LF paragraphs and a Windows final newline.
    doc=(SRC/"divergent_add_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert doc.endswith(b"\n")
    protocol=sha256(doc[:-1]+b"\r\n").hexdigest()
    assert protocol=="bd7632bc03cc6b63503a0b3875552f5834ed6cc209796969b645cd146545b6f0"
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=SCRATCH,prefix="verify-") as tmp:
        fresh=Path(tmp)/"result.json.gz"
        seal(fresh,dict(blocks=out,source=source,protocol=protocol))
        assert load(fresh)==load(SRC/"divergent_add_results.json.gz")
if __name__=='__main__':run()
