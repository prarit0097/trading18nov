"""Prepare causal half-second book frames for both authored-source comparisons."""
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC,datetime
from decimal import Decimal
from math import gcd, log10
from pathlib import Path
import gzip
import json
import orjson
from screen60 import ROOT,TAPES,STEP,FIX,digest,originals,price

DAY="2021-06-01"
T0=int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp())*1000000
END=T0+86400_000_000

def qty(x):
    value=Decimal(x.decode())*FIX
    assert value>=0
    return int(value)


def stage(slot,tape):
    venue,symbol=tape
    in_file=ROOT/f"{DAY}-{venue}-{symbol}-book_snapshot_5.csv.gz"
    out=ROOT/f"day-book60-{slot}.json.gz"
    names=(venue.encode(),symbol.encode())
    previous,latest,clock=0,None,T0
    counters={"raw":0,"written":0,"absent":0,"one_sided_or_crossed":0}
    grain=0
    with gzip.open(in_file,"rb") as data, out.open("wb") as target, gzip.GzipFile(fileobj=target,mode="wb",mtime=0,compresslevel=2) as feed:
        header=data.readline().strip().split(b",")
        assert len(header)==24
        assert header[:4]==[b"exchange",b"symbol",b"timestamp",b"local_timestamp"]
        feed.write(b"[")
        def write():
            if counters["written"]:
                feed.write(b",")
            feed.write(orjson.dumps(latest))
            counters["written"]+=1
            counters["absent"]+=int(latest is None)
        for raw_line in data:
            if not raw_line.strip():
                continue
            row=raw_line.strip().split(b",")
            assert len(row)==24 and tuple(row[:2])==names
            stamp=int(row[3])
            assert stamp>=previous
            previous=stamp
            while clock<min(stamp,END):
                write()
                clock+=STEP
            counters["raw"]+=1
            sides=[[],[]]
            for off in range(4,24,4):
                for i,pos in enumerate((off+2,off)):
                    if row[pos]:
                        px,amount=price(row[pos]),qty(row[pos+1])
                        assert px>0
                        grain=gcd(grain,px)
                        if amount:
                            sides[i].append([px,amount])
            if not all(sides) or sides[0][0][0]>=sides[1][0][0]:
                latest=None
                counters["one_sided_or_crossed"]+=1
            else:
                latest=[stamp,sides[0],sides[1],int(row[2])]
        while clock<END:
            write()
            clock+=STEP
        feed.write(b"]")
    assert counters["written"]==172800
    tick=Decimal(grain)/FIX
    assert tick>0
    info={"name":out.name,"sha256":digest(out),"raw_input_sha256":digest(in_file),
          "native_grid_observed_smallest_common_increment":str(tick),
          "native_price_decimal_places":max(0,-tick.normalize().as_tuple().exponent),
          **counters}
    print(slot,info,flush=True)
    return info


def main():
    data=json.loads((ROOT/"rate-screen60.json").read_bytes())
    scope=data["fixed_vs_current_conversion"][DAY]
    assert scope["counts"]["static_sell_A"]==358
    quote_payload={k:v for k,v in data["inputs"].items() if k.startswith(DAY)}
    for meta in quote_payload.values():
        assert digest(ROOT/meta["file"])==meta["sha256"]
    downloaded=json.loads((ROOT/"depth-manifest60.json").read_bytes())
    for meta in downloaded.values():
        assert digest(ROOT/meta["file"])==meta["sha256"]
    with ProcessPoolExecutor(max_workers=3) as group:
        workers=[group.submit(stage,i,tape) for i,tape in enumerate(TAPES)]
        staged=[f.result() for f in workers]
    # Source precision parameter must fit an executable BTC-quoted native price.
    # Keep the other author defaults intact apart from the required quoted conversion binding.
    info=originals()
    case={**info,"scope":DAY,"start_us":T0,"end_us_exclusive":END,"step_us":STEP,
          "tapes":TAPES,"prepared":staged,"quotes":quote_payload,"depth_trades":downloaded,
          "fx_anchor":scope["fx_anchor"],"starting_base_atoms_per_venue":3*FIX,
          "starting_valuation_quote_each_usdt":10000,"taker_fee_bps":20,
          "grid_and_rounding":"Order adapters inverse-convert positive limits to native quote, then truncate to the recorded decimal price grid."}
    (ROOT/"job60.json").write_text(json.dumps(case,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print("staged native recorded per-market book data",flush=True)

if __name__=="__main__":
    main()
