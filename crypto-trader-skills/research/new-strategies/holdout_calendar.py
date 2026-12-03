"""Seal original public candle replies and publish timestamp/volume availability only."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/holdout-calendar-2025")
REG="52a3ff7fcb16e40400e706e3a9484b4bb0fcbc92115d604ac4c9079b032a2d25"
PACK=ROOT/"holdout_calendar_coverage.json.gz"
RESULT=ROOT/"holdout_calendar_results.json"
VENUES={"demo":"https://cdn-ind.testnet.deltaex.org/v2","production":"https://api.india.delta.exchange/v2"}
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
STARTS=("2025-09-01","2025-11-01")


def utc_date(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def encode(mask):
    return base64.b64encode(mask.to_bytes(180,"little")).decode()


def decode(data):
    raw=base64.b64decode(data,validate=True)
    assert len(raw)==180
    return int.from_bytes(raw,"little")


def receive(task):
    venue,kind,s,start=task
    symbol=s if kind=="trade" else "MARK:"+s
    url=VENUES[venue]+"/history/candles?"+urlencode(dict(symbol=symbol,resolution="1m",start=start,end=start+86399))
    stem=f"{venue}_{kind}_{s}_{start}"
    dest=CACHE/(stem+".gz")
    receipt=CACHE/(stem+".sha256")
    if not dest.exists():
        for attempt in range(4):
            try:
                with urlopen(Request(url,headers={"User-Agent":"PublicCoverageStudy/1.0"}),timeout=18) as response:
                    raw=response.read()
                obj=json.loads(raw)
                if obj.get("success") is not True or not isinstance(obj.get("result"),list):
                    raise ValueError("success/result missing")
                break
            except (OSError,ValueError) as e:
                if attempt==3:
                    return dict(venue=venue,kind=kind,s=s,start=start,url=url,status="request_failed",error=e.__class__.__name__)
                time.sleep(2**attempt)
        packed=gzip.compress(raw,mtime=0)
        receipt.write_text(sha256(raw).hexdigest(),encoding="ascii")
        with dest.open("xb") as out:
            out.write(packed)
    raw=gzip.decompress(dest.read_bytes())
    digest=sha256(raw).hexdigest()
    assert digest==receipt.read_text()
    rows=json.loads(raw)["result"]
    times=set()
    invalid=set()
    present=active=0
    outside=bad_values=duplicates=0
    for row in rows:
        t=row.get("time")
        if type(t) is not int or not start<=t<start+86400 or t%60:
            outside+=1
            continue
        minute=(t-start)//60
        if minute in times:
            duplicates+=1
            invalid.add(minute)
            continue
        times.add(minute)
        try:
            o,h,l,c=(float(row[k]) for k in ("open","high","low","close"))
            if not (all(isfinite(v) for v in (o,h,l,c)) and 0<l<=min(o,c)<=max(o,c)<=h):
                raise ValueError
            if kind=="trade":
                vol=float(row["volume"])
                if not isfinite(vol) or vol<0 or not vol.is_integer():
                    raise ValueError
                if vol>=3:
                    active|=1<<minute
            present|=1<<minute
        except (TypeError,ValueError,KeyError):
            bad_values+=1
            invalid.add(minute)
    for m in invalid:
        present&=~(1<<m)
        active&=~(1<<m)
    assert active&~present==0
    result=dict(venue=venue,kind=kind,s=s,start=start,url=url,raw_sha256=digest,source_rows=len(rows),status="ok",
        invalid_timestamp_rows=outside,invalid_value_rows=bad_values,duplicate_rows=duplicates,valid_minutes=present.bit_count(),
        valid_mask=encode(present))
    if kind=="trade":
        result.update(active3_minutes=active.bit_count(),active3_mask=encode(active))
    return result


def counts(records):
    index={(r["venue"],r["kind"],r["s"],r["start"]):r for r in records}
    out={}
    full=(1<<1440)-1
    for name in STARTS:
        t0=utc_date(name)
        daily=[]
        domains={k:[0,0] for k in (*VENUES,"both")}
        volume={}
        for d in range(15):
            t=t0+d*86400
            for venue in VENUES:
                active=mark=full
                for s in COINS:
                    for k in ("trade","mark"):
                        row=index[venue,k,s,t]
                        values=volume.setdefault(venue+"_"+s,{"trade":0,"trade_active3":0,"mark":0,"failed_replies":0})
                        valid=decode(row["valid_mask"]) if row["status"]=="ok" else 0
                        values[k]+=valid.bit_count()
                        values["failed_replies"]+=int(row["status"]!="ok")
                        if k=="mark":
                            mark&=valid
                        else:
                            sized=decode(row["active3_mask"]) if row["status"]=="ok" else 0
                            values["trade_active3"]+=sized.bit_count()
                            active&=sized
                domains[venue][0]|=active<<(d*1440)
                domains[venue][1]|=(active&mark)<<(d*1440)
        domains["both"]=[domains["demo"][i]&domains["production"][i] for i in (0,1)]
        batch={k:{"endpoint":0,"all_11":0,"warmup_65_plus_all_11":0} for k in domains}
        for d in range(15):
            row={"utc":(datetime.fromtimestamp(t0,timezone.utc)+timedelta(days=d)).date().isoformat()}
            for venue,(a,b) in domains.items():
                result=dict.fromkeys(batch[venue],0)
                for h in range(24):
                    for m in (5,20,35):
                        i=d*1440+h*60+m
                        result["endpoint"]+=int(bool((a>>i)&1 and (a>>(i+10))&1))
                        result["all_11"]+=int((b>>i)&2047==2047)
                        window=(1<<76)-1
                        result["warmup_65_plus_all_11"]+=int(i>=65 and (b>>(i-65))&window==window)
                row[venue]=result
                for key,count in result.items():
                    batch[venue][key]+=count
            daily.append(row)
        out[name]=dict(scheduled=1080,minutes_per_series=21600,symbol_coverage=volume,portfolio=batch,daily=daily)
    return out


def main():
    assert sha256((ROOT/"holdout_calendar_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==REG
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",action="store_true")
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    if args.capture:
        CACHE.mkdir(parents=True,exist_ok=True)
        tasks=[(v,k,s,utc_date(block)+day*86400) for block in STARTS for day in range(15)
               for v in VENUES for k in ("trade","mark") for s in COINS]
        unique=len(set(tasks))
        assert unique==len(tasks)==480
        rows=[]
        with ThreadPoolExecutor(4) as pool:
            for row in pool.map(receive,tasks):
                rows.append(row)
                if len(rows)%80==0:
                    print("Replies checked",len(rows),"/",len(tasks),flush=True)
        packed=gzip.compress(json.dumps(dict(protocol=REG,records=rows),separators=(",",":"),sort_keys=True).encode(),mtime=0)
        if PACK.exists():
            assert gzip.decompress(PACK.read_bytes())==gzip.decompress(packed)
        else:
            with PACK.open("xb") as out:
                out.write(packed)
    evidence=PACK.read_bytes()
    rows=json.loads(gzip.decompress(evidence))
    assert rows["protocol"]==REG and len(rows["records"])==480
    results=dict(protocol_sha256=REG,evidence_sha256=sha256(evidence).hexdigest(),
                 failed_requests=sum(r["status"]!="ok" for r in rows["records"]),blocks=counts(rows["records"]))
    if args.write:
        RESULT.write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    assert json.loads(RESULT.read_bytes())==results
    print({k:v["portfolio"] for k,v in results["blocks"].items()},flush=True)


if __name__=="__main__":
    main()
