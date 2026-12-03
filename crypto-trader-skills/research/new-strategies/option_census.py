"""All 2026 January–October option_impulse clocks; portable, offline verification."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime,timezone
import gzip
from hashlib import sha256
from io import TextIOWrapper
import json
import math
from pathlib import Path
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import zipfile

from basket_replay import SYMBOLS
from option_impulse import API,PROTOCOL,ROOT,decision

REG="69adf9e0de485da08b73b6d02229214420b90dc4b04655f0266295e89345ae79"
CACHE=Path("F:/Trade-research-scratch/option_census")
DVOL=ROOT/"option_census_dvol.json.gz"
BARS=ROOT/"option_census_binance.json.gz"
OUTPUT=ROOT/"option_census_signals.json"
GATES=ROOT/"option_census_regimes.json"
LIMIT=26.7*math.sqrt(365*144)/100
ANCHORS=("BTC","ETH")


def month(t):
    return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m")


def blocks():
    ticks=[int(datetime(2026,m,1,tzinfo=timezone.utc).timestamp()) for m in range(1,12)]
    return {month(a):(a,b) for a,b in zip(ticks,ticks[1:])}


def fetch(url):
    for attempt in range(4):
        try:
            with urlopen(Request(url,headers={"User-Agent":"TradingResearch/1.0"}),timeout=60) as r:
                return r.read()
        except OSError:
            if attempt==3: raise
            time.sleep(2**attempt)


def dump_new(path,obj):
    binary=json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if path.exists():
        if gzip.decompress(path.read_bytes())!=binary: raise ValueError("Evidence changed: "+path.name)
        return
    with path.open("xb") as f: f.write(gzip.compress(binary,mtime=0))


def fetch_iv(job):
    label,s=job
    a,b=blocks()[label];first=a-7200;last=b-7200
    parameters=dict(currency=s,resolution="3600",start_timestamp=first*1000,end_timestamp=last*1000)
    cached=CACHE/f"{label}-{s}-dvol.json"
    pages=[]
    while True:
        url=API+"?"+urlencode(parameters)
        path=cached.with_name(cached.stem+f"-{len(pages)}.json")
        if not path.exists():
            raw=fetch(url)
            if "error" in json.loads(raw): raise ValueError("Deribit returned an error")
            path.write_bytes(raw)
        raw=path.read_bytes()
        report=json.loads(raw)["result"]
        pages.append(dict(url=url,raw=raw.decode(),sha256=sha256(raw).hexdigest()))
        token=report["continuation"]
        if token is None or token < first*1000: break
        assert token<parameters["end_timestamp"]
        parameters["end_timestamp"]=token
    return label,s,pages


def iv_data():
    if not DVOL.exists():
        CACHE.mkdir(parents=True,exist_ok=True)
        raw={label:{} for label in blocks()}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for label,s,msg in pool.map(fetch_iv,[(label,s) for label in blocks() for s in ANCHORS]):
                raw[label][s]=msg
        dump_new(DVOL,raw)
    packets=json.loads(gzip.decompress(DVOL.read_bytes()))
    values={}
    for label,(start,end) in blocks().items():
        values[label]={}
        for s in ANCHORS:
            index={}
            for chunk in packets[label][s]:
                assert sha256(chunk["raw"].encode()).hexdigest()==chunk["sha256"]
                for ms,o,high,lo,c in json.loads(chunk["raw"])["result"]["data"]:
                    t=ms//1000
                    assert ms%3600000==0 and start-7200<=t<=end-7200
                    assert 0<lo<=min(o,c)<=max(o,c)<=high and all(math.isfinite(x) for x in (o,high,lo,c))
                    if t in index and index[t]!=c: raise ValueError("Different candles on pagination boundary")
                    index[t]=c
            values[label][s]=index
    return values


def stages(vol):
    all_hours=[];eligible=[]
    for label,(a,b) in blocks().items():
        for h in range(a,b,3600):
            row=dict(t=h+300,month=label)
            v=vol[label]
            if any(k not in v[s] for s in ANCHORS for k in (h-7200,h-3600)):
                row["status"]="missing_dvol"
            elif not all(v[s][h-3600]>v[s][h-7200] for s in ANCHORS):
                row["status"]="dvol_not_jointly_rising"
            elif not all(v[s][h-3600]*100/math.sqrt(365*144)>26.7 for s in ANCHORS):
                row["status"]="implied_move_below_stress"
            else:
                row["status"]="eligible_volatility";eligible.append(row)
            all_hours.append(row)
    return all_hours,eligible


def archive(job):
    label,s,timestamps=job;sym=s+"T"
    filename=f"{sym}-1m-{label}.zip"
    url=f"https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1m/{filename}"
    target=CACHE/filename
    checksum=target.with_suffix(".CHECKSUM")
    if not checksum.exists(): checksum.write_bytes(fetch(url+".CHECKSUM"))
    if not target.exists(): target.write_bytes(fetch(url))
    rawhash=sha256(target.read_bytes()).hexdigest()
    assert checksum.read_text().strip().split()[0].lower()==rawhash
    wanted=set(timestamps);rows={}
    with zipfile.ZipFile(target) as z:
        assert z.namelist()==[filename.replace(".zip",".csv")]
        with z.open(z.namelist()[0]) as f:
            for row in csv.reader(TextIOWrapper(f,encoding="utf-8-sig")):
                if row[0]=="open_time":continue
                ms=int(row[0]);t=ms//1000
                if t not in wanted:continue
                assert ms%60000==0 and int(row[6])==ms+59999 and t not in rows
                o,c=float(row[1]),float(row[4]);assert all(math.isfinite(x) and x>0 for x in (o,c))
                rows[t]=[t,o,c]
    return dict(source=url,published_sha256=rawhash,symbol=s,month=label,rows=sorted(rows.values()))


def candles(events):
    if not BARS.exists():
        times={}
        for row in events:
            for t in range(row["t"]-1860,row["t"]-60,60):times.setdefault(month(t),set()).add(t)
        tasks=[(label,s,ts) for label,ts in sorted(times.items()) for s in SYMBOLS]
        with ThreadPoolExecutor(max_workers=4) as pool: packets=list(pool.map(archive,tasks))
        dump_new(BARS,packets)
    data=json.loads(gzip.decompress(BARS.read_bytes()))
    series={s:{} for s in SYMBOLS}
    for packet in data:
        s=packet["symbol"]
        for t,o,c in packet["rows"]:
            assert month(t)==packet["month"] and t%60==0 and t not in series[s] and min(o,c)>0
            series[s][t]=[t,o,c]
    return series


def main():
    for file,expected in (("option_census_protocol.md",REG),("option_impulse_protocol.md",PROTOCOL)):
        assert sha256((ROOT/file).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected
    vol=iv_data();hours,eligible=stages(vol)
    summary={label:dict(Counter(r["status"] for r in hours if r["month"]==label)) for label in blocks()}
    extent={label:{s:len(data) for s,data in vol[label].items()} for label in blocks()}
    preliminary=dict(protocol=REG,option_protocol=PROTOCOL,monthly=summary,coverage=extent,regimes=eligible,
                     complete_clock_statuses=hours,dvol_sha256=sha256(DVOL.read_bytes()).hexdigest())
    if "--publish" in sys.argv:
        GATES.write_text(json.dumps(preliminary,separators=(",",":"))+"\n",encoding="utf8")
    else: assert preliminary==json.loads(GATES.read_bytes())
    print("gated",len(eligible),"/",len(hours),summary,flush=True)
    if "--vol-only" in sys.argv:return
    tape=candles(eligible);signals=[];out=[]
    for r in eligible:
        t,label=r["t"],r["month"]
        bars={s:[v[k] for k in range(t-1860,t-60,60) if k in v] for s,v in tape.items()}
        why,side=decision(t-300,vol[label],bars)
        assert why in ("signal","missing_binance","anchors_disagree")
        out.append(dict(t=t,month=label,status=why,side=side))
        if side:
            # Observed external prices at decision formation; Delta fills use a separate tape.
            formation={s:dict(first_open=v[0][1],last_close=v[-1][2],
                              return_fraction=v[-1][2]/v[0][1]-1) for s,v in bars.items()}
            signals.append(dict(t=t,month=label,side=side,external_start=t-1860,external_end_exclusive=t-60,
                                formation=formation,anchor_dvol={s:vol[label][s][t-300-3600] for s in ANCHORS}))
    result=dict(protocol=REG,option_protocol=PROTOCOL,regimes=out,events=signals,monthly=summary,
                source_hashes={p.name:sha256(p.read_bytes() if p!=GATES else p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                               for p in (GATES,DVOL,BARS)},orders=0)
    if "--publish" in sys.argv:
        OUTPUT.write_text(json.dumps(result,separators=(",",":"))+"\n",encoding="utf8")
    else: assert result==json.loads(OUTPUT.read_bytes())
    print("signals",len(signals),dict(Counter(r["status"] for r in out)))


if __name__=="__main__":main()
