from concurrent.futures import ThreadPoolExecutor
from csv import reader,writer
from gzip import GzipFile
from hashlib import sha256
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
BASE="https://datasets.tardis.dev/v1"
END=1622505840000000
REV="7853bb2bf262c4567ac238d3552d97f0e50cb801"
SIBLING=f"https://raw.githubusercontent.com/fmzquant/strategies/{REV}/"+quote("三均线系统Exodus.md")


def fetch(spec):
    product,kind=spec
    venue,symbol={"coin":("binance-delivery","ETHUSD_PERP"),"linear":("binance-futures","ETHUSDT")}[product]
    url=f"{BASE}/{venue}/{kind}/2021/06/01/{symbol}.csv.gz"
    if kind=="liquidations":
        with urlopen(url,timeout=30) as response:
            blob=response.read(2_000_001)
        assert 0<len(blob)<2_000_001
        rows=None
        ext="csv.gz"
    else:
        out=io.StringIO(newline="")
        w=writer(out,lineterminator="\n")
        with urlopen(url,timeout=30) as response,GzipFile(fileobj=response) as response_gz:
            r=reader(io.TextIOWrapper(response_gz,encoding="utf-8",newline=""))
            head=next(r)
            assert head[:4]==["exchange","symbol","timestamp","local_timestamp"]
            w.writerow(head)
            rows=0
            last=1622505600000000
            for row in r:
                assert row[:2]==[venue,symbol]
                t=int(row[3])
                assert t>=last
                if t>END: break
                rows+=1
                w.writerow(row)
                last=t
            else: raise ValueError("archive truncated")
            assert rows>0
        blob=out.getvalue().encode()
        ext="csv"
    p=ROOT/f"eth-{product}-{kind}.{ext}"
    p.write_bytes(blob)
    return p.name,{"url":url,"sha256":sha256(blob).hexdigest(),"rows":rows,"ends_us":END if rows else None}


def archive_status(cm,symbol):
    root=f"https://data.binance.vision/data/futures/{cm}/daily/liquidationSnapshot/{symbol}"
    url=f"{root}/{symbol}-liquidationSnapshot-2021-06-01.zip"
    try:
        with urlopen(url,timeout=20) as r:
            raw=r.read(2_000_001)
            assert len(raw)<2_000_001
            status=r.status
        (ROOT/f"{symbol}-official-snapshot.zip").write_bytes(raw)
    except HTTPError as exc:
        status=exc.code
        raw=exc.read(2048)
    return symbol,{"url":url,"http":status,"bounded_response_bytes":len(raw),"sha256":sha256(raw).hexdigest()}


if __name__=="__main__":
    with ThreadPoolExecutor(6) as pool:
        receipts=dict(pool.map(fetch,[(f,k) for f in ("coin","linear") for k in ("liquidations","quotes","trades")]))
        official=dict(pool.map(lambda p:archive_status(*p),[("cm","BTCUSD_PERP"),("cm","ETHUSD_PERP"),("um","BTCUSDT"),("um","ETHUSDT")]))
    with urlopen(SIBLING,timeout=25) as r:
        sib=r.read(150_000)
    (ROOT/"same-author-three-ma.md").write_bytes(sib)
    receipt={"tardis_ETH":receipts,"official_snapshot_exact_date":official,
             "same_author_source":{"url":SIBLING,"sha256":sha256(sib).hexdigest()}}
    (ROOT/"stage4756r96.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(receipt,ensure_ascii=False))
