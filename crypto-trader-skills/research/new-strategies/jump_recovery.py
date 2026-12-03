"""Replay the predeclared spot-jump rejection against Delta trade and mark archives."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
from io import BytesIO, TextIOWrapper
import json
from math import isfinite, log
from pathlib import Path
from statistics import median
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile

from calendar_impulse import evaluate, tape

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/jump_recovery")
PROTO="fc9b5046b4ab2c08d6f0191f4994789ca6451fbd30bec307e82a214368633310"
SOURCE=ROOT/"jump_recovery_inputs.json.gz"
MARKET=ROOT/"jump_recovery_delta.json.gz"
RESULT=ROOT/"jump_recovery_results.json.gz"
COINS=("BTC","ETH","SOL","XRP")
VENDORS={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
BLOCKS={"sep14_20":"2026-09-14","oct12_18":"2026-10-12"}


def digest(b):return sha256(b).hexdigest()


def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def write(p,obj):
    body=json.dumps(obj,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if p.exists():assert gzip.decompress(p.read_bytes())==body
    else:p.write_bytes(gzip.compress(body,mtime=0))


def utc(day):return int(datetime.fromisoformat(day+"T00:00:00+00:00").timestamp())


def grid(day):return range(utc(day)+2100,utc(day)+7*86400,3600)


def fetch(url):
    path=CACHE/(digest(url.encode())+".gz")
    if not path.exists():
        for n in range(4):
            try:
                with urlopen(url,timeout=20) as response:data=response.read()
                path.write_bytes(gzip.compress(data,mtime=0))
                break
            except OSError:
                if n==3:raise
                time.sleep(1+n)
    return gzip.decompress(path.read_bytes())


def spot(job):
    s,day=job
    a=datetime.fromtimestamp(day,timezone.utc).date().isoformat()
    contract=s+"USDT";name=f"{contract}-5m-{a}.zip"
    url=f"https://data.binance.vision/data/spot/daily/klines/{contract}/5m/{name}"
    checksum=fetch(url+".CHECKSUM");sha,filename=checksum.decode().strip().split()
    raw=fetch(url);assert filename.lstrip("*")==name and digest(raw)==sha
    output=[]
    with ZipFile(BytesIO(raw)) as pack:
        assert pack.namelist()==[name[:-3]+"csv"]
        with pack.open(pack.namelist()[0]) as f:
            for r in csv.reader(TextIOWrapper(f,encoding="utf8")):
                if r[0].lower()=="open_time":continue
                a,b=int(r[0]),int(r[6]);z=1_000_000 if a>=10**14 else 1000
                t=a//z;o,h,l,c,bv,quote=map(float,[r[1],r[2],r[3],r[4],r[5],r[7]])
                assert not a%z and b==(t+300)*z-1 and t%300==0 and day<=t<day+86400
                assert all(isfinite(x) for x in (o,h,l,c,bv,quote)) and 0<l<=min(o,c)<=max(o,c)<=h and min(bv,quote)>=0
                output.append([t,o,c,quote,bv])
    assert len(output)==len(set(x[0] for x in output))
    return s,output,dict(symbol=s,url=url,sha256=sha,checksum_sha256=digest(checksum),rows=len(output))


def collect_source():
    regions={}
    for name,first in BLOCKS.items():
        start=utc(first)
        with ThreadPoolExecutor(5) as pool:tasks=list(pool.map(spot,[(s,d) for d in range(start-86400,start+7*86400,86400) for s in COINS]))
        seen=defaultdict(list);receipts=[]
        lo=min(grid(first))-5100;hi=max(grid(first))-300
        for s,z,ref in tasks:
            seen[s].extend(r for r in z if lo<=r[0]<hi);receipts.append(ref)
        regions[name]=dict(series=seen,receipts=receipts)
    write(SOURCE,dict(blocks=regions,protocol=PROTO))


def detect(series,t):
    all_features={}
    for s in COINS:
        clocks=range(t-5100,t-300,300)
        records=[series[s].get(u) for u in clocks]
        if any(r is None or min(r[3:5])<=0 for r in records):
            return dict(t=t,status="missing_input",side=None)
        earlier,jump,last=records[:12],records[12],records[-1]
        assert jump[0]==t-1500 and last[0]+300==t-300
        j=log(jump[2]/jump[1]);retr=log(last[2]/jump[2])
        typical=median(abs(log(r[2]/r[1])) for r in earlier)
        vol=median(r[3] for r in earlier)
        direction=(1 if j>0 else -1) if abs(j)>max(.00178,typical) and jump[3]>vol else 0
        all_features[s]=dict(jump=j,return_after=retr,median_abs_return=typical,median_quote_volume=vol,jump_quote_volume=jump[3],
                             impulse=direction,recovery=bool(direction and -direction*retr>=abs(j)/2))
    signs=Counter(f["impulse"] for f in all_features.values());major=next((d for d in (-1,1) if signs[d]>=3),0)
    n=sum(f["impulse"]==major and f["recovery"] for f in all_features.values()) if major else 0
    state="no_majority_jump" if not major else "insufficient_recovery" if n<3 else "signal"
    return dict(t=t,status=state,side=-major if state=="signal" else None,features=all_features)


def predict(src):
    forecasts={}
    for name,first in BLOCKS.items():
        series={s:{r[0]:r for r in z} for s,z in src["blocks"][name]["series"].items()}
        forecasts[name]=[detect(series,t) for t in grid(first)]
    return forecasts


def delta(job):
    venue,s,minutes=job
    url=VENDORS[venue]+"history/candles?"+urlencode(dict(symbol=s,resolution="1m",start=min(minutes),end=max(minutes)))
    raw=fetch(url);doc=json.loads(raw);assert doc["success"]
    out=[]
    for r in doc["result"]:
        if r["time"] not in minutes:continue
        t,o,h,l,c=(r[k] for k in ("time","open","high","low","close"));v=r.get("volume")
        assert isfinite(c) and 0<l<=min(o,c)<=max(o,c)<=h
        if not s.startswith("MARK:"):assert v is not None and v>=0 and int(v)==v
        out.append([t,o,h,l,c,v or 0])
    assert len(set(r[0] for r in out))==len(out)
    return venue,s,out,dict(venue=venue,symbol=s,url=url,sha256=digest(raw),raw_rows=len(doc["result"]),selected=len(out))


def capture_market(signals):
    assets=read(ROOT/"shock_recovery_inputs.json.gz")
    output=dict(protocol=PROTO,products={v:assets[v+"_products"] for v in VENDORS},blocks={})
    for block,offers in signals.items():
        days=defaultdict(set)
        for offer in offers:
            if offer["side"]:days[offer["t"]//86400].update(range(offer["t"]-60,offer["t"]+601,60))
        jobs=[(v,p+s+"USD",minutes) for v in VENDORS for minutes in days.values() for s in COINS for p in ("","MARK:")]
        with ThreadPoolExecutor(6) as pool:replies=list(pool.map(delta,jobs))
        accum={v:defaultdict(list) for v in VENDORS};refs=[]
        for v,s,rows,ref in replies:accum[v][s].extend(rows);refs.append(ref)
        output["blocks"][block]=dict(market=accum,receipts=refs)
    write(MARKET,output)


def main():
    assert digest((ROOT/"jump_recovery_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO
    capture="--capture" in sys.argv
    if capture:CACHE.mkdir(parents=True,exist_ok=True)
    if capture and not SOURCE.exists():collect_source()
    src=read(SOURCE);assert src["protocol"]==PROTO
    queries=predict(src)
    if capture and not MARKET.exists():capture_market(queries)
    market=read(MARKET);assert market["protocol"]==PROTO
    output={}
    for label,rows in queries.items():
        calls=[(r["t"],r["side"]) for r in rows if r["side"]]
        record=dict(rows=rows,counts=Counter(r["status"] for r in rows))
        for v in VENDORS:record[v]=evaluate(calls,tape(market["blocks"][label]["market"][v]),market["products"][v])
        output[label]=record
        print(label,record["counts"],[(v,record[v]["standalone"]["candidate"],record[v]["paired"]) for v in VENDORS],flush=True)
    write(RESULT,dict(protocol=PROTO,source_sha256=digest(SOURCE.read_bytes()),delta_sha256=digest(MARKET.read_bytes()),blocks=output,orders=0))


if __name__=="__main__":main()
