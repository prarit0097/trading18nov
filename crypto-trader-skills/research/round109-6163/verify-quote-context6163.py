"""Cross-check the frozen public ETH quote against issuer spot prints during its lifetime."""
import argparse
import csv
from datetime import datetime, UTC
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

URL="https://public.bybit.com/spot/ETHUSDT/ETHUSDT_2026-12-01.csv.gz"
NAME="ETHUSDT_2026-12-01.csv.gz"

def millis(text):
    return int(datetime.fromisoformat(text).timestamp()*1000)

def capture(out):
    path=out/NAME
    with urlopen(Request(URL,headers={"User-Agent":"Public-trade-archive-verification/1.0"}),timeout=25) as body:
        assert body.status==200
        meta={k:body.headers.get(k) for k in ("ETag","Last-Modified")}
        raw=body.read(30_000_001)
    assert len(raw)<=30_000_000 and raw[:2]==b"\x1f\x8b"
    path.write_bytes(raw)
    return path,{"url":URL,"file":NAME,"sha256":sha256(raw).hexdigest(),"bytes":len(raw),"response":meta}

def window(path,quotes):
    clocks={name:(millis(q["server_utc"]),millis(q["quote_expiry_utc"])) for name,q in quotes.items()}
    first=min(start for start,end in clocks.values())
    last=max(end for start,end in clocks.values())
    rows=[]
    count=0
    previous=None
    day_lo=millis("2026-12-01T00:00:00+00:00")
    with gzip.open(path,"rt",encoding="utf-8",newline="") as stream:
        reader=csv.DictReader(stream)
        assert {"timestamp","price","side"} <= set(reader.fieldnames)
        for row in reader:
            time=int(row["timestamp"])
            assert day_lo<=time<day_lo+86400000 and (previous is None or previous<=time)
            previous=time
            count+=1
            if first-30_000<=time<=last:
                price=D(row["price"])
                assert price>0
                rows.append((time,price,row["side"]))
    resolved={}
    for host,(issued,expires) in clocks.items():
        leading=[r for r in rows if r[0]<=issued]
        held=[r for r in rows if issued<=r[0]<expires]
        assert leading and held
        anchor=leading[-1]
        assert max(r[0] for r in leading)==anchor[0]
        low,high=min(r[1] for r in held),max(r[1] for r in held)
        resolved[host]={"first_lookback_as_of_print":{"time_utc":datetime.fromtimestamp(anchor[0]/1000,UTC).isoformat(),"price":str(anchor[1]),
                        "age_ms":issued-anchor[0],"side":anchor[2]},
                        "reference_price":quotes[host]["reference_price_usdt_per_eth"],
                        "reference_minus_last_trade":str(D(quotes[host]["reference_price_usdt_per_eth"])-anchor[1]),
                        "prints_during_offer_lifetime":len(held),"low":str(low),"high":str(high)}
    return {"full_day_prints":count,"frozen_offer_lifetimes":resolved}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prior",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    prior=json.loads(args.prior.read_bytes())
    assert prior["product_id"]=="164529"
    q=prior["frozen_quote"]
    assert q["strike_usdt_per_eth"]==1700 and q["apy_e8"]==915384631
    source,receipt=capture(args.out)
    audit=window(source,q["per_host"])
    report={"id":6163,"reference_sha256":sha256(args.prior.read_bytes()).hexdigest(),
            "public_trade_receipt":receipt,"market":audit,
            "coverage":[[6163,"Pending · ETH offer checked against the issuer trade archive",
                         "December 1 public ETHUSDT spot prints independently confirm the market context during both short-lived frozen offer windows. The quote alone leaves confirmed APY, maturity fixing and credited amount unresolved."]],
            "results":[],"scope":"Last observed issuer spot prints and time-bounded price ranges only. An offered APR needs confirmed subscription and a settled funding record."}
    path=args.out/"quote-trade-context6163.json"
    path.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(audit))
    print(sha256(path.read_bytes()).hexdigest())
