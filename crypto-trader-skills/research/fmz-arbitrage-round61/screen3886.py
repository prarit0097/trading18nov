"""Screen the first free public day after original publication for default spot triggers."""
from datetime import UTC,datetime
from decimal import Decimal as D
from itertools import islice
from pathlib import Path
from collections import Counter
import gzip
import csv
import json
from hashlib import file_digest

ROOT=Path(__file__).parent
SOURCES=ROOT.parent.parent/"round58"/"triangle39"
DAY="2020-04-01"
ORIGIN=int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())*1000000
CLOCK=range(ORIGIN,ORIGIN+86400_000_000,300000)
FEE={"Binance":D(".1"),"Huobi":D(".2")}

def sample(venue):
    file=SOURCES/f"{DAY}-{venue.lower()}-BTCUSDT-quotes.csv.gz"
    with gzip.open(file,"rt",encoding="ascii",newline="") as f:
        rec=iter(csv.DictReader(f))
        old,last=next(rec,None),None
        for t in CLOCK:
            while old and int(old["local_timestamp"])<=t:
                assert old["symbol"]=="BTCUSDT" and old["exchange"]==venue.lower()
                last,old=old,next(rec,None)
            if last and last["bid_price"] and last["ask_price"]:
                bid,ask=D(last["bid_price"]),D(last["ask_price"])
                if 1000<=bid<ask<=9000:
                    yield (int(last["local_timestamp"]),bid,ask,last["bid_amount"],last["ask_amount"])
                    continue
            yield None

def main():
    records={"counts":Counter(),"max_gaps":{},"witnesses":{}}
    both=("Binance","Huobi")
    fees=[FEE[b]/100 for b in both]
    for time,*tick in zip(CLOCK,*(sample(ex) for ex in both),strict=True):
        if None in tick:
            continue
        records["counts"]["usable"]+=1
        for i in (0,1):
            copper=tick[i]
            purchase=tick[1-i]
            label=f"sell_{both[i]}"
            gap=copper[1]*(1-fees[i])-purchase[2]*(1+fees[1-i])
            if gap>=3:
                records["counts"][label]+=1
                if time-min(copper[0],purchase[0])<=1_000_000:
                    records["counts"][label+" <=1s"]+=1
                    records["witnesses"].setdefault(label,{
                        "time":time,"gap":gap,"sell":copper,"buy":purchase})
            if label not in records["max_gaps"] or records["max_gaps"][label]["gap"]<gap:
                records["max_gaps"][label]={"gap":gap,"time":time,"age_us":[time-copper[0],time-purchase[0]]}
    for venue in both:
        file=SOURCES/f"{DAY}-{venue.lower()}-BTCUSDT-quotes.csv.gz"
        with file.open("rb") as stream:
            records.setdefault("files",{})[venue]={"filename":file.name,"sha256":file_digest(stream,"sha256").hexdigest()}
    records["fees_pct"]=FEE
    (ROOT/"screen3886.json").write_text(json.dumps(records,indent=2,default=str)+"\n",encoding="utf8",newline="\n")
    print(records,flush=True)
if __name__=="__main__":
    main()
