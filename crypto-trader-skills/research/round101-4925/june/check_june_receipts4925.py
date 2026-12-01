"""Independently reconcile the sealed June spot run without executing strategy code."""
import argparse
import csv
from datetime import UTC,datetime
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

DATE="2022-06-01"
RATES={"BTC":D("0.001"),"ETH":D("0.001")}
EXPECTED="63bc6613c122d2a4be7b1d4d2705258bbff73192041c01537b8ee1fc7f52e284"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quote-dir",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args()
    report=args.report.read_bytes()
    assert sha256(report).hexdigest()==EXPECTED
    case=json.loads(report)
    prior=json.loads((args.quote_dir/"quote-screen.json").read_bytes())["quote_inputs"]
    run=case["exact_source_replay"]
    orders=run["original_order_calls"]
    assert run["elapsed_polls"]==43170 and run["stop"]["reason"]=="EndReplay"
    assert {(o["asset"],o["side"]) for o in orders}=={("BTC","SELL"),("ETH","BUY")}
    assert len(orders)==3 and not case["modeled_closed_incremental_matches"] and not case["results"]
    inventory={s:D(x) for s,x in run["opening_holdings"].items()}
    cash=D(run["starting_cash"])
    fees=D(0)
    for symbol, quantity in inventory.items():
        local_quote=args.quote_dir/f"{DATE}-binance-{symbol}USDT-quotes.csv.gz"
        prior_hash=prior[f"{DATE}/binance/{symbol}USDT"]["sha256"]
        assert sha256(local_quote.read_bytes()).hexdigest()==case["quote_receipts"][symbol]["sha256"]==prior_hash
        events=[row for row in orders if row["asset"]==symbol]
        with gzip.open(local_quote,"rt",encoding="ascii") as stream:
            cursor=iter(csv.DictReader(stream))
            following=next(cursor)
            previous=None
            for order in events:
                while int(following["local_timestamp"]) < order["seek_us"]:
                    previous=following
                    following=next(cursor)
                assert order["seek_us"]-order["decision_us"]==100000
                assert order["book_receive_us"]==int(previous["local_timestamp"])
                assert order["book_event_us"]==int(previous["timestamp"])
                prefix="ask" if order["side"]=="BUY" else "bid"
                buy=prefix=="ask"
                price=D(previous[prefix+"_price"])
                lots=D(order["amount"])
                assert D(previous[prefix+"_amount"])>=lots
                assert D(order["displayed_price"])==price
                assert D(order["limit"])>=price if buy else D(order["limit"])<=price
                value=price*lots
                fee=value*RATES[symbol]
                assert fee==D(order["fee_usdt"])
                cash += -value if buy else value-fee
                inventory[symbol]+=lots*(1-RATES[symbol]) if buy else -lots
                fees+=fee
                print(symbol,order["side"],datetime.fromtimestamp(order["decision_us"]/1e6,UTC).isoformat())
    assert inventory=={s:D(x) for s,x in run["retained_holdings"].items()}
    assert cash==D(run["retained_cash_usdt"])
    assert fees==D("0.3948029193")
    print("Verified source evidence SHA",EXPECTED,"and 0.3948029193 USDT-equivalent fees")

if __name__=="__main__":
    main()
