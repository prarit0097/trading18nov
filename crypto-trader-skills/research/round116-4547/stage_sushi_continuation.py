"""Collect and verify the intervening SUSHI book updates and decision-minute quotes."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from gzip import decompress
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

START = datetime.fromisoformat("2022-06-01T00:00:00+00:00")
SYMBOL = "sushiusdt"
BASE = "https://api.tardis.dev/v1/data-feeds/binance-futures"


def capture(root, mode, offset, minutes, channels):
    filters = [{"channel":channel,"symbols":[SYMBOL]} for channel in channels]
    query = urlencode({"from":"2022-06-01","offset":offset,"sliceSize":minutes,
                       "filters":json.dumps(filters,separators=(",",":"))})
    url = BASE+"?"+query
    path = root / f"tardis-sushiusdt-20220601-{mode}{offset:03}-{offset+minutes-1:03}.jsonl"
    if not path.is_file():
        req = Request(url,headers={"Accept-Encoding":"gzip"})
        with urlopen(req,timeout=25) as response:
            packed = response.read(16_000_001)
            assert response.status == 200 and 0<len(packed)<16_000_001
            body = decompress(packed) if response.headers.get("Content-Encoding")=="gzip" else packed
        assert 0<len(body)<80_000_000
        path.write_bytes(body)
    data = path.read_bytes()
    previous = None
    n = 0
    sequence_start = sequence_end = None
    gaps = []
    pending_gap = None
    quote_snapshots = []
    minimum = offset*60
    maximum = (offset+minutes)*60
    for line in data.splitlines():
        if not line:
            if pending_gap is None:
                pending_gap = {"last_event_seconds":previous,"previous_depth_final_id":sequence_end}
                gaps.append(pending_gap)
            sequence_end = None
            continue
        stamp, raw = line.split(b" ", 1)
        collector = (datetime.fromisoformat(stamp.decode())-START).total_seconds()
        assert minimum<=collector<maximum and (previous is None or previous<=collector)
        previous=collector
        event=json.loads(raw)
        market,channel=event["stream"].split("@",1)
        assert market==SYMBOL and (channel in channels or (channel=="depth@0ms" and "depth" in channels))
        payload=event["data"]
        if pending_gap is not None:
            pending_gap.update(next_event_seconds=collector,next_depth_previous_id=payload.get("pu"))
            pending_gap = None
        if channel=="depthSnapshot":
            quote_snapshots.append({"collector_seconds":collector,"last_update_id":payload["lastUpdateId"]})
        if mode=="depth" and "U" in payload:
            if sequence_end is not None:
                assert payload["pu"]==sequence_end,(path.name,payload["pu"],sequence_end)
            if sequence_start is None:
                sequence_start=payload["pu"]
            sequence_end=payload["u"]
        n+=1
    assert n>0 and (mode!="depth" or sequence_end is not None)
    print(path.name,len(data),n,flush=True)
    return {"file":path.name,"url":url,"offset_min":offset,"span_min":minutes,
            "channels":list(channels),"bytes":len(data),"sha256":sha256(data).hexdigest(),
            "rows":n,"predecessor_update_id":sequence_start,"final_update_id":sequence_end,
            "disconnects":gaps,"snapshots":quote_snapshots}


def main(root):
    root.mkdir(exist_ok=True,parents=True)
    depth=[("depth",n,min(10,271-n),("depthSnapshot","depth")) for n in range(106,271,10)]
    quotes=[("quote",n,1,("bookTicker","trade")) for n in (165,180,225,240,255,270,285)]
    with ThreadPoolExecutor(max_workers=4) as workers:
        receipts=list(workers.map(lambda j:capture(root,*j),depth+quotes))
    rows=receipts[:len(depth)]
    for a,b in zip(rows,rows[1:]):
        assert a["offset_min"]+a["span_min"]==b["offset_min"]
        if a["final_update_id"]!=b["predecessor_update_id"]:
            assert (a["disconnects"] and a["disconnects"][-1].get("next_event_seconds") is None
                    or b["disconnects"] and b["disconnects"][0]["last_event_seconds"] is None)
    for name,values in (("depth",rows),("quotes",receipts[len(depth):])):
        target=root/f"sushi-continuation-{name}-manifest.json"
        payload=(json.dumps(values,indent=2)+"\n").encode()
        target.write_bytes(payload)
        print(name,sha256(payload).hexdigest(),sum(row["rows"] for row in values),flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    main(parser.parse_args().root)
