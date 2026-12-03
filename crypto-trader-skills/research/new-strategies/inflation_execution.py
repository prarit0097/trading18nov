"""Replay CPI content signals, two news delays and a same-local-time placebo."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo

import calendar_impulse as model

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/inflation-execution")
VINTAGE=ROOT/"inflation_vintage_events.json"
PACK=ROOT/"inflation_execution_market.json.gz"
RESULT=ROOT/"inflation_execution_results.json.gz"
PROTOCOL="c40a8554e3cf5cc7dbcd202c750a65bd9d8f37c88ed6b6eeb9dfe8ad4affa242"
API={"demo":"https://cdn-ind.testnet.deltaex.org/v2","production":"https://api.india.delta.exchange/v2"}
ARMS={"primary":("release",60,"136.80"),"delayed":("release",300,"136.80"),
      "placebo":("placebo",60,"136.80"),"primary_1000":("release",60,"1000")}


def digest(buf):
    return sha256(buf).hexdigest()


def placebo(t,series):
    local=datetime.fromtimestamp(t,ZoneInfo("America/New_York"))
    prior=local-timedelta(days=7)
    while int(prior.timestamp()) in series:
        prior-=timedelta(days=7)
    assert prior.weekday()==local.weekday() and (prior.hour,prior.minute)==(local.hour,local.minute)
    return int(prior.timestamp())


def enroll():
    source=json.loads(VINTAGE.read_bytes())["events"]
    times={r["t"] for r in source}
    assert len(source)==len(times) and times
    out=[]
    for r in sorted(source,key=lambda r:r["t"]):
        t=r["t"];dt=datetime.fromtimestamp(t,timezone.utc)
        assert datetime(2025,1,1,tzinfo=timezone.utc)<=dt<datetime(2026,12,3,tzinfo=timezone.utc)
        assert dt.date().isoformat()==r["release_date"] and t%60==0
        side=r["side"];assert side in (None,-1,0,1)
        out.append(dict(release=t,placebo=placebo(t,times),side=side or None,
                        state="unknown" if side is None else "abstain" if side==0 else "signal",
                        reference_month=r["reference_month"]))
    return out


def fetch(job):
    venue,s,t=job
    url=API[venue]+"/history/candles?"+urlencode(dict(symbol=s,resolution="1m",start=t,end=t+959))
    file=CACHE/(digest(url.encode())+".gz")
    if not file.exists():
        for attempt in range(4):
            try:
                with urlopen(Request(url,headers={"User-Agent":"PublicResearch/1"}),timeout=18) as f:
                    raw=f.read()
                assert json.loads(raw)["success"] is True
                break
            except OSError:
                if attempt==3:
                    raise
                time.sleep(2**attempt)
        tmp=file.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(raw,mtime=0));tmp.replace(file)
    raw=gzip.decompress(file.read_bytes())
    obj=json.loads(raw)
    assert obj["success"] is True
    bars=sorted([r["time"],r["open"],r["high"],r["low"],r["close"],r.get("volume") or 0]
                for r in obj["result"] if t<=r["time"]<t+960)
    assert all(r[0]%60==0 and r[3]>0 and r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2]
               and r[5]==int(r[5]) and r[5]>=0 for r in bars)
    assert len(bars)==len({r[0] for r in bars})
    return venue,dict(symbol=s,url=url,response_sha256=digest(raw),start=t,rows=bars)


def zipped(data):
    return gzip.compress(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)


def capture(events):
    CACHE.mkdir(exist_ok=True,parents=True)
    terms=json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    stamps=sorted({row[key] for row in events for key in ("release","placebo")})
    jobs=[(v,s,t) for v in API for s in model.NAMES for t in stamps]
    sources=defaultdict(list)
    with ThreadPoolExecutor(6) as pool:
        for venue,receipt in pool.map(fetch,jobs):
            sources[venue].append(receipt)
    data=dict(protocol=PROTOCOL,vintage_sha256=digest(VINTAGE.read_bytes()),events=events,
              products={v:terms[v+"_products"] for v in API},receipts=sources)
    buf=zipped(data)
    if PACK.exists():
        assert buf==PACK.read_bytes()
    else:
        PACK.write_bytes(buf)


def pairs(release,control,period):
    left={r["t"]:r for r in release["events"]}
    right={r["t"]:r for r in control["events"]}
    shared=[]
    for e in period:
        if not e["side"]:
            continue
        primary=left[e["release"]+60]["standalone"]["candidate"]
        placebo_=right[e["placebo"]+60]["standalone"]["candidate"]
        if primary["status"]==placebo_["status"]=="settled":
            shared.append((primary["model"]["net"],placebo_["model"]["net"]))
    return dict(priced=len(shared),primary_net=sum(a for a,b in shared) if shared else None,
                placebo_net=sum(b for a,b in shared) if shared else None,
                primary_better=sum(a>b for a,b in shared))


def main():
    assert digest((ROOT/"inflation_execution_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTOCOL
    events=enroll()
    if "--capture" in sys.argv:
        capture(events)
    raw=PACK.read_bytes();pack=json.loads(gzip.decompress(raw))
    assert pack["protocol"]==PROTOCOL and pack["events"]==events and pack["vintage_sha256"]==digest(VINTAGE.read_bytes())
    tapes={}
    for v in API:
        combined={s:{} for s in model.NAMES}
        for page in pack["receipts"][v]:
            by_time=combined[page["symbol"]]
            for bar in page["rows"]:
                assert by_time.setdefault(bar[0],bar)==bar
        tapes[v]=model.tape({s:list(rows.values()) for s,rows in combined.items()})
    report=dict(market_sha256=digest(raw),periods={},orders=0)
    for year in (2025,2026):
        period=[e for e in events if datetime.fromtimestamp(e["release"],timezone.utc).year==year]
        arms={}
        for label,(key,delay,cash) in ARMS.items():
            signals=sorted((r[key]+delay,r["side"]) for r in period if r["side"])
            assert len(signals)==len({t for t,_ in signals})
            with patch.object(model,"CASH",D(cash)):
                arms[label]={v:model.evaluate(signals,tapes[v],pack["products"][v]) for v in API}
        report["periods"][str(year)]=dict(classified=Counter(e["state"] for e in period),arms=arms,
            paired={v:pairs(arms["primary"][v],arms["placebo"][v],period) for v in API})
        print(year,report["periods"][str(year)]["classified"],[(v,arms["primary"][v]["standalone"]["candidate"]) for v in API])
    if "--write" in sys.argv:
        RESULT.write_bytes(zipped(report))
    assert json.loads(gzip.decompress(RESULT.read_bytes()))==report


if __name__=="__main__":
    main()
