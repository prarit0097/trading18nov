"""Reproduce a fixed, cost-gated DVOL and directional basket study from public receipts."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
import math
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from crosslead_v2 import endpoints, load, outcomes
from crosslead_v2_capture import BLOCKS, ROOT, listed
from basket_replay import CASH, PRODUCTS, SYMBOLS, plan, reserve


PROTOCOL="141592fd21c7f670781480aeb6b65f0b7e20f95bee8b76bf5c57b1d426755d18"
LABELS=("nov11_20","nov22_dec01")
PACK=ROOT/"option_impulse_evidence.json.gz"
REPORT=ROOT/"option_impulse_results.json"
MODES=("candidate","reverse","always_long")
API="https://www.deribit.com/api/v2/public/get_volatility_index_data"


def capture(args):
    label,sym=args
    lo,hi=BLOCKS[label]
    # Last admissible opening label is two hours before block end.
    first,last=lo-7200,hi-7200
    url=API+"?"+urlencode(dict(currency=sym,resolution="3600",start_timestamp=first*1000,end_timestamp=last*1000))
    for retry in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":"TradingResearch/1.0"}),timeout=20) as response:
                raw=response.read()
            break
        except OSError:
            if retry==2: raise
            time.sleep(1+retry)
    payload=json.loads(raw)
    assert "error" not in payload and payload["result"]["continuation"] is None
    return label,sym,dict(url=url,sha256=sha256(raw).hexdigest(),raw=raw.decode())


def indices(label,receipts):
    start,end=BLOCKS[label]
    result={}
    for sym,receipt in receipts.items():
        assert sha256(receipt["raw"].encode()).hexdigest()==receipt["sha256"]
        value=json.loads(receipt["raw"])["result"]
        values={}
        for ms,o,h,l,c in value["data"]:
            t=ms//1000
            assert ms%3600000==0 and start-7200<=t<=end-7200 and t not in values
            assert all(math.isfinite(x) and x>0 for x in (o,h,l,c)) and l<=min(o,c)<=max(o,c)<=h
            values[t]=c
        result[sym]=values
    assert set(result)=={"BTC","ETH"}
    return result


def decision(hour,vol,inputs):
    t=hour+300
    for sym in ("BTC","ETH"):
        if any(k not in vol[sym] for k in (hour-7200,hour-3600)):
            return "missing_dvol",None
    current={s:v[hour-3600] for s,v in vol.items()}
    if any(current[s]<=vol[s][hour-7200] for s in vol):
        return "dvol_not_jointly_rising",None
    if any(v*100/math.sqrt(365*144)<=26.7 for v in current.values()):
        return "implied_move_below_stress",None
    returns={}
    for s in SYMBOLS:
        bars=inputs[s]
        if [bar[0] for bar in bars]!=list(range(t-1860,t-60,60)):
            return "missing_binance",None
        assert all(min(r[1:3])>0 for r in bars)
        returns[s]=bars[-1][2]/bars[0][1]-1
    direction=(sum(returns.values())>0)-(sum(returns.values())<0)
    if direction==0 or any(direction*returns[s]<=0 for s in ("BTCUSD","ETHUSD")):
        return "anchors_disagree",None
    return "signal",direction


def pack():
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    messages={label:{} for label in LABELS}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for label,sym,receipt in pool.map(capture,[(k,s) for k in LABELS for s in ("BTC","ETH")]):
            messages[label][sym]=receipt
    products=json.loads(PRODUCTS.read_bytes())["products"]
    artifact=dict(protocol=PROTOCOL,products=products,markets={},dvol=messages)
    for label in LABELS:
        vol=indices(label,messages[label])
        tapes=load(label,manifest)
        records=[]
        for h in range(*BLOCKS[label],3600):
            t=h+300
            inputs={s:[tapes["BIN:"+s][k][:3] for k in range(t-1860,t-60,60) if k in tapes["BIN:"+s]] for s in SYMBOLS}
            state,_=decision(h,vol,inputs)
            delta={}
            if state=="signal":
                for s in SYMBOLS:
                    for prefix in ("","MARK:"):
                        tape=tapes[prefix+s]
                        delta[prefix+s]=[tape[k] for k in range(t-60,t+601,60) if k in tape]
            records.append(dict(t=t,binance=inputs,delta=delta))
        artifact["markets"][label]=dict(receipts=manifest[label],rows=records)
    buf=gzip.compress(json.dumps(artifact,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    with PACK.open("xb") as f: f.write(buf)


def model(t,sides,tapes,products,account):
    if account["unresolved"]:
        return {"status":"suspended_after_unknown"}
    prior={s:[tapes[s].get(t-60)] for s in SYMBOLS}
    if any(v[0] is None or v[0]["volume"]<=0 for v in prior.values()):
        return {"status":"missing_active_prior"}
    cash=account["cash"]; loss=account["loss"][listed(t+19800)]
    proposal=plan(prior,sides,t,products,cash,loss)
    if proposal is None: return {"status":"planning_veto"}
    if any(not tapes[s].get(t) or tapes[s][t]["volume"]<=0 for s in SYMBOLS):
        return {"status":"missing_active_entry"}
    prices={s:D(str(tapes[s][t]["open"])) for s in SYMBOLS}
    budget=reserve(proposal[0],prices,sides,products,cash,loss)
    if budget is None: return {"status":"opening_margin_or_risk_veto"}
    out=outcomes(tapes,products,t,sides,True)
    if out["net"] is None:
        account["unresolved"]=True
        return dict(status="unknown_exit",budget=budget,outcome=out)
    account["cash"]+=D(str(out["net"]))
    for item in out["legs"].values():
        account["loss"][listed(item["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(item["net"])))
    return dict(status="settled",budget=budget,outcome=out)


def score(label,raw):
    vol=indices(label,raw["dvol"][label]); products=raw["products"]
    accounts={m:dict(cash=CASH,loss=defaultdict(D),unresolved=False) for m in MODES}
    clocks=raw["markets"][label]["rows"]
    assert [r["t"]-300 for r in clocks]==list(range(*BLOCKS[label],3600))
    decisions=[];events=[]
    for r in clocks:
        t=r["t"]; why,side=decision(t-300,vol,r["binance"])
        decisions.append(dict(t=t,status=why,side=side))
        if why!="signal":
            assert not r["delta"]
            continue
        tapes={}
        for s,series in r["delta"].items():
            assert len({v["time"] for v in series})==len(series)
            assert all(t-60<=v["time"]<=t+600 and v["time"]%60==0 for v in series)
            tapes[s]={v["time"]:v for v in series}
        assert set(tapes)=={p+s for p in ("","MARK:") for s in SYMBOLS}
        row=dict(t=t,models={},marks={})
        for name,v in zip(MODES,(side,-side,1)):
            sides=dict.fromkeys(SYMBOLS,v)
            row["models"][name]=model(t,sides,tapes,products,accounts[name])
            row["marks"][name]=endpoints(tapes,products,t,sides)
        events.append(row)
    summaries={}
    for name in MODES:
        vals=[r["models"][name]["outcome"] for r in events if r["models"][name]["status"]=="settled"]
        equity=peak=CASH;worst=D(0)
        for item in vals:
            equity+=D(str(item["net"]));peak=max(peak,equity);worst=max(worst,peak-equity)
        marks=[r["marks"][name] for r in events if r["marks"][name] is not None]
        summaries[name]=dict(statuses=dict(Counter(r["models"][name]["status"] for r in events)),
            realized_model={k:sum(v[k] for v in vals) if vals else None for k in ("net","gross","fee","drag","stress")},
            completed=len(vals),wins=sum(v["net"]>0 for v in vals),max_closed_drawdown_usd=float(worst) if vals else None,
            full_path_known=not accounts[name]["unresolved"],mark_only_n=len(marks),
            mark_only_net=sum(marks) if marks else None,mark_only_wins=sum(v>0 for v in marks))
    start,end=BLOCKS[label]
    required=set(range(start-7200,end-3600,3600))
    shared_hours=set.intersection(*(set(v) for v in vol.values()))
    if label=="nov11_20":
        # Narrower independent public queries check the hole seen in the ten-day request.
        gap=json.loads((ROOT/"option_impulse_gap_check.json").read_bytes())
        for s,item in gap.items():
            assert sha256(item["raw"].encode()).hexdigest()==item["sha256"]
            around={r[0]//1000 for r in json.loads(item["raw"])["result"]["data"]}
            assert required-set(vol[s])=={1795204800} and around=={1795204800+n*3600 for n in (-2,-1,1,2)}
    limit=26.7*math.sqrt(365*144)/100
    # An independent marginal check does not depend on the short-circuit order of the gates.
    joint=[h for h in range(start,end,3600) if h-3600 in shared_hours and h-7200 in shared_hours
           and all(v[h-3600]>v[h-7200] and v[h-3600]>limit for v in vol.values())]
    assert all(r["t"]-300 in joint for r in events)
    return dict(dvol_coverage={s:len(v) for s,v in vol.items()},required_unique_hours=len(required),
                maximum_joint_10m_scale_bp=max(min(v[k] for v in vol.values())*100/math.sqrt(365*144) for k in shared_hours if start-3600<=k<=end-7200),
                eligible_volatility_regime_clocks=joint,annualized_threshold=limit,
                counts=dict(Counter(r["status"] for r in decisions)),models=summaries,decisions=decisions,events=events)


if __name__=="__main__":
    assert sha256((ROOT/"option_impulse_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    if "--collect" in sys.argv: pack()
    buf=PACK.read_bytes(); raw=json.loads(gzip.decompress(buf)); assert raw["protocol"]==PROTOCOL
    result=dict(protocol=PROTOCOL,source_sha256=sha256(buf).hexdigest(),blocks={k:score(k,raw) for k in LABELS},orders=0,account_pnl=None)
    if "--publish" in sys.argv:
        REPORT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    elif REPORT.exists():
        assert result==json.loads(REPORT.read_bytes())
    for label,block in result["blocks"].items(): print(label,block["dvol_coverage"],block["counts"],block["models"])
