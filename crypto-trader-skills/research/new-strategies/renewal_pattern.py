"""Original ETH stochastic/Bollinger conditions, distinct-day renewal and Delta basket transfer."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
from statistics import mean, pstdev
from urllib.request import urlopen
from zipfile import ZipFile

import alt_public_capture
from calendar_impulse_capture import DIR as BINCACHE, NAMES, S, KEYS, digest, serial, old_venue, external
from calendar_impulse import evaluate,tape
from crosslead_v2 import load
import holdout_calendar as history
from peer_public_capture import source_job

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/renewal_pattern")
PROTO="06b6c716999c5d12663f562b7bdc7d97dd0f28d59dfcf98c9f2c93df9f999f33"
SOURCE="359e97db71a525da8cd51165923cdc65df8e241fd09228e75924befd2795d2b6"
INPUT=ROOT/"renewal_pattern_inputs.json.gz"
RESULT=ROOT/"renewal_pattern_results.json.gz"
PERIODS={"sep25":("2025-09-01",15),"nov11_20":("2026-11-11",10),"nov22_dec01":("2026-11-22",10)}
DAY=86400


def check_protocol():
    assert digest((ROOT/"renewal_pattern_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO


def grid(label):
    start,days=PERIODS[label]
    t0=history.utc_date(start)
    return range(t0+300,t0+days*DAY,1800)


def pattern(t,raw):
    end=t-300
    bars=[]
    for a in range(end-36000,end,1800):
        minute=[raw.get(i) for i in range(a,a+1800,300)]
        if any(not v or v[5]<=0 for v in minute):return "missing_feature",None
        bars.append([max(x[2] for x in minute),min(x[3] for x in minute),minute[-1][4]])
    k=[]
    for j in range(17,20):
        w=bars[j-13:j+1]; ll=min(x[1] for x in w); hh=max(x[0] for x in w)
        if ll==hh:return "flat_stochastic",None
        k.append(100*(bars[j][2]-ll)/(hh-ll))
    closes=[r[2] for r in bars]; last=closes[-1]; center=mean(closes); lower=center-2*pstdev(closes)
    oscillator=mean(k)
    side=1 if last<lower and oscillator<20 else -1 if last>center and oscillator>80 else None
    return ("pattern" if side else "no_pattern"),side


def binance_day(day):
    symbol="ETHUSDT";date=datetime.fromtimestamp(day,timezone.utc).date().isoformat()
    name=f"{symbol}-5m-{date}.zip"; archive=BINCACHE/name
    if not archive.exists(): external((symbol,day))
    expected,filename=archive.with_name(name+".CHECKSUM").read_text().split()
    assert filename.lstrip("*")==name and digest(archive.read_bytes())==expected
    rows=[]
    with ZipFile(archive) as z:
        with z.open(name[:-3]+"csv") as stream:
            for r in csv.reader(TextIOWrapper(stream,encoding="utf-8")):
                if r[0]=="open_time":continue
                a,b=int(r[0]),int(r[6]);scale=1000 if a<10**14 else 1000000
                assert a//scale%300==0 and b//scale==a//scale+299
                item=[a//scale,*map(float,r[1:6])]
                assert day<=item[0]<day+DAY and min(item[1:5])>0 and item[5]>=0
                rows.append(item)
    assert len({r[0] for r in rows})==len(rows)
    return rows,dict(day=day,url="https://data.binance.vision/data/futures/um/daily/klines/ETHUSDT/5m/"+name,sha256=expected)


def capture():
    check_protocol()
    CACHE.mkdir(exist_ok=True,parents=True)
    catalogue=json.loads((ROOT.parent/"delta-pine-liquid-replay.json").read_bytes())
    original=next(r for r in catalogue["results"] if r.get("id")==1829)
    assert original["source_sha256"]==SOURCE
    saved=CACHE/"source.md"
    if not saved.exists():
        url=original["source"].replace("github.com/","raw.githubusercontent.com/").replace("/blob/","/")
        with urlopen(url,timeout=20) as handle:body=handle.read()
        assert digest(body)==SOURCE
        saved.write_bytes(body)
    assert digest(saved.read_bytes())==SOURCE
    pack_ref=json.loads(gzip.decompress(history.PACK.read_bytes()))
    old={(v["venue"],v["kind"],v["s"],v["start"]):v for v in (pack_ref if isinstance(pack_ref,list) else pack_ref["records"])}
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    ref=json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    pack=dict(protocol=PROTO,source_sha256=SOURCE,products={k:ref[k+"_products"] for k in ("demo","production")},blocks={})
    alt_public_capture.CACHE=CACHE;CACHE.mkdir(exist_ok=True)
    for label,(start,days) in PERIODS.items():
        t0=history.utc_date(start); allrows=[];receipts=[]
        for day in range(t0-DAY,t0+days*DAY,DAY):
            rows,receipt=binance_day(day);allrows.extend(rows);receipts.append(receipt)
        bins={r[0]:r for r in allrows}
        assert len(bins)==len(allrows)
        needed=defaultdict(set)
        for t in grid(label):
            if pattern(t,bins)[1]:
                needed[t//DAY*DAY].update(range(t-60,t+601,60))
        record=dict(binance=allrows,binance_receipts=receipts)
        if label=="sep25":
            record["production"]=old_venue("production",needed,old)
        else:
            native=load(label,manifest)
            minutes=set().union(*needed.values())
            record["demo"]=dict(series={s:[[r[k] for k in KEYS] for tt in sorted(minutes) if (r:=native[s].get(tt))] for s in NAMES},receipts=manifest[label])
            with ThreadPoolExecutor(6) as pool:
                replies=list(pool.map(source_job,[(s,"1m",clocks) for clocks in needed.values() for s in NAMES]))
            series=defaultdict(list)
            for reply in replies:series[reply["symbol"]].extend(reply.pop("rows"))
            record["production"]=dict(series=series,receipts=replies)
        pack["blocks"][label]=record
    raw=serial(pack)
    if INPUT.exists():assert gzip.decompress(INPUT.read_bytes())==raw
    else:INPUT.write_bytes(gzip.compress(raw,mtime=0))


def endpoint(series,meta,t,side):
    pnl=0.0
    for s in S:
        a=series[s].get(t);b=series[s].get(t+600)
        if a is None or b is None or min(a["volume"],b["volume"])<3:return None
        qty=3*float(meta[s]["contract_value"])
        pnl+=qty*(side*(b["open"]-a["open"])-0.00089*(a["open"]+b["open"]))
    return pnl


def gate(prior,side,date):
    assert all(d<date for d in prior)
    daily=[vals[side] for vals in prior.values() if side in vals]
    n=len(daily);wins=sum(v>0 for v in daily)
    return dict(observed=n,wins=wins,day_mean=mean(daily) if daily else None,keep=wins>=2 and 2*wins>n and sum(daily)>0)


def summarize(events):
    vals=[v for v in events if v is not None]
    return dict(observed=len(vals),missing=len(events)-len(vals),wins=sum(v>0 for v in vals),net=sum(vals) if vals else None)


def run(pack):
    assert PROTO==pack["protocol"] and SOURCE==pack["source_sha256"]
    prior={};blocks={}
    for label,(start,days) in PERIODS.items():
        record=pack["blocks"][label]
        ext={r[0]:r for r in record["binance"]};series={v:tape(record[v]["series"]) for v in ("production","demo") if v in record}
        signs=[];kept=[];byday=[];all_out=[];ret_out=[];skip_out=[]
        for day in range(history.utc_date(start),history.utc_date(start)+days*DAY,DAY):
            admissions={side:gate(prior,side,day) for side in (1,-1)}
            group=defaultdict(list);states=Counter()
            for t in range(day+300,day+DAY,1800):
                reason,side=pattern(t,ext);states[reason]+=1
                if side is None:continue
                signs.append((t,side))
                selected=admissions[side]["keep"]
                if selected:kept.append((t,side))
                net=endpoint(series["production"],pack["products"]["production"],t,side)
                all_out.append(net);(ret_out if selected else skip_out).append(net)
                if net is not None:group[side].append(net)
                assert t+660<=day+DAY
            byday.append(dict(day=day,admission=admissions,states=states,seen={s:summarize(vals) for s,vals in group.items()}))
            prior[day]={s:mean(vals) for s,vals in group.items() if vals}
        block=dict(clocks=len(grid(label)),daily=byday,pattern_calls=len(signs),retained=len(kept),side_counts=Counter(v for _,v in signs),
                   endpoints={k:summarize(v) for k,v in (("all",all_out),("retained",ret_out),("skipped",skip_out))})
        if label!="sep25":
            block["venues"]={}
            for venue,book in series.items():
                block["venues"][venue]={}
                for arm,offers in (("renewed",kept),("unfiltered",signs)):
                    verdict=evaluate(offers,book,pack["products"][venue])
                    verdict.pop("events")
                    opposite=[(t,-side) for t,side in offers]
                    long_only=[(t,1) for t,_ in offers]
                    verdict["account_controls"]={k:evaluate(ds,book,pack["products"][venue])["account"]
                                                 for k,ds in (("reverse",opposite),("long",long_only))}
                    block["venues"][venue][arm]=verdict
        blocks[label]=block
    return dict(protocol=PROTO,input_sha256=digest(INPUT.read_bytes()),orders=0,blocks=blocks)


if __name__=="__main__":
    parser=ArgumentParser();parser.add_argument("--capture",action="store_true");parser.add_argument("--write",action="store_true");args=parser.parse_args()
    check_protocol()
    if args.capture:capture()
    r=run(json.loads(gzip.decompress(INPUT.read_bytes())))
    encoded=serial(r)
    if args.write:RESULT.write_bytes(gzip.compress(encoded,mtime=0))
    assert gzip.decompress(RESULT.read_bytes())==encoded
    for name,v in r["blocks"].items():print(name,v["clocks"],v["pattern_calls"],v["retained"],v["endpoints"])

