"""Public-only Binance spot anchors and matched Delta India candle/metadata receipts."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import gzip
import json
import math
import sys
import time

import jump_recovery as j

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/jump_roster")
PROTO="fd0066aebc23d0049d59dbc50d8c92bcdc2910d78d34ff781142f49b1b146354"
PERIODS={"sep14_20":("2026-09-14",7),"oct12_18":("2026-10-12",7),"nov11_20":("2026-11-11",10),"nov22_dec01":("2026-11-22",10)}
SYMS=["BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD"]
FIELDS=("symbol","id","contract_type","state","trading_status","is_quanto","underlying_asset","quoting_asset","settling_asset","contract_unit_currency","contract_value","notional_type","tick_size","initial_margin","taker_commission_rate")
MARKET=ROOT/"jump_roster_delta.json.gz"
SIGNALS=ROOT/"jump_roster_signals.json.gz"


def freeze():
    assert j.digest((ROOT/"jump_roster_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO


def signals():
    origin=j.read(j.SOURCE)
    outcomes={}
    for k,(d,n) in PERIODS.items():
        start=j.utc(d);ts=range(start+2100,start+86400*n,3600)
        if k in origin["blocks"]:
            pack=origin["blocks"][k];name=j.SOURCE
        else:
            name=ROOT/f"jump_roster_spot_{k}.json.gz"
            if not name.exists():
                jobs=[(s,stamp) for s in j.COINS for stamp in range(start-86400,start+n*86400,86400)]
                with ThreadPoolExecutor(6) as pool:
                    rr=list(pool.map(j.spot,jobs))
                series=defaultdict(list);receipts=[]
                for s,rows,ref in rr:
                    series[s].extend(r for r in rows if ts[0]-5100<=r[0]<ts[-1]-300)
                    receipts.append(ref)
                j.write(name,dict(protocol=PROTO,series=series,receipts=receipts))
            pack=j.read(name)
        bars={s:{r[0]:r for r in pack["series"][s]} for s in j.COINS}
        calls=[j.detect(bars,t) for t in ts]
        outcomes[k]=dict(source=name.name,sha256=j.digest(name.read_bytes()),rows=[{key:r[key] for key in ("t","status","side")} for r in calls])
        print(k,len(calls),sum(r["side"] is not None for r in calls),flush=True)
    j.write(SIGNALS,dict(protocol=PROTO,blocks=outcomes))


def request(url):
    ref=CACHE/(j.digest(url.encode())+".gz")
    when=ref.with_suffix(".time")
    if not ref.exists():
        for i in range(5):
            try:
                with urlopen(url,timeout=20) as r:body=r.read()
                dt=datetime.now(timezone.utc).isoformat()
                doc=json.loads(body)
                if not doc["success"]:raise ValueError("Delta unsuccessful response")
                ref.write_bytes(gzip.compress(body,mtime=0));when.write_text(dt,encoding="ascii");break
            except OSError:
                if i==4:raise
                time.sleep(1+i)
    body=gzip.decompress(ref.read_bytes())
    return json.loads(body)["result"],dict(url=url,sha256=j.digest(body),captured=when.read_text(encoding="ascii"))


def job(args):
    venue,s,k,stamps=args
    url=j.VENDORS[venue]+("products/"+s if k=="product" else "history/candles?"+urlencode(dict(symbol=s,resolution=k,start=min(stamps),end=max(stamps))))
    raw,ref=request(url);ref.update(venue=venue,symbol=s,resolution=k)
    if k=="product":
        assert raw["symbol"]==s
        fields={f:(raw[f]["symbol"] if f in ("underlying_asset","quoting_asset","settling_asset") else raw[f]) for f in FIELDS}
        return ref,fields
    rows=[]
    for r in raw:
        if r["time"] not in stamps:continue
        t,o,h,l,c=[r[f] for f in ("time","open","high","low","close")];v=r.get("volume")
        assert 0<l<=min(o,c)<=max(o,c)<=h and t%(300 if k=="5m" else 60)==0
        if not s.startswith("MARK:"):assert v is not None and v==int(v) and v>=0
        rows.append([t,o,h,l,c,v])
    assert len(rows)==len({r[0] for r in rows});ref.update(raw_count=len(raw),requested_count=len(stamps),returned_count=len(rows))
    return ref,sorted(rows)


def capture():
    freeze();CACHE.mkdir(parents=True,exist_ok=True);signals()
    evidence=j.read(SIGNALS)
    jobs=[(v,s,"product",None) for v in j.VENDORS for s in SYMS]
    stamps=defaultdict(set)
    for block in evidence["blocks"].values():
        for r in block["rows"]:
            if r["side"] is None:continue
            t=r["t"]
            for s in SYMS:
                for typ,name,xx in [("5m",s,range(t-7200,t,300)),("1m",s,range(t-60,t+601,60)),("1m","MARK:"+s,range(t,t+600,60))]:
                    for z in xx:stamps[(name,typ,z//86400)].add(z)
    for v in j.VENDORS:jobs.extend((v,s,k,zz) for (s,k,_),zz in sorted(stamps.items()))
    print("public product/candle queries",len(jobs),flush=True)
    with ThreadPoolExecutor(6) as pool:replies=list(pool.map(job,jobs))
    products=defaultdict(dict);series={v:{"5m":defaultdict(list),"1m":defaultdict(list)} for v in j.VENDORS};refs=[]
    for ref,ans in replies:
        v,s,k=(ref[x] for x in ("venue","symbol","resolution"));refs.append(ref)
        if k=="product":products[v][s]=ans
        else:series[v][k][s].extend(ans)
    j.write(MARKET,dict(protocol=PROTO,signals_sha256=j.digest(SIGNALS.read_bytes()),products=products,series=series,receipts=refs))
    print("market pack",MARKET.stat().st_size,flush=True)


if __name__=="__main__":capture()

