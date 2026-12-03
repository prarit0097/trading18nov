"""Score the predeclared quarterly-minus-perpetual impulse on both Delta venues."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
import json
from math import isfinite

from basket_replay import CASH
from calendar_impulse_capture import BLOCKS,KEYS,NAMES,PACK,PROTO,ROOT,S,clock_grid,digest,freeze,prediction,serial
from crosslead_v2 import endpoints
from lag_response import trial

RESULT=ROOT/"calendar_impulse_results.json.gz"


def tape(rows):
    out={}
    for s in NAMES:
        series={}
        for r in rows.get(s,[]):
            t,o,h,l,c,v=r
            assert t%60==0 and t not in series and 0<l<=min(o,c)<=max(o,c)<=h
            assert all(isfinite(x) for x in r) and v>=0 and int(v)==v
            series[t]=dict(zip(KEYS,r))
        out[s]=series
    return out


def attempt(t,series,meta,direction,cash,day):
    sides=dict.fromkeys(S,direction)
    result=trial(t,series,meta,sides,cash,day)
    support=result.pop("models",{}).get("candidate")
    if support is not None:result["model"]=support
    return result


def totals(rows):
    priced=[r["model"] for r in rows if r["status"]=="settled"]
    return dict(counts=dict(Counter(r["status"] for r in rows)),n=len(priced),wins=sum(m["net"]>0 for m in priced),
                **{k:sum(m[k] for m in priced) if priced else None for k in ("gross","net","fee","drag","stress")})


def evaluate(signals,series,meta):
    cash=peak=CASH;dd=D(0);suspended=False;loss=defaultdict(D);events=[]
    for t,side in signals:
        day=(t+19800)//86400
        by={v:attempt(t,series,meta,v,CASH,D(0)) for v in (1,-1)}
        refs={k:by[v] for k,v in (("candidate",side),("reverse",-side),("long",1))}
        if suspended:account=dict(status="suspended")
        elif cash==CASH and loss[day]==0:account=by[side]
        else:account=attempt(t,series,meta,side,cash,loss[day])
        if account["status"]=="unknown_exit":suspended=True
        if account["status"]=="settled":
            q=account["model"];cash+=D(str(q["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for leg in q["legs"].values():
                loss[(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
        marks={v:endpoints(series,meta,t,dict.fromkeys(S,v)) for v in (1,-1)}
        events.append(dict(t=t,direction=side,standalone=refs,account=account,
                           marks={k:marks[v] for k,v in (("candidate",side),("reverse",-side),("long",1))}))
    summary={k:totals([r["standalone"][k] for r in events]) for k in ("candidate","long","reverse")}
    pairs={}
    for k in ("long","reverse"):
        shared=[r["standalone"] for r in events if all(r["standalone"][v]["status"]=="settled" for v in ("candidate",k))]
        pairs[k]=dict(n=len(shared),candidate=sum(r["candidate"]["model"]["net"] for r in shared) if shared else None,
                      control=sum(r[k]["model"]["net"] for r in shared) if shared else None)
    e=totals([r["account"] for r in events]);e.update(terminal_net=None if suspended else float(cash-CASH),
        terminal_drawdown=None if suspended else float(dd),observed_drawdown=float(dd) if e["n"] else None)
    marks={}
    for k in ("candidate","long","reverse"):
        xs=[r["marks"][k] for r in events if r["marks"][k] is not None]
        marks[k]=dict(n=len(xs),wins=sum(v>0 for v in xs),net=sum(xs) if xs else None)
    return dict(events=events,standalone=summary,paired=pairs,account=e,marks=marks)


def replay(pack):
    assert pack["protocol"]==PROTO and set(pack["blocks"])==set(BLOCKS)
    result={}
    for label,(first,days,expiry) in BLOCKS.items():
        record=pack["blocks"][label]
        external={s:{r[0]:r for r in bars} for s,bars in record["binance"].items()}
        counts=Counter();calls=[];evidence=[]
        for t in clock_grid(first,days):
            why,side,anchors=prediction(t,external,expiry)
            counts[why]+=1
            if side:
                calls.append((t,side));evidence.append(dict(t=t,side=side,anchors=anchors))
        b=dict(counts=counts,signals=evidence)
        for venue in ("demo","production"):
            b[venue]=evaluate(calls,tape(record[venue]["series"]),pack["products"][venue])
        result[label]=b
    return result


def main():
    freeze();src=PACK.read_bytes();pack=json.loads(gzip.decompress(src))
    data=dict(input_sha256=digest(src),protocol=PROTO,blocks=replay(pack),orders=0)
    buf=gzip.compress(serial(data),mtime=0)
    if RESULT.exists():assert buf==RESULT.read_bytes()
    else:RESULT.write_bytes(buf)
    for label,b in data["blocks"].items():
        print(label,b["counts"],flush=True)
        for venue in ("production","demo"):
            q=b[venue];print(venue,q["standalone"]["candidate"],q["paired"],q["account"],q["marks"]["candidate"])
    print(digest(buf),len(buf))


if __name__=="__main__":main()

