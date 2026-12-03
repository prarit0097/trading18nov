from pathlib import Path
from collections import Counter
from hashlib import sha256
import sys,math
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/tfo-release2931')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,COINS,utc_date
from runner_tranche import bars
from grid_release import load,seal
from openlot_replay import catalogue
from openlot_802_transfer import evaluate

def signals(segments):
    out={};alpha=math.sqrt(8)*math.asin(1)/8;gamma=-math.exp(-2*alpha);delta=2*math.exp(-alpha)*math.cos(alpha);z=2/34
    for group in segments:
        prev=None;sm=[];ms=0;vol=baseline=None;osc0=None;armed=False
        for r in group:
            if r['volume']<=0:
                prev=None;sm=[];ms=0;vol=baseline=None;osc0=None;armed=False;continue
            close=r['close'];high=r['high'];low=r['low'];t=r['openTime']//1000
            s=(1-delta-gamma)*(close+(prev if prev is not None else 0))/2+delta*(sm[-1] if sm else 0)+gamma*(sm[-2] if len(sm)>1 else 0)
            eps=s-sum(sm[-14:])/14;sm.append(s);ms=z*eps*eps+(1-z)*ms;osc=eps/math.sqrt(ms) if ms else 0
            tr=high-low if prev is None else max(high-low,abs(high-prev),abs(low-prev));prev=close
            vol=tr if vol is None else (2*tr+17*vol)/19
            baseline=vol if baseline is None else (2*vol+17*baseline)/19
            if len(sm)>=33 and osc0 is not None and baseline>0:
                if osc>=-.9:armed=False
                elif osc0>=-.9:armed=True
                surprise=vol-baseline;ratio=100*surprise/baseline
                pulse=armed and osc<-.9 and osc0<osc and ratio>3
                out[t]=dict(tfo=osc,prev_tfo=osc0,close=close,atr=vol,baseline=baseline,excess_bp=10000*surprise/close,pulse=pulse)
                if pulse:armed=False
            osc0=osc
    return out

def run():
    terms=load(SRC/'openlot_802_market.json.gz')['products'];out={}
    for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        begin=utc_date(date);end=begin+864000;tape,hs=archives(label,prod)
        states=signals(bars(tape['demo','1m','BTCUSD'],begin,end));counts=Counter();es=[]
        for t in range(begin+259200,end,300):
            if t%3600 not in (300,1200,2100):continue
            x=states.get(t-1200)
            if x is None:counts['unknown_source']+=1;continue
            if not x['pulse']:counts['no_first_pulse']+=1;continue
            ok=x['excess_bp']>26.7;counts['qualified' if ok else 'insufficient_range_surprise']+=1
            es.append(dict(t=t,ok=ok,source=x,sides=dict.fromkeys(COINS,1)))
        assert sum(counts.values())==504
        models={}
        for select,rows in [('gated',[e for e in es if e['ok']]),('mechanical',es)]:
            models[select]={v:{arm:evaluate(rows,terms[v],tape,v,arm) for arm in ('candidate','reversed')} for v in ('demo','production')}
        out[label]=dict(counts=counts,events=es,archive_hashes=hs,models=models)
        print(label,counts,'max excess bp',max((e['source']['excess_bp'] for e in es),default=None))
        for typ,venues in models.items():
            for v,m in venues.items():print(typ,v,m['candidate']['account'],m['reversed']['account']['terminal_net'])
    source=catalogue()[2931,"BTCUSD","Reference"][0]["source_sha256"]
    assert source=="0a1db90475d999dcae11fbe0668ef6995fe9aac4034555458aa5069ec79a89e8"
    cached=SCRATCH.parent/"openlot-audit"/"2931.md"
    if cached.is_file():assert sha256(cached.read_bytes()).hexdigest()==source
    # Restore the registration's final CRLF; its original paragraph separators were LF.
    doc=(SRC/"tfo_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert doc.endswith(b"\n")
    protocol=sha256(doc[:-1]+b"\r\n").hexdigest()
    assert protocol=="9a55c2875f35cf174ff7f3351632c682bcab82ad440cafe4101389e0b460b128"
    SCRATCH.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=SCRATCH,prefix="verify-") as tmp:
        fresh=Path(tmp)/"result.json.gz"
        seal(fresh,dict(blocks=out,source=source,protocol=protocol))
        assert load(fresh)==load(SRC/"tfo_release_results.json.gz")
if __name__=='__main__':run()
