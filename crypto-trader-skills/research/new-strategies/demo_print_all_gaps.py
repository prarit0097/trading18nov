"""Cross-check every previously identified large demo market/minute gap."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import gzip
import json

from openlot_802_capture import BASE
from demo_print_crosscheck import SOURCE

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"demo_print_all_gaps.json.gz"


def known():
    data=json.loads(gzip.decompress(SOURCE.read_bytes()),parse_float=D)
    keys={}
    for r in data["outliers"]:
        key=(r["coin"],r["exit"])
        value=(r["trade_open"],D(r["mark_open"]))
        assert key not in keys or keys[key]==value
        keys[key]=value
    assert len(keys)==80
    return keys


def pages(keys):
    blocks=defaultdict(list)
    for symbol,t in keys:
        blocks[symbol,t//86400].append(t)
    return [dict(venue=v,symbol=name,day=day,start=min(ts),end=max(ts)) for v in BASE
            for (s,day),ts in sorted(blocks.items()) for name in (s,"MARK:"+s)]


def source_url(p):
    return BASE[p["venue"]]+"history/candles?"+urlencode({
        "symbol":p["symbol"],"resolution":"5m","start":p["start"],"end":p["end"],
    })


def fetch(p):
    url=source_url(p)
    with urlopen(Request(url,headers={"User-Agent":"public-candle-reconciliation/1"}),timeout=15) as response:
        raw=response.read()
    return dict(p,url=url,hash=sha256(raw).hexdigest(),body=raw.decode("utf-8"))


def match(records):
    keys=known()
    requested=pages(keys)
    assert len(requested)==len(records)
    feeds={}
    for p,r in zip(requested,records,strict=True):
        assert all(r[k]==v for k,v in p.items()) and r["url"]==source_url(p)
        assert sha256(r["body"].encode()).hexdigest()==r["hash"]
        d=json.loads(r["body"],parse_float=D)
        assert d["success"] is True
        candles=[c for c in d["result"] if p["start"]<=c["time"]<=p["end"]]
        index={c["time"]:c for c in candles}
        assert len(index)==len(candles)
        feeds[p["venue"],p["symbol"],p["day"]]=index
    details=[];stat=Counter()
    for (s,t),(trade,mark) in sorted(keys.items()):
        d=dict(symbol=s,epoch=t,demo_gap_bp=str((trade/mark-1)*10000))
        for v in BASE:
            sides=[feeds[v,n,t//86400].get(t) for n in (s,"MARK:"+s)]
            if all(sides) and min(D(c["open"]) for c in sides)>0:
                a,b=(D(c["open"]) for c in sides)
                gap=(a/b-1)*10000
                d[v]=dict(trade_open=str(a),mark_open=str(b),trade_volume=str(sides[0]["volume"]),gap_bp=str(gap))
                if v=="demo":
                    stat["demo_archive_matches"]+=(a,b)==(trade,mark)
                else:
                    stat["production_priced"]+=1
                    stat["production_over_500bp"]+=abs(gap)>500
                    stat["production_within_50bp"]+=abs(gap)<=50
            else:
                d[v]=None
                stat[v+"_missing"]+=1
        details.append(d)
    return dict(counts=dict(stat),matches=details)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("--fetch",action="store_true")
    if p.parse_args().fetch:
        with ThreadPoolExecutor(max_workers=4) as pool:
            data=list(pool.map(fetch,pages(known())))
        z=dict(input_sha256=sha256(SOURCE.read_bytes()).hexdigest(),original_http=data,results=match(data))
        with OUT.open("xb") as handle:
            handle.write(gzip.compress(json.dumps(z,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    z=json.loads(gzip.decompress(OUT.read_bytes()))
    assert z["input_sha256"]==sha256(SOURCE.read_bytes()).hexdigest()
    assert match(z["original_http"])==z["results"]
    print(len(z["original_http"]),"public source pages",z["results"]["counts"])
