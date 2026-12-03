"""Compare five- and ten-minute timing on exactly the same priced native baskets."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip
import json

from move_budget import PERIODS, SYMBOLS, UNITS, utc

ROOT = Path(__file__).resolve().parent
COST = D(".001335")
DATA = ("delta-round2.json.gz", "delta-basket-repeat.json.gz")


def outcomes(entries, exits):
    signed = []
    best = []
    for s, entry, exit_ in zip(SYMBOLS, entries, exits):
        a,b = entry["open"],exit_["open"]
        qty = D(str(UNITS[s]))
        costs = (a+b)*qty*COST
        signed.append(b*qty-a*qty)
        best.append((abs(signed[-1])-costs,costs))
    total_cost = sum(c for _,c in best)
    return dict(independent=sum(r for r,_ in best), common=abs(sum(signed))-total_cost,
                long=sum(signed)-total_cost, short=-sum(signed)-total_cost)


def study(raw):
    result={}
    for m, block in raw.items():
        first,end=(utc(f"2026-{PERIODS[m]:02}-{d:02}") for d in (1,16))
        series=[{x["time"]:x for x in block[s]} for s in SYMBOLS]
        counts=Counter()
        about={}
        for t in range(first,end-600,600):
            if t%3600 not in (600,1200,1800,2400):
                continue
            counts["scheduled"] += 1
            points = [[book.get(t+k) for book in series] for k in (0,300,600)]
            known=[all(r and r["volume"]>=3 and r["open"]>0 for r in point) for point in points]
            if known[0] and known[-1]:
                counts["entry_and_10m_priced"]+=1
            if not all(known):
                continue
            counts["all_three_priced"]+=1
            before,mid,after=points
            a,b=outcomes(before,mid),outcomes(before,after)
            for key in a:
                if key not in about:
                    about[key]=Counter(positive5=0,positive10=0,positive_either=0,only5=0,only10=0,both=0)
                a_pos,b_pos=a[key]>0,b[key]>0
                c=about[key]
                c["positive5"]+=a_pos
                c["positive10"]+=b_pos
                c["positive_either"]+=a_pos or b_pos
                c["only5"]+=a_pos and not b_pos
                c["only10"]+=b_pos and not a_pos
                c["both"]+=a_pos and b_pos
        for arm in about.values():
            assert arm["positive_either"]==arm["only5"]+arm["only10"]+arm["both"]
        result[m]=dict(coverage=counts,by_direction=about)
    return result


def run():
    files={}
    data={}
    for file in DATA:
        raw=(ROOT/file).read_bytes()
        files[file]=sha256(raw).hexdigest()
        data.update(study(json.loads(gzip.decompress(raw),parse_float=D)))
    previous=json.loads((ROOT/"basket_surplus_room.json").read_bytes())
    for name, block in data.items():
        assert block["coverage"]["entry_and_10m_priced"]==previous["periods"][name]["requirements"]["3"]["priced"]
    return dict(data=data,source_hashes=files,execution="fixed whole-basket timed exits; prior known notional sized three contracts",
                price_model="traded candle opens, minimum volume three; no protection test, fees and execution allowance stressed 1.5x",
                observations="best direction and best exit chosen with hindsight; not a prospective strategy",
                account_orders=0,account_pnl=None)


if __name__=="__main__":
    from argparse import ArgumentParser

    cli=ArgumentParser()
    cli.add_argument("--write",action="store_true")
    data=run()
    packed=json.dumps(data,indent=2)+"\n"
    file=ROOT/"deadline_flexibility.json"
    if cli.parse_args().write:
        file.write_text(packed,encoding="utf8",newline="\n")
    assert packed==file.read_text(encoding="utf8")
    print(packed)
