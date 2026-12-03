"""Compare three frozen publication delays using official native five-second candle replies."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
PROTO="7f01188c585af608e99fd24fcffdb1a4ce8bce7498a3481fcacf54bfabadfa1e"
VINTAGE="fe735e712c0f8896fb6bdaa0cace4a7073f8c0448b8964e14478359fe7ef8f6a"
PACK=ROOT/"inflation_latency_market.json.gz"
RESULT=ROOT/"inflation_latency_results.json"
DIR=Path("F:/Trade-research-scratch/inflation_latency")
HOST={"demo":"https://cdn-ind.testnet.deltaex.org/v2","production":"https://api.india.delta.exchange/v2"}
S=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
NAMES=S+tuple("MARK:"+s for s in S)
DELAYS=(5,30,60)
CONTROL=1795442700
ERROR_MESSAGE="5s resolution is supported only for BTCUSD, ETHUSD"


def digest(data):return sha256(data).hexdigest()


def encoded(data):return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def freeze():
    assert digest((ROOT/"inflation_latency_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO
    src=(ROOT/"inflation_vintage_events.json").read_bytes()
    assert digest(src.replace(b"\r\n",b"\n"))==VINTAGE
    return [r for r in json.loads(src)["events"] if r["side"] in (1,-1)]


def get(job):
    venue,s,t=job
    url=HOST[venue]+"/history/candles?"+urlencode(dict(symbol=s,resolution="5s",start=t,end=t+664))
    path=DIR/(digest(url.encode())+".gz")
    if not path.exists():
        for attempt in range(4):
            try:
                with urlopen(url,timeout=18) as f:body=f.read();code=f.status
                break
            except HTTPError as e:
                body=e.read();code=e.code
                if (e.code<500 and e.code!=429) or attempt==3:break
            except OSError:
                if attempt==3:raise
            time.sleep(attempt+1)
        msg=dict(venue=venue,symbol=s,start=t,url=url,http=code,raw=body.decode(),sha256=digest(body))
        path.write_bytes(gzip.compress(encoded(msg),mtime=0))
    msg=json.loads(gzip.decompress(path.read_bytes()))
    assert msg["url"]==url and digest(msg["raw"].encode())==msg["sha256"]
    return msg


def restrict(r):
    if r["http"]!=400:return False
    body=json.loads(r["raw"])
    return any(e.get("message")==ERROR_MESSAGE for e in body.get("error",{}).get("context",{}).get("schema_errors",[]))


def capture():
    events=freeze();DIR.mkdir(exist_ok=True,parents=True)
    years={r["release_date"][:4] for r in events}
    probes=sorted({min(r["t"] for r in events if r["release_date"].startswith(y)) for y in years}|{CONTROL})
    seed=[(v,s,t) for v in HOST for s in NAMES for t in probes]
    with ThreadPoolExecutor(6) as pool:
        first=list(pool.map(get,seed))
        allowed={(v,s) for v in HOST for s in NAMES if any(not restrict(r) for r in first if r["venue"]==v and r["symbol"]==s)}
        jobs=[(v,s,e["t"]) for v,s in sorted(allowed) for e in events if e["t"] not in probes]
        rest=list(pool.map(get,jobs))
    archived=json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    obj=dict(protocol=PROTO,events=[dict(t=r["t"],side=r["side"],date=r["release_date"]) for r in events],probes=probes,
             original_vintage=VINTAGE,products={v:archived[v+"_products"] for v in HOST},receipts=first+rest)
    buf=gzip.compress(encoded(obj),mtime=0)
    if PACK.exists():assert buf==PACK.read_bytes()
    else:PACK.write_bytes(buf)


def series(r):
    if r["http"]!=200:return None
    data=json.loads(r["raw"]);assert data["success"] is True
    out={};s=r["symbol"];t=r["start"]
    for row in data["result"]:
        u=row["time"];o,h,l,c=[row[k] for k in ("open","high","low","close")]
        assert u%5==0 and t<=u<=t+660 and u not in out and 0<l<=min(o,c)<=max(o,c)<=h
        v=row.get("volume")
        if not s.startswith("MARK:"):assert v is not None and isfinite(v) and v>=0 and v==int(v)
        out[u]=[D(str(o)),v]
    return out


def price(ref,t,lag,sym,meta):
    if ref is None:return dict(state="unsupported_carried")
    if restrict(ref):return dict(state="unsupported_direct")
    seq=series(ref)
    if seq is None:return dict(state="other_request_error")
    if not seq:return dict(state="empty_history")
    u=seq.get(t+lag);v=seq.get(t+lag+600)
    if u is None or v is None:return dict(state="missing_endpoint_bar",entry_available=u is not None,exit_available=v is not None)
    quoted=sym.startswith("MARK:")
    if not quoted and min(u[1],v[1])<3:return dict(state="insufficient_volume",entry_volume=u[1],exit_volume=v[1])
    a,b=u[0],v[0];tick=D(meta[sym.removeprefix("MARK:")]["tick_size"])
    return dict(state="priced",entry=str(a),exit=str(b),entry_volume=u[1],exit_volume=v[1],
                ticks_aligned=bool(a%tick==0 and b%tick==0))


def economics(prices,direction,meta):
    if not prices or any(p["state"]!="priced" for p in prices.values()):return None
    gross=turn=D(0)
    for sym,p in prices.items():
        q=3*D(meta[sym.removeprefix("MARK:")]["contract_value"])
        a,b=D(p["entry"]),D(p["exit"]);gross+=q*direction*(b-a);turn+=q*(a+b)
    fees=turn*D(".00059");slip=turn*D(".00030")
    return dict(gross=float(gross),fee=float(fees),drag=float(slip),net=float(gross-fees-slip),stress=float(gross-D("1.5")*(fees+slip)))


def summary(items):
    keep=[q for q in items if q is not None]
    return dict(n=len(keep),wins=sum(q["net"]>0 for q in keep),
                **{k:sum(q[k] for q in keep) if keep else None for k in ("gross","fee","drag","net","stress")})


def run():
    evs=freeze();buf=PACK.read_bytes();data=json.loads(gzip.decompress(buf))
    assert data["protocol"]==PROTO and data["original_vintage"]==VINTAGE
    events=data["events"];assert events==[dict(t=r["t"],side=r["side"],date=r["release_date"]) for r in evs]
    controls={};outputs={};cache={}
    index={(r["venue"],r["symbol"],r["start"]):r for r in data["receipts"]}
    assert len(index)==len(data["receipts"])
    for r in index.values():
        assert r["url"]==HOST[r["venue"]]+"/history/candles?"+urlencode(dict(symbol=r["symbol"],resolution="5s",start=r["start"],end=r["start"]+664))
        assert digest(r["raw"].encode())==r["sha256"]
    for v in HOST:
        meta=data["products"][v];assert [3*D(meta[s]["contract_value"]) for s in S]==list(map(D,(".003",".03","3","3")))
        controls[v]={}
        for s in NAMES:
            ref=index[v,s,CONTROL];seq=series(ref)
            controls[v][s]=dict(http=ref["http"],restricted=restrict(ref),bars=len(seq) if seq is not None else None,
                               active3=sum(q[1]>=3 for q in seq.values()) if seq and s in S else None)
        out=[]
        for event in events:
            t=event["t"];sd=event["side"];row=dict(event,delays={})
            for lag in DELAYS:
                prices={}
                for s in NAMES:
                    ref=index.get((v,s,t))
                    if ref is None:assert all(restrict(index[v,s,p]) for p in data["probes"])
                    prices[s]=price(ref,t,lag,s,meta)
                legs={}
                for s in NAMES:
                    legs[s]={n:economics({s:prices[s]},side,meta) for n,side in (("cpi",sd),("reverse",-sd),("long",1))}
                baskets={}
                for k,syms in (("trade",S),("mark",NAMES[4:])):
                    baskets[k]={n:economics({s:prices[s] for s in syms},side,meta) for n,side in (("cpi",sd),("reverse",-sd),("long",1))}
                row["delays"][str(lag)]=dict(prices=prices,legs=legs,baskets=baskets)
            out.append(row)
        periods={}
        for year in ("2025","2026"):
            group=[r for r in out if r["date"].startswith(year)]
            periods[year]={}
            for name in ("trade","mark",*NAMES):
                key="baskets" if name in ("trade","mark") else "legs"
                matched=[r for r in group if all(r["delays"][str(i)][key][name]["cpi"] is not None for i in DELAYS)]
                scales={}
                for i in DELAYS:
                    p=str(i)
                    scales[p]=dict(all={n:summary([r["delays"][p][key][name][n] for r in group]) for n in ("cpi","reverse","long")},
                                   matched={n:summary([r["delays"][p][key][name][n] for r in matched]) for n in ("cpi","reverse","long")})
                periods[year][name]=dict(scheduled=len(group),all_delays_matched=len(matched),delays=scales)
        outputs[v]=dict(events=out,periods=periods)
    return dict(pack_sha256=digest(buf),protocol=PROTO,request_count=len(index),control=controls,venues=outputs,orders=0,actual_pnl=None)


if __name__=="__main__":
    if "--capture" in sys.argv:capture()
    result=run()
    if "--publish" in sys.argv:RESULT.write_bytes(encoded(result)+b"\n")
    assert json.loads(RESULT.read_bytes())==result
    print(result["control"])
    for v,val in result["venues"].items():
        for yr,groups in val["periods"].items():
            print(v,yr,[(k,item["all_delays_matched"],[(item["delays"][str(i)]["all"]["cpi"]["n"],item["delays"][str(i)]["all"]["cpi"]["net"]) for i in DELAYS]) for k,item in groups.items() if k in ("trade","BTCUSD","ETHUSD","SOLUSD","XRPUSD")])

