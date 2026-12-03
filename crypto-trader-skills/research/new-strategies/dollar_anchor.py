"""Replay fixed EUR and PAXG spot signals against historical Delta public execution."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import gzip
import json
import sys

import alt_public_capture as public
from basket_replay import SYMBOLS
from btc_print_capture import get
from crosslead_v2 import load
from lag_response import clocks
from peer_public_capture import source_job
from shock_recovery import BLOCKS, ROOT, cut, evaluate, indexed

PROTOCOL="0086efaa9280c010106c149fae385cd96bfdeecc4c24295ad507c8d9c92228df"
CACHE=Path("F:/Trade-research-scratch/dollar-anchor")
SPOT=ROOT/"dollar_anchor_inputs.json.gz"
MARKETS=ROOT/"dollar_anchor_markets.json.gz"
RESULT=ROOT/"dollar_anchor_results.json.gz"
COINBASE=ROOT/"dual_usd_spot.json.gz"
PAIRS=("EURUSDT","PAXGUSDT")
HURDLE=Decimal(".00178")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pack(path,data):
    raw=gzip.compress(json.dumps(data,separators=(",",":"),sort_keys=True,allow_nan=False).encode(),mtime=0)
    if path.exists():assert path.read_bytes()==raw
    else:path.write_bytes(raw)


def decode(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def slots(label):
    return [t for t in clocks(label) if datetime.fromtimestamp(t,timezone.utc).weekday()<5 and 13<=t%86400//3600<16]


def read_archive(job):
    pair, day, selected=job
    date=datetime.fromtimestamp(day,timezone.utc).date().isoformat()
    filename=f"{pair}-5m-{date}.zip"
    url=f"https://data.binance.vision/data/spot/daily/klines/{pair}/5m/{filename}"
    path=CACHE/filename; sha=CACHE/(filename+".CHECKSUM")
    if not sha.exists():sha.write_bytes(get(url+".CHECKSUM"))
    expected, archive=sha.read_text().split()
    assert archive.lstrip("*")==filename
    if not path.exists():
        data=get(url);assert sha256(data).hexdigest()==expected
        path.write_bytes(data)
    assert digest(path)==expected
    rows={};all_minutes=set()
    with ZipFile(path) as z:
        assert z.namelist()==[filename[:-4]+".csv"]
        with z.open(z.namelist()[0]) as stream:
            for r in csv.reader(b.decode("ascii") for b in stream):
                usec=int(r[0]);t=usec//1000000
                assert len(r)==12 and usec==t*1000000 and int(r[6])==usec+300000000-1
                assert day<=t<day+86400 and t%300==0 and t not in all_minutes
                all_minutes.add(t)
                o,h,l,c,v=map(Decimal,r[1:6]);assert 0<l<=min(o,c)<=max(o,c)<=h and v>=0
                if t in selected:rows[t]=[t,r[4],r[5]]
    return dict(pair=pair,date=date,url=url,sha256=expected,source_rows=len(all_minutes),rows=sorted(rows.values()))


def capture():
    CACHE.mkdir(exist_ok=True,parents=True)
    external=decode(COINBASE); periods={}
    for label in BLOCKS:
        stamps={t-delay for t in slots(label) for delay in (1500,600)}
        coin=[r for r in external["blocks"][label]["USDT-USD"] if r[0] in stamps]
        jobs=[(pair,day,stamps) for day in sorted({t//86400*86400 for t in stamps}) for pair in PAIRS]
        with ThreadPoolExecutor(4) as pool:archives=list(pool.map(read_archive,jobs))
        periods[label]=dict(coinbase_usdt=coin,archives=archives)
    pack(SPOT,dict(protocol=PROTOCOL,coinbase_sha256=digest(COINBASE),periods=periods))


def classify(t,series):
    before,after=t-1500,t-600
    for table in series:
        if any(k not in table or table[k][0]<=0 or table[k][1]<=0 for k in (before,after)):
            return "missing",None,None
    usd=series[-1]
    returns=[table[after][0]*usd[after][0]/(table[before][0]*usd[before][0])-1 for table in series[:-1]]
    if returns[0]*returns[1]<=0:return "no_consensus",None,returns
    direction=1 if returns[0]>0 else -1
    return ("primary" if min(map(abs,returns))>HURDLE else "below_hurdle"),direction,returns


def get_signals(external):
    out={}
    for label,packet in external["periods"].items():
        inputs={p:[r for f in packet["archives"] if f["pair"]==p for r in f["rows"]] for p in PAIRS}
        tables=[]
        for rows in [inputs[p] for p in PAIRS]+[packet["coinbase_usdt"]]:
            table={r[0]:[Decimal(str(x)) for x in r[1:]] for r in rows}
            assert len(table)==len(rows);tables.append(table)
        observations=[];groups={"primary":[],"consensus_diagnostic":[]}
        for t in slots(label):
            reason,sign,moves=classify(t,tables)
            observations.append(dict(t=t,reason=reason,direction=sign,returns=[str(v) for v in moves] if moves else None))
            if sign:
                basket=(t,dict.fromkeys(SYMBOLS,sign))
                groups["consensus_diagnostic"].append(basket)
                if reason=="primary":groups["primary"].append(basket)
        out[label]=(observations,groups)
    return out


def capture_markets(signals):
    public.CACHE=CACHE/"delta";public.CACHE.mkdir(exist_ok=True,parents=True)
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    reference=decode(ROOT/"shock_recovery_inputs.json.gz")
    target={k:reference[k] for k in ("demo_products","production_products","production_product_receipts")}
    target.update(spot_sha256=digest(SPOT),periods={})
    for label,(_,groups) in signals.items():
        by_day=defaultdict(set)
        for t,_ in groups["consensus_diagnostic"]:
            for u in range(t-60,t+601,60):by_day[u//86400].add(u)
        stamps={u for group in by_day.values() for u in group}
        demo=load(label,manifest);names=[*SYMBOLS,*("MARK:"+s for s in SYMBOLS)]
        jobs=[(s,"1m",group) for group in by_day.values() for s in names]
        with ThreadPoolExecutor(4) as pool:pro=list(pool.map(source_job,jobs))
        target["periods"][label]=dict(demo={s:cut(demo[s],stamps) for s in names},
            demo_manifest=manifest[label],production=pro)
    pack(MARKETS,target)


def run():
    assert sha256((ROOT/"dollar_anchor_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    if "--capture" in sys.argv:capture()
    spot=decode(SPOT);assert spot["protocol"]==PROTOCOL and spot["coinbase_sha256"]==digest(COINBASE)
    signals=get_signals(spot)
    if "--capture" in sys.argv:capture_markets(signals)
    tape=decode(MARKETS);assert tape["spot_sha256"]==digest(SPOT)
    report=dict(spot_sha256=digest(SPOT),markets_sha256=digest(MARKETS),periods={},orders=0)
    for label,(observations,groups) in signals.items():
        block=tape["periods"][label]; production=defaultdict(list)
        for receipt in block["production"]:production[receipt["symbol"]].extend(receipt["rows"])
        for rows in production.values():assert len(rows)==len({r[0] for r in rows})
        scores={}
        for kind,events in groups.items():
            scores[kind]={v:evaluate(indexed(rows),tape[v+"_products"],events)
                          for v,rows in (("demo",block["demo"]),("production",production))}
        counts=Counter(r["reason"] for r in observations)
        report["periods"][label]=dict(counts=counts,observations=observations,scores=scores)
        print(label,counts,[(k,v,b["standalone"]["n"],b["standalone"]["totals"]["net"],b["account"]["terminal_net"])
                            for k,vv in scores.items() for v,b in vv.items()])
    pack(RESULT,report)


if __name__=="__main__":run()
