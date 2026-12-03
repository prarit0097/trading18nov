"""Independent UTC, public HTTP, exact regime and model-gate audit for the precommitted dates."""
from fractions import Fraction as F
from hashlib import sha256
from math import isclose
from pathlib import Path
from urllib.parse import parse_qs,urlparse
import gzip,json,sys

from aligned_pair_checks import provider_bounds
from market_runs_forward import FOLDER,SLOTS,ROOT,OUT,read,replay
from market_runs_history_audit import CONTRACTS,REGIMES,SYMBOLS,label
from seasonal_room import save


def payloads(pages,local):
    blobs={}
    for req in pages:
        if "http_sha256" in req and req["http_sha256"] not in blobs:
            h=req["http_sha256"];buf=gzip.decompress((local/(h+".gz")).read_bytes())
            assert sha256(buf).hexdigest()==h
            blobs[h]=buf.decode("utf8")
    return blobs


def tapes(pages,blobs,syms,first,last):
    assert len(pages)==len(syms) and set(r["symbol"] for r in pages)==set(syms)
    out={}
    for r in pages:
        url=urlparse(r["url"]);query=parse_qs(url.query);s=r["symbol"]
        assert url.scheme=="https" and url.hostname=="cdn-ind.testnet.deltaex.org" and url.path=="/v2/history/candles"
        assert query==dict(resolution=["5m"],start=[str(first)],end=[str(last)],symbol=[s])
        assert r["start"][0]<=r["finish"][0] and r["start"][1]<=r["finish"][1]
        if "error" in r:
            assert not r["rows"];out[s]={};continue
        data=blobs[r["http_sha256"]];assert sha256(data.encode()).hexdigest()==r["http_sha256"]
        wire=json.loads(data,parse_float=F);assert wire["success"]
        raw=[z for z in wire["result"] if first<=z["time"]<=last]
        selected=[z for z in json.loads(data)["result"] if first<=z["time"]<=last]
        assert selected==r["rows"] and all(z["time"]%300==0 for z in raw)
        out[s]={z["time"]:z for z in raw};assert len(out[s])==len(raw)
    return out


def verify(t,result,blobs):
    w=result["witness"];s=result["seal"];ref=w["reg"]["registered"]
    assert w["reg"]["slot"]==t and w["reg"]["protocol"]==result["protocol"] and w["reg"]["history_sha256"]==sha256(OUT.read_bytes()).hexdigest()
    ended=s["saved"][0]
    body=json.dumps(w,sort_keys=True,allow_nan=False)+"\n"
    assert sha256(body.encode()).hexdigest()==s["sha256"]
    assert ref[0]<=min(r["start"][0] for r in w["pages"])<=max(r["finish"][0] for r in w["pages"])<=ended
    for clock in [s["saved"],*[v for r in w["pages"] for v in (r["start"],r["finish"])]]:
        assert abs((clock[0]-ref[0])-(clock[1]-ref[1]))<=10**7
    try:
        _,upper=provider_bounds(w["probe"],ref,t,True)
        earliest=(F(t)-F(ended,10**9)-upper/1000)
    except (AssertionError,KeyError,ValueError):
        earliest=None
    assert bool(earliest is not None and earliest>0)==result["timely"]
    keys=tuple("MARK:"+s for s in SYMBOLS)
    inputs=tapes(w["pages"],blobs,keys,t-7800,t-600)
    observed,sign,_,terms=label(t,inputs)
    forecast=result["rules"];assert forecast==w["rule"] and forecast["stage"]==observed
    if terms:
        assert all(forecast[k]==v for k,v in terms.items())
    if observed in REGIMES:
        assert sign==forecast["side"]
        hist=json.loads(gzip.decompress(OUT.read_bytes()),parse_float=F)["final_day_bank"][observed]
        assert len(hist)==forecast["prior_days"] and all((int(k)+1)*86400<=t for k in hist)
        now=[F(inputs[key][t-600]["close"]) for key in keys]
        av=[sum(row[i] for row in hist.values())/len(hist) for i in range(4)]
        g=sum(n*q*v for n,q,v in zip(now,CONTRACTS,av))
        c=F(1335,1000000)*sum(q*n*(2+sign*v) for q,n,v in zip(CONTRACTS,now,av))
        assert isclose(float(g),forecast["expected_move"],abs_tol=1e-10)
        assert isclose(float(c),forecast["stressed_turn_cost"],abs_tol=1e-10)
        assert (forecast["admission"]=="signal")==(g>c and min(1+sign*v for v in av)>0)
    else:assert forecast["admission"]=="no_regime"
    proof=dict(t=t,clock_margin_s=float(earliest) if earliest is not None else None,mark_rows=sum(len(v) for v in inputs.values()),
               stage=observed,admission=forecast["admission"],prior_verified=bool(result["timely"]))
    if "endpoint" not in result:return proof
    ep=result["endpoint"]
    market=tapes(ep,blobs,tuple(SYMBOLS)+keys,t-300,t+600)
    low,_=provider_bounds(w["probe"],ref,t+900,True)
    assert min(F(r["start"][0],10**9) for r in ep)+low/1000>t+900
    valid=all(t in market[k] and t+600 in market[k] for k in keys)
    assert valid==result["received_after_deadline"]
    if "side" in forecast and valid and result["timely"]:
        for arm,d in (("candidate",sign),("reverse",-sign),("long",1)):
            start=[F(market[k][t]["open"]) for k in keys];end=[F(market[k][t+600]["open"]) for k in keys]
            gross=sum(d*q*(b-a) for q,a,b in zip(CONTRACTS,start,end));turn=sum(q*(a+b) for q,a,b in zip(CONTRACTS,start,end))
            net=gross-F(89,100000)*turn
            assert isclose(float(net),result["markout"][arm]["net"],abs_tol=1e-9)
    if forecast["admission"]!="signal":assert result["protected"] is None
    return dict(proof,terminal_mark_pairs=sum(t in market[k] and t+600 in market[k] for k in keys))


def audit(t):
    assert t in SLOTS
    f=FOLDER/str(t)
    p=ROOT/f"market_runs_forward_{t}.json.gz";archive=ROOT/f"market_runs_forward_{t}_http.json.gz"
    early=ROOT/f"market_runs_forward_{t}_witness.json.gz"
    if p.exists():result=json.loads(gzip.decompress(p.read_bytes()))
    elif (f/"outcome.json").exists():result=replay(t)
    elif early.exists():
        saved=json.loads(gzip.decompress(early.read_bytes()))
        assert saved["status"]=="pre_entry_decision" and saved["slot"]==t
        result=saved["result"]
    else:
        w=read(f/"decision.json");report=replay(t)
        result=dict(witness=w,seal=read(f/"decision_seal.json"),protocol=w["reg"]["protocol"],
                    timely=report["timely"],rules=report["rule"])
    if archive.exists():blobs=json.loads(gzip.decompress(archive.read_bytes()))
    elif early.exists() and "endpoint" not in result:
        blobs=json.loads(gzip.decompress(early.read_bytes()))["http"]
    else:
        blobs=payloads(result["witness"]["pages"]+result.get("endpoint",[]),FOLDER/"raw")
        if "endpoint" in result:save(archive,blobs)
    proof=verify(t,result,blobs)
    cut={k:result[k] for k in ("witness","seal","protocol","timely","rules")}
    inputs={page["http_sha256"]:blobs[page["http_sha256"]] for page in result["witness"]["pages"] if "http_sha256" in page}
    partial=dict(status="pre_entry_decision",slot=t,result=cut,http=inputs,proof={k:v for k,v in proof.items() if k!="terminal_mark_pairs"})
    if early.exists():assert json.loads(gzip.decompress(early.read_bytes()))==partial
    else:save(early,partial)
    print(proof,flush=True)


if __name__=="__main__":audit(int(sys.argv[1]))
