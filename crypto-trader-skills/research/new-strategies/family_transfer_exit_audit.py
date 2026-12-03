"""Capture and check the ETH short-cover candle against finer public Delta testnet data."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
HOST = "https://cdn-ind.testnet.deltaex.org/v2"
EXIT = 1795443300


def query(route, **params):
    url = HOST+route+("?" + urlencode(params) if params else "")
    with urlopen(Request(url, headers={"Accept":"application/json","User-Agent":"Delta-public-research/1"}),timeout=15) as response:
        raw = response.read()
        data=json.loads(raw)
        assert response.status==200 and data["success"]
    return dict(url=url, sha256=sha256(raw).hexdigest(), data=data["result"])


def candles(symbol, resolution, start, end):
    return query("/history/candles", symbol=symbol, resolution=resolution, start=start, end=end)


def capture():
    out = dict(retrieved_utc=datetime.now(timezone.utc).isoformat())
    for key,s,r in (("traded_5s","ETHUSD","5s"),("traded_1m","ETHUSD","1m"),
                    ("mark_1m","MARK:ETHUSD","1m"),("traded_5m","ETHUSD","5m")):
        out[key]=candles(s,r,EXIT-60,EXIT+59)
    product=query("/products/ETHUSD")
    product["data"]={k:product["data"][k] for k in ("symbol","id","contract_value","contract_unit_currency","contract_type")}
    out["product"]=product
    recent=query("/trades/ETHUSD",start=EXIT,end=EXIT+59)
    out["recent_trades"]=recent
    times=[e["timestamp"]//5_000_000*5 for e in recent["data"]]
    out["contemporary_5s"]=candles("ETHUSD","5s",min(times),max(times)+4)
    return out


def verify(d):
    for _,r in ((k,r) for k,r in d.items() if k!="retrieved_utc"):
        assert r["url"].startswith(HOST + "/")
    hist=json.loads((HERE/"family_transfer_history.json").read_bytes())
    legs=[e["models"]["candidate"]["legs"]["ETHUSD"] for block in hist.values() for e in block["events"]
          if e.get("t")==EXIT-600]
    leg,=legs
    assert leg["exit_evidence_clock"]==EXIT and leg["exit"]==2726.3
    bars=sorted((r for r in d["traded_5s"]["data"] if EXIT<=r["time"]<EXIT+60),key=lambda r:r["time"])
    assert [r["time"] for r in bars]==list(range(EXIT,EXIT+60,5))
    minute,=[r for r in d["traded_1m"]["data"] if r["time"]==EXIT]
    assert (bars[0]["open"],max(r["high"] for r in bars),min(r["low"] for r in bars),bars[-1]["close"],
            sum(r["volume"] for r in bars))==tuple(minute[k] for k in ("open","high","low","close","volume"))
    activity=[(r["time"]-EXIT,r["volume"],r["open"],r["close"]) for r in bars if r["volume"]]
    assert activity==[(0,2,2726.3,2726.3),(55,59,1842.3,1842.3)]
    assert all(r["open"]==r["high"]==r["low"]==r["close"] for r in bars)
    assert next(r["open"] for r in d["traded_5m"]["data"] if r["time"]==EXIT)==leg["exit"]
    assert next(r["high"] for r in d["mark_1m"]["data"] if r["time"]==EXIT)<leg["exit"]
    product=d["product"]["data"]
    assert product["contract_unit_currency"]=="ETH" and Decimal(product["contract_value"])==Decimal("0.01")
    by_time=defaultdict(list)
    for t in d["recent_trades"]["data"]:
        assert t["symbol"]=="ETHUSD"
        by_time[t["timestamp"]//5_000_000*5].append(t)
    assert all(t>EXIT+60 for t in by_time)
    start,end=min(by_time),max(by_time)
    witness=[r for r in d["contemporary_5s"]["data"] if start<r["time"]<end]
    assert sorted(r["time"] for r in witness)==list(range(start+5,end,5))
    matches=nonempty=units=0
    mismatches=[]
    for r in witness:
        trades=by_time.get(r["time"],[])
        observed=sum(t["size"] for t in trades)
        if observed or r["volume"]:
            nonempty+=1
            prices=[Decimal(t["price"]) for t in trades]
            if prices and observed==r["volume"] and max(prices)==Decimal(str(r["high"])) and min(prices)==Decimal(str(r["low"])):
                matches+=1
                units+=observed
            else:
                mismatches.append(r["time"])
        else:
            assert r["volume"]==0
    print("Historical active five-second bars (offset, volume, open, close):",activity)
    print("Current independent size/price check, excluding edge bins:",len(witness),"bins,",nonempty,"active,",matches,"volume/price matched,",units,"size units in matched bins, mismatches:",mismatches)
    print("Recent trade count and covered UTC seconds:",len(d["recent_trades"]["data"]),start,end)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--collect",metavar="NEW_FILE",type=Path)
    args=parser.parse_args()
    if args.collect:
        result=capture()
        with args.collect.open("x",encoding="utf-8") as f:
            json.dump(result,f,separators=(",",":"),allow_nan=False)
            f.write("\n")
    else:
        result=json.loads((HERE/"family_transfer_exit_audit.json").read_bytes())
    verify(result)
