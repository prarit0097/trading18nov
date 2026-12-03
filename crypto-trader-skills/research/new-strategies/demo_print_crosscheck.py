"""Compare the two largest demo SOL exit-price distortions against production."""
from argparse import ArgumentParser
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import gzip
import json

from openlot_802_capture import BASE

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"deadline_mark_sensitivity.json.gz"
OUT = ROOT/"demo_print_crosscheck.json.gz"


def record(venue, symbol, epoch):
    url=BASE[venue]+"history/candles?"+urlencode(
        dict(symbol=symbol,resolution="5m",start=epoch-300,end=epoch+300)
    )
    with urlopen(Request(url,headers={"User-Agent":"public-candle-reconciliation/1"}),timeout=12) as response:
        data=response.read()
    text=data.decode("utf-8")
    return dict(url=url, sha256=sha256(data).hexdigest(), body=text)


def inspect(item, epoch):
    raw=item["body"].encode()
    assert sha256(raw).hexdigest()==item["sha256"]
    data=json.loads(raw,parse_float=D)
    assert data["success"] is True
    rows=[r for r in data["result"] if r["time"]==epoch]
    if len(rows)!=1:
        raise ValueError("Matched candle unavailable")
    row=rows[0]
    assert D(0)<row["low"]<=row["open"]<=row["high"]
    return row


def expected_examples():
    result=json.loads(gzip.decompress(SOURCE.read_bytes()))
    examples={}
    for r in result["outliers"]:
        key=(r["coin"],r["exit"])
        examples.setdefault(key,r)
        if len(examples)==2:
            break
    assert len(examples)==2 and {k[0] for k in examples}=={"SOLUSD"}
    return examples


def collect():
    return dict(source_sha256=sha256(SOURCE.read_bytes()).hexdigest(),windows=[
        dict(symbol=s,epoch=t,replies={v:{k:record(v,k,t) for k in (s,"MARK:"+s)} for v in BASE})
        for s,t in expected_examples()
    ])


def verify(data):
    assert data["source_sha256"]==sha256(SOURCE.read_bytes()).hexdigest()
    examples=expected_examples()
    assert len(data["windows"])==len(examples)
    for w in data["windows"]:
        s,t=w["symbol"],w["epoch"]
        p=examples[s,t]
        rows={v:{symbol:inspect(receipt,t) for symbol,receipt in replies.items()}
              for v,replies in w["replies"].items()}
        for v, replies in w["replies"].items():
            for k, reply in replies.items():
                expected=BASE[v]+"history/candles?"+urlencode(
                    dict(symbol=k,resolution="5m",start=t-300,end=t+300))
                assert reply["url"]==expected
        d,live=rows["demo"],rows["production"]
        assert d[s]["open"]==D(str(p["trade_open"])) and d["MARK:"+s]["open"]==D(p["mark_open"])
        print(t, {v:{k:(str(z["open"]),str(z["volume"])) for k,z in b.items()} for v,b in rows.items()})
        print("absolute open-to-mark deviation (bp)",
              {v: str((abs(b[s]["open"]/b["MARK:"+s]["open"]-1)*10000).quantize(D(".01")))
               for v,b in rows.items()})


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("--fetch",action="store_true")
    if cli.parse_args().fetch:
        data=collect()
        verify(data)
        raw=json.dumps(data,sort_keys=True,separators=(",",":")).encode()
        with OUT.open("xb") as f:
            f.write(gzip.compress(raw,mtime=0))
    verify(json.loads(gzip.decompress(OUT.read_bytes())))
