"""Capture causal native trades and bookTicker at selected #4547 stop minutes."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from gzip import decompress
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen

DAY = "2022-06-01"
START = datetime.fromisoformat(DAY).replace(tzinfo=timezone.utc)
URL = "https://api.tardis.dev/v1/data-feeds/binance-futures"


def record(root,symbol,offset):
    channels = ("trade","bookTicker")
    filters = [{"channel":channel,"symbols":[symbol.lower()]} for channel in channels]
    route = URL+"?"+urlencode({"from":DAY,"offset":offset,"sliceSize":1,
                               "filters":json.dumps(filters,separators=(",",":"))})
    path = root/f"tardis-{symbol.lower()}-20220601-stop{offset:03}.jsonl"
    if not path.is_file():
        request = Request(route,headers={"Accept-Encoding":"gzip"})
        with urlopen(request,timeout=20) as rsp:
            packed = rsp.read(8_000_001)
            encoding = rsp.headers.get("Content-Encoding")
            assert rsp.status==200 and 0<len(packed)<8_000_001
        data = decompress(packed) if encoding=="gzip" else packed
        assert 0<len(data)<24_000_000 and data.endswith(b"\n")
        temp = path.with_suffix(".part")
        temp.write_bytes(data)
        temp.replace(path)
    body = path.read_bytes()
    seen = dict.fromkeys(channels,0)
    last = None
    for raw in body.splitlines():
        assert raw, f"collector disconnect in decision minute {offset}"
        stamp,payload=raw.split(b" ",1)
        time=(datetime.fromisoformat(stamp.decode())-START).total_seconds()
        assert offset*60<=time<(offset+1)*60 and (last is None or last<=time)
        last=time
        event=json.loads(payload)
        market,channel=event["stream"].split("@",1)
        assert market==symbol.lower() and channel in channels and event["data"]["s"]==symbol
        seen[channel]+=1
    assert all(seen.values())
    return {"file":path.name,"url":route,"offset_min":offset,"span_min":1,
            "channels":list(channels),"counts":seen,"bytes":len(body),"sha256":sha256(body).hexdigest()}


def main(root,symbol,minutes):
    root.mkdir(exist_ok=True,parents=True)
    assert minutes and len(minutes)==len(set(minutes)) and all(0<=x<1440 for x in minutes)
    manifest = root/f"{symbol}-stop-quotes-manifest.json"
    if manifest.exists():
        cached = json.loads(manifest.read_bytes())
        minutes = sorted(set(minutes) | {row["offset_min"] for row in cached})
    with ThreadPoolExecutor(max_workers=4) as executor:
        rows=list(executor.map(lambda n:record(root,symbol,n),sorted(minutes)))
    raw=(json.dumps(rows,indent=2)+"\n").encode()
    manifest.write_bytes(raw)
    print(sha256(raw).hexdigest(),rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("symbol",choices=("AXSUSDT","ENSUSDT","PEOPLEUSDT"))
    parser.add_argument("minutes",type=int,nargs="+")
    args=parser.parse_args()
    main(args.output,args.symbol,args.minutes)
