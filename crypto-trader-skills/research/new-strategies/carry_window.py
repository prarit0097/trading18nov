"""Funding economics at all hourly boundaries; no position or exchange credit inferred."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/carry_window")
PACK=ROOT/"carry_window_evidence.json.gz";REPORT=ROOT/"carry_window_results.json"
WARM=ROOT/"carry_window_warmup.json.gz"
PROTOCOL="931ef53ac7a3f836c4e358ccadf4884cd2a414bb9b5630109e11725fa18a091d"
BASE="https://api.india.delta.exchange/v2"
UNITS={"BTCUSD":D(".003"),"ETHUSD":D(".03"),"SOLUSD":D("3"),"XRPUSD":D("3")}
COST=D(".00089")


def blocks():
    return {str(m):tuple(int(datetime(2026,i,1,tzinfo=timezone.utc).timestamp()) for i in (m,m+1)) for m in (2,7,10)}


def get(job):
    key,url=job
    path=CACHE/(key+".json")
    if not path.exists():
        for attempt in range(4):
            try:
                with urlopen(Request(url,headers={"User-Agent":"DeltaResearch/1.0"}),timeout=25) as response:raw=response.read()
                assert json.loads(raw).get("success") is True
                break
            except OSError:
                if attempt==3:raise
                time.sleep(2**attempt)
        path.write_bytes(raw)
    raw=path.read_bytes()
    return key,dict(url=url,sha256=sha256(raw).hexdigest(),raw=raw.decode())


def result(packet):
    assert sha256(packet["raw"].encode()).hexdigest()==packet["sha256"]
    data=json.loads(packet["raw"],parse_float=D)
    assert data.get("success") is True
    return data["result"]


def urls(products):
    jobs={}
    for label,(a,b) in blocks().items():
        for s,p in products.items():
            for kind,name in (("funding","FUNDING:"+s),("index",p["spot_index"]["symbol"]),("trade",s)):
                query=urlencode(dict(symbol=name,resolution="1h",start=a-3600,end=b-3600))
                jobs["-".join((label,s,kind))]=BASE+"/history/candles?"+query
    return jobs


def collect():
    CACHE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        records=dict(pool.map(get,[(s,BASE+"/products/"+s) for s in UNITS]))
        jobs=urls({s:result(p) for s,p in records.items()})
        records.update(pool.map(get,jobs.items()))
    with PACK.open("xb") as f:
        f.write(gzip.compress(json.dumps(records,sort_keys=True,separators=(",",":")).encode(),mtime=0))


def market(records,products):
    jobs=urls(products)
    assert set(records)==set(UNITS)|set(jobs)
    tapes={}
    for key,url in jobs.items():
        label,s,kind=key.split("-");a,b=blocks()[label];p=records[key];assert p["url"]==url
        tape={}
        for row in result(p):
            t=row["time"]
            if t in tape or not a-3600<=t<=b-3600 or t%3600:
                raise ValueError("Duplicate or unregistered candle "+key)
            o,h,l,c=[D(str(row[k])) for k in ("open","high","low","close")]
            assert all(x.is_finite() for x in (o,h,l,c)) and l<=min(o,c)<=max(o,c)<=h
            assert kind=="funding" or l>0
            tape[t]=(o,h,l,c)
        tapes[label,s,kind]=tape
    return tapes


def warmup(tapes,collect_now):
    # FUNDING charts are step series. Request a preceding scheduled change to recover the first-hour bucket.
    jobs={}
    for label,(a,_) in blocks().items():
        for s in UNITS:
            query=urlencode(dict(symbol="FUNDING:"+s,resolution="1h",start=a-2*86400,end=a+3600))
            jobs[f"warm-{label}-{s}"]=BASE+"/history/candles?"+query
    if not WARM.exists() and collect_now:
        with ThreadPoolExecutor(max_workers=3) as pool:raw=dict(pool.map(get,jobs.items()))
        with WARM.open("xb") as f:f.write(gzip.compress(json.dumps(raw,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    messages=json.loads(gzip.decompress(WARM.read_bytes()));assert set(messages)==set(jobs)
    for key,p in messages.items():
        assert p["url"]==jobs[key];_,label,s=key.split("-");a,_=blocks()[label]
        tape=tapes[label,s,"funding"];seen=set()
        for row in result(p):
            t=row["time"]
            assert t%3600==0 and a-2*86400<=t<=a+3600 and t not in seen;seen.add(t)
            v=tuple(D(str(row[k])) for k in ("open","high","low","close"))
            assert all(x.is_finite() for x in v) and v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1]
            if t in tape:assert tape[t]==v
            if t==a-3600:tape[t]=v


def evaluate(label,markets):
    a,b=blocks()[label];rows=[];missing=Counter()
    for h in range(a,b,3600):
        upper=cost=notional=snapshot=spot_sum=D(0)
        failures=[]
        for s,n in UNITS.items():
            f,i,p=[markets[label,s,k] for k in ("funding","index","trade")]
            incomplete=[kind for kind,tape in (("funding",f),("index",i),("trade",p)) if any(t not in tape for t in (h-3600,h))]
            if incomplete:
                failures.extend(s+"/"+k for k in incomplete);continue
            rate=max(abs(f[t][k]) for t in (h-3600,h) for k in (1,2))/D(100)
            idx=max(i[t][1] for t in (h-3600,h));px=min(p[t][2] for t in (h-3600,h))
            upper+=n*idx*rate;cost+=2*COST*n*px;notional+=n*px
            snapshot+=n*i[h][0]*abs(f[h][0])/D(100);spot_sum+=n*i[h][0]
        if failures:
            missing.update(failures);rows.append(dict(t=h,missing=failures));continue
        rows.append(dict(t=h,max_usd=str(upper),cost_lower_usd=str(cost),ratio=str(upper/cost),
                         best_bp=str(upper/notional*10000),simultaneous_chart_bp=str(snapshot/spot_sum*10000)))
    good=[r for r in rows if not r.get("missing")]
    def describe(v):
        if not v:return dict(known=0)
        costs=[r for r in v if D(r["ratio"])>=1]
        return dict(known=len(v),reaching_base=[r["t"] for r in costs],reaching_stress=[r["t"] for r in v if D(r["ratio"])>=D("1.5")],
                    max_ratio_row=max(v,key=lambda r:D(r["ratio"])),max_usd_row=max(v,key=lambda r:D(r["max_usd"])),
                    max_synchronous_chart_bp=str(max(D(r["simultaneous_chart_bp"]) for r in v)))
    return dict(scheduled=len(rows),missing_reasons=dict(missing),all_hours=describe(good),
                btc_8h_subset=describe([r for r in good if r["t"]%28800==0]),
                hourly_coverage={s:{k:len(markets[label,s,k]) for k in ("funding","index","trade")} for s in UNITS},rows=rows)


def main():
    assert sha256((ROOT/"carry_window_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    if "--collect" in sys.argv and not PACK.exists():collect()
    records=json.loads(gzip.decompress(PACK.read_bytes()))
    products={s:result(records[s]) for s in UNITS}
    for s,p in products.items():
        assert records[s]["url"]==BASE+"/products/"+s and p["symbol"]==s and 3*D(p["contract_value"])==UNITS[s]
    tapes=market(records,products);warmup(tapes,"--collect" in sys.argv)
    out=dict(protocol=PROTOCOL,source_sha256=sha256(PACK.read_bytes()).hexdigest(),warmup_sha256=sha256(WARM.read_bytes()).hexdigest(),orders=0,account_net=None,funding_paid_or_received=None,
             contract_intervals_now={s:p["product_specs"]["rate_exchange_interval"] for s,p in products.items()},
             blocks={label:evaluate(label,tapes) for label in blocks()})
    if "--publish" in sys.argv:REPORT.write_text(json.dumps(out,separators=(",",":"))+"\n",encoding="utf8")
    else:assert json.loads(REPORT.read_bytes())==out
    for k,v in out["blocks"].items():
        a=v["all_hours"];print(k,v["scheduled"],v["missing_reasons"],a["known"],(a.get("max_ratio_row") or {}).get("best_bp"),len(a.get("reaching_base",[])))


if __name__=="__main__":main()
