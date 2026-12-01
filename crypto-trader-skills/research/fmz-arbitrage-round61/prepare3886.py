"""Build causal books and ticker snapshots for the April 2020 two-venue hedge."""
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from math import gcd
import gzip
import json
import orjson
from prepare4352 import publisher, digest

ROOT=Path(__file__).parent
SHARED=ROOT.parent.parent/"round58"/"triangle39"
DAY="2020-04-01"
DAY_US=86400_000_000
T0=int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())*1000000
T1=T0+DAY_US
STEP=300000
S=100000000
VENUES=("binance","huobi")


def number(x,truncate=False):
    before,sep,after=x.partition(b".")
    if before.isdigit() and (not after or after.isdigit()):
        if not truncate: assert not after[8:].strip(b"0"),x
        return int(before)*S+(int(after[:8].ljust(8,b"0")) if sep else 0)
    y=D(x.decode())*S
    if not truncate: assert y==y.to_integral_value()
    return int(y)


def snapshots(job):
    venue,depth=job
    input_=(ROOT if depth else SHARED)/f"{DAY}-{venue}-BTCUSDT-{'book_snapshot_5' if depth else 'quotes'}.csv.gz"
    output=ROOT/f"prepared-{venue}-{'book' if depth else 'quote'}3886.json.gz"
    t,prior,event,n,grain,seen=T0,0,None,0,0,0
    with gzip.open(input_,"rb") as source, output.open("wb") as target, gzip.GzipFile(fileobj=target,mode="w",compresslevel=2,mtime=0) as stream:
        header=source.readline().strip().split(b",")
        assert len(header)==(24 if depth else 8) and header[:4]==[b"exchange",b"symbol",b"timestamp",b"local_timestamp"]
        stream.write(b"[")
        def write():
            if n:
                stream.write(b",")
            stream.write(orjson.dumps(event))
        for line in source:
            row=line.strip().split(b",")
            if row==[b""]:
                continue
            assert row[:2]==[venue.encode(),b"BTCUSDT"]
            local=int(row[3])
            assert local>=prior
            prior=local
            while t<min(local,T1):
                write()
                t+=STEP
                n+=1
            if depth:
                prices=[]
                for locations in (range(6,24,4),range(4,24,4)):
                    pxq=[]
                    for i in locations:
                        if row[i] and row[i+1]:
                            p,q=number(row[i]),number(row[i+1],truncate=True)
                            grain=gcd(grain,p)
                            if q: pxq.append([p,q])
                    prices.append(pxq)
                if all(prices):
                    assert prices[0][0][0]<prices[1][0][0]
                    event=[local,*prices,int(row[2])]
                else:
                    event=None
            else:
                if row[5] and row[6]:
                    event=[local,number(row[6]),number(row[5]),int(row[2])]
                else:
                    event=None
            seen+=1
        while t<T1:
            write()
            t+=STEP
            n+=1
        stream.write(b"]")
    assert n==288000
    return {"venue":venue,"depth":depth,"name":output.name,"sha256":digest(output),
            "raw_sha256":digest(input_),"raw_rows":seen,"observed_native_price_grid_atoms":grain}


def main():
    exact,defaults,provenance=publisher(3886)
    assert provenance["source_sha256"]=="622d635c7cf7b361bdd04f4e845f10481970064870493f2e1cbcbcf79409c6f3"
    assert defaults["StopWhenLoss"] is False and defaults["SMSAPI"]=="http://"
    refs=json.loads((ROOT/"tapes3886.json").read_bytes())
    for r in refs.values():
        assert digest(ROOT/r["filename"])==r["sha256"]
    with ProcessPoolExecutor(max_workers=4) as pool:
        staged=list(pool.map(snapshots,((v,d) for v in VENUES for d in (False,True))))
    body={"source":exact,"defaults":defaults,"publisher_provenance":provenance,"date":DAY,"t0":T0,"t1":T1,"step":STEP,
          "prepared":staged,"dataset_refs":refs,"seen_signal_reference":json.loads((ROOT/"screen3886.json").read_bytes()),
          "wallet_example": [{"BTC_atoms":0,"quote_USDT":3000},{"BTC_atoms":45_000_000,"quote_USDT":0}],
          "assumed_filters":{"minimum_base_qty":0.001,"minimum_quote_notional":10,"amount_decimal_places":6},
          "fees_pct":{"binance":0.1,"huobi":0.2}}
    (ROOT/"job3886.json").write_text(json.dumps(body,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print(staged,flush=True)

if __name__=="__main__":
    main()
