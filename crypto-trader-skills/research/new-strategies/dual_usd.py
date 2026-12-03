"""An embargoed four-coin test against local-USD and FX-converted external price references."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from statistics import median

from account_edge_replay import alternatives,modeled
from basket_replay import CASH,PRODUCTS,SYMBOLS,plan,reserve
from crosslead_v2 import load,endpoints
from crosslead_v2_capture import listed,ROOT
from depth_replenishment import UNITS
from dual_usd_capture import BLOCKS,DEST
from lag_response import KEYS,clocks

INPUT=ROOT/"dual_usd_inputs.json.gz"
RESULT=ROOT/"dual_usd_results.json"
DOLLAR_HURDLE=D(".00267")


def remaining(prices,targets,sides):
    each={s:(targets[s]-prices[s])*sides[s] for s in SYMBOLS}
    edge=sum(UNITS[s]*each[s]/2 for s in SYMBOLS)
    hurdle=sum(UNITS[s]*prices[s]*DOLLAR_HURDLE for s in SYMBOLS)
    return all(v>0 for v in each.values()) and edge>hurdle


def signal(t,spot,external,delta):
    a=t-600
    times=list(range(a-1800,a+1,300))
    refs={}
    sides={};last={}
    for s in SYMBOLS:
        ratios=[[],[]]
        for ts in times:
            coin=spot[s[:-3]+"-USD"].get(ts);fx=spot["USDT-USD"].get(ts)
            other=external[s].get(ts+240);anchor=delta["MARK:"+s].get(ts+240)
            if not coin or not fx or coin[2]<=0 or fx[2]<=0 or not other or not anchor:return "missing_reference",None
            usd=D(str(coin[1]));converted=D(str(other[2]))*D(str(fx[1]))
            mark=D(str(anchor["close"]))
            if min(mark,usd,converted)<=0:raise ValueError("Nonpositive reference")
            if ts<a:
                ratios[0].append(mark/usd);ratios[1].append(mark/converted)
        trade=delta[s].get(a+240)
        if not trade or trade["volume"]<=0:return "inactive_feature_close",None
        last[s]=D(str(trade["close"]))
        p=median(ratios[0])*usd
        q=median(ratios[1])*converted
        if (p-last[s])*(q-last[s])<=0:return "reference_disagreement",None
        sides[s]=1 if p>last[s] else -1
        refs[s]=min(p,q) if sides[s]>0 else max(p,q)
    if not remaining(last,refs,sides):return "cost",None
    return "signal",(sides,refs)


def capture():
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    spot=json.loads(gzip.decompress(DEST.read_bytes()))["blocks"]
    result={}
    for label in BLOCKS:
        raw=load(label,manifest)
        assets={s:raw["BIN:"+s] for s in SYMBOLS}
        cb={p:{row[0]:row for row in rows} for p,rows in spot[label].items()}
        ts=clocks(label)
        features={k for t in ts for k in range(t-2160,t-359,300)}
        market=set(features)
        for t in ts:
            if signal(t,cb,assets,raw)[1]:market.update(range(t-60,t+601,60))
        result[label]=dict(external={s:[assets[s][k] for k in sorted(features) if k in assets[s]] for s in SYMBOLS},
            delta={s:[[raw[s][k][c] for c in KEYS] for k in sorted(market) if k in raw[s]]
                   for s in (*SYMBOLS,*("MARK:"+s for s in SYMBOLS))})
    buf=gzip.compress(json.dumps(result,separators=(",",":")).encode(),mtime=0)
    if INPUT.exists():assert INPUT.read_bytes()==buf
    else:INPUT.write_bytes(buf)


def trade(t,delta,products,sides,targets,cash,loss):
    history={s:[delta[s].get(t-60)] for s in SYMBOLS}
    if any(not r[0] or r[0]["volume"]<=0 for r in history.values()):return dict(status="inactive_prior")
    orders=plan(history,sides,t,products,cash,loss)
    if not orders:return dict(status="planning_veto")
    bars={s:delta[s].get(t) for s in SYMBOLS}
    if any(not v or v["volume"]<3 for v in bars.values()):return dict(status="unpriced_entry")
    px={s:D(str(v["open"])) for s,v in bars.items()}
    if reserve(orders[0],px,sides,products,cash,loss) is None:return dict(status="reserve_veto")
    if not remaining(px,targets,sides):return dict(status="entry_cost_or_direction_veto")
    models={k:modeled(delta,products,t,d) for k,d in alternatives(sides).items()}
    return dict(status="priced" if models["candidate"]["net"] is not None else "unknown_exit",models=models)


def block(label,source,spot,products):
    delta={s:{r[0]:dict(zip(KEYS,r)) for r in rows} for s,rows in source["delta"].items()}
    external={s:{r[0]:r for r in v} for s,v in source["external"].items()}
    cb={s:{r[0]:r for r in v} for s,v in spot.items()}
    counts=Counter();events=[];loss=defaultdict(D);cash=CASH;suspended=False
    for t in clocks(label):
        status,proposal=signal(t,cb,external,delta);counts[status]+=1
        if not proposal:continue
        sides,refs=proposal
        fixed=trade(t,delta,products,sides,refs,CASH,D(0))
        active=dict(status="suspended") if suspended else trade(t,delta,products,sides,refs,cash,loss[listed(t+19800)])
        if active["status"]=="unknown_exit":suspended=True
        if active["status"]=="priced":
            m=active["models"]["candidate"];cash+=D(str(m["net"]))
            for leg in m["legs"].values():loss[listed(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
        marks=endpoints(delta,products,t,sides)
        events.append(dict(t=t,sides=sides,targets={s:str(v) for s,v in refs.items()},standalone=fixed,account=active,mark=marks))
    result={}
    for group in ("standalone","account"):
        stats={}
        for arm in ("candidate","long","mirror"):
            v=[r[group]["models"][arm] for r in events if "models" in r[group] and r[group]["models"][arm]["net"] is not None]
            stats[arm]=dict(priced=len(v),wins=sum(w["net"]>0 for w in v),
                **{k:sum(w[k] for w in v) if v else None for k in ("gross","fee","drag","net","stress")})
        result[group]=dict(counts=Counter(r[group]["status"] for r in events),arms=stats)
    marks=[r["mark"] for r in events if r["mark"] is not None]
    return dict(scheduled=sum(counts.values()),counts=counts,events=events,summary=result,
                marked=len(marks),positive_marks=sum(v>0 for v in marks),net_marks=sum(marks) if marks else None,
                account_net=None if suspended else str(cash-CASH))


if __name__=="__main__":
    import sys
    if "--capture" in sys.argv:capture()
    sb=DEST.read_bytes();raw=INPUT.read_bytes()
    spot=json.loads(gzip.decompress(sb))["blocks"];data=json.loads(gzip.decompress(raw))
    products=json.loads(PRODUCTS.read_bytes())["products"]
    out=dict(spot_sha256=sha256(sb).hexdigest(),market_sha256=sha256(raw).hexdigest(),
             blocks={k:block(k,d,spot[k],products) for k,d in data.items()},orders=0)
    if "--write" in sys.argv:RESULT.write_text(json.dumps(out,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    assert json.loads(RESULT.read_bytes())==out
    for k,b in out["blocks"].items():print(k,b["counts"],b["summary"]["standalone"],b["account_net"])
