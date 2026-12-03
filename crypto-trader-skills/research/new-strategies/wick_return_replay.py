from pathlib import Path
from collections import Counter
from statistics import mean
from hashlib import sha256
import sys
from tempfile import TemporaryDirectory
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/wick-return4181')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,COINS,utc_date
from runner_tranche import bars
from grid_release import load,seal
from openlot_replay import catalogue
from openlot_802_transfer import evaluate
def classify(segments):
 out={}
 for seg in segments:
    d=1;long=short=prev=atr=None;seed=[]
    for r in seg:
        if not r['volume']>0:
            d=1;long=short=prev=atr=None;seed=[];continue
        h,l,c,o=(r[k] for k in ('high','low','close','open'));t=r['openTime']//1000
        tr=h-l if prev is None else max(h-l,abs(h-prev['close']),abs(l-prev['close']));prior=prev;prev=r
        if atr is None:
            seed.append(tr)
            if len(seed)<22:continue
            atr=mean(seed)
        else:atr=(21*atr+tr)/22
        bottom=(h+l)/2-3*atr;top=(h+l)/2+3*atr
        prevlong=bottom if long is None else long
        prevshort=top if short is None else short
        flat=h==l==c==o
        long=prevlong if flat or bottom<=0 else max(bottom,prevlong) if prior['low']>prevlong else bottom
        short=prevshort if flat or top<=0 else min(top,prevshort) if prior['high']<prevshort else top
        new=1 if d==-1 and h>prevshort else -1 if d==1 and l<prevlong else d
        out[t]=None
        if new!=d:
            stop=prevlong if d==1 else prevshort;wick=l if d==1 else h
            out[t]=dict(fade=d,original=new,stop=stop,wick=wick,close=c,reject=(d*(c-stop)>0),room=d*(c-wick),bp=10000*d*(c-wick)/((c+wick)/2))
        d=new
 return out
def run():
 terms=load(SRC/'openlot_802_market.json.gz')['products'];out={}
 for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
    begin=utc_date(date);end=begin+864000;tape,hs=archives(label,prod)
    signals={s:classify(bars(tape['demo','1m',s],begin,end)) for s in ('BTCUSD','ETHUSD')};counts=Counter();obs=[];allflip=[];rejected=[]
    for t in range(begin+259200,end,300):
        if t%3600 not in (300,1200,2100):continue
        k=t-1200
        if any(k not in sy for sy in signals.values()):counts['unknown_source']+=1;continue
        a={s:sy[k] for s,sy in signals.items() if sy[k]}
        if not a:counts['no_wick_flip']+=1;continue
        dirs={x['original'] for x in a.values()}
        yes=all(x['reject'] for x in a.values())
        if len(dirs)==1:allflip.append(dict(t=t,anchors=a,sides=dict.fromkeys(COINS,next(iter(dirs)))))
        if not yes:
            verdict='mixed_close_support' if any(x['reject'] for x in a.values()) else 'close_confirmed_or_equal'
        elif len(dirs)>1:verdict='opposed_anchors'
        else:
            event=dict(t=t,anchors=a,sides=dict.fromkeys(COINS,-next(iter(dirs))))
            rejected.append(event);verdict='qualified' if any(x['room']>.001335*(x['close']+x['wick']) for x in a.values()) else 'small_wick'
        counts[verdict]+=1;obs.append(dict(t=t,anchors=a,verdict=verdict))
    assert sum(counts.values())==504
    admitted={x['t'] for x in obs if x['verdict']=='qualified'}
    models={}
    for arm,es in [('gated',[x for x in rejected if x['t'] in admitted]),('all_rejected',rejected),('all_original',allflip)]:
        models[arm]={v:{p:evaluate(es,terms[v],tape,v,p) for p in ('candidate','reversed','all_long')} for v in ('demo','production')}
    out[label]=dict(counts=counts,events=obs,models=models,archive_hashes=hs)
    print(label,counts)
    for k,vs in models.items():
        for v,arms in vs.items():
            x=arms['candidate'];print(k,v,x['account']['terminal_net'],x['standalone']['closed'],x['standalone']['wins'],x['standalone']['totals']['net'],x['standalone']['totals']['stress'],arms['reversed']['standalone']['totals']['net'])
 source=catalogue()[4181,"BTCUSD","Reference"][0]["source_sha256"]
 assert source=="c97960af9afaf80a142fa521969760870d77331c21e4a719fe04718da14680cb"
 cached=SCRATCH.parent/"openlot-audit"/"4181.md"
 if cached.is_file():assert sha256(cached.read_bytes()).hexdigest()==source
 doc=(SRC/"wick_return_protocol.md").read_bytes().replace(b"\r\n",b"\n")
 assert doc.endswith(b"\n")
 # The scratch registration contained LF paragraphs and a Windows final newline.
 protocol=sha256(doc[:-1]+b"\r\n").hexdigest()
 assert protocol=="91d0565aa9d23b21bdcd9baadea444a9cb8389c688ec86ffca8a0a89a5e17233"
 SCRATCH.mkdir(parents=True,exist_ok=True)
 with TemporaryDirectory(dir=SCRATCH,prefix="verify-") as tmp:
    fresh=Path(tmp)/"result.json.gz"
    seal(fresh,dict(blocks=out,source=source,protocol=protocol))
    assert load(fresh)==load(SRC/"wick_return_results.json.gz")
if __name__=='__main__':run()
