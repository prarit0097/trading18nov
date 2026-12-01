"""Verify all archived quotes and the incomplete FIFO overlay in the fixed June sensitivity."""
import argparse
from collections import Counter
import csv
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

DAY="2022-06-01"
FEE=D(".001")
SEALED="3a386488e06ef7642420c0ba2cfb5e215f8b2e2fee06f1484df392ef507c2154"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quote-dir",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    payload=args.report.read_bytes()
    assert sha256(payload).hexdigest()==SEALED
    report=json.loads(payload)
    run=report["exact_source_replay"]
    orders=run["original_order_calls"]
    assert run["stop"]["reason"]=="EndReplay" and run["elapsed_polls"]==43170
    assert Counter((o["asset"],o["side"]) for o in orders)=={("BTC","SELL"):1,("ETH","BUY"):6,("ETH","SELL"):3}
    before={s:D(v) for s,v in run["opening_holdings"].items()}
    inventory=dict(before)
    cash=D(run["starting_cash"])
    quote_fees=D(0)
    prior=json.loads((args.quote_dir/"quote-screen.json").read_bytes())["quote_inputs"]
    for symbol in inventory:
        quote=args.quote_dir/f"{DAY}-binance-{symbol}USDT-quotes.csv.gz"
        fingerprint=sha256(quote.read_bytes()).hexdigest()
        assert fingerprint==prior[f"{DAY}/binance/{symbol}USDT"]["sha256"]==report["quote_receipts"][symbol]["sha256"]
        with gzip.open(quote,"rt",encoding="ascii") as file:
            rows=iter(csv.DictReader(file))
            future=next(rows)
            past=None
            for order in (o for o in orders if o["asset"]==symbol):
                while int(future["local_timestamp"])<order["seek_us"]:
                    past,future=future,next(rows)
                assert order["seek_us"]-order["decision_us"]==100000
                assert order["book_receive_us"]==int(past["local_timestamp"])
                assert order["book_event_us"]==int(past["timestamp"])<=int(past["local_timestamp"])
                buy,sized=order["side"]=="BUY",D(order["amount"])
                key="ask" if buy else "bid"
                price=D(past[key+"_price"])
                assert D(past[key+"_amount"])>=sized
                assert price==D(order["displayed_price"])
                assert price<=D(order["limit"]) if buy else price>=D(order["limit"])
                value=price*sized
                quote_fee=value*FEE
                assert quote_fee==D(order["fee_usdt"])
                quote_fees+=quote_fee
                cash+=-value if buy else value-quote_fee
                inventory[symbol]+=sized*(1-FEE) if buy else -sized
    assert cash==D(run["retained_cash_usdt"])
    assert inventory=={s:D(x) for s,x in run["retained_holdings"].items()}
    delivered=D(orders[1]["amount"])*(1-FEE)
    sales=[(i,row) for i,row in enumerate(orders) if row["asset"]=="ETH" and row["side"]=="SELL"]
    closed=report["modeled_closed_incremental_matches"]
    matched=gross=fees=D(0)
    for (i,order),record in zip(sales,closed,strict=True):
        amount=D(order["amount"])
        buy_px=D(orders[1]["displayed_price"])
        sell_px=D(order["displayed_price"])
        matched+=amount
        gross+=amount*(sell_px-buy_px)
        fees+=amount*(sell_px*FEE+buy_px*FEE/(1-FEE))
        assert matched<delivered and not record["opening_increment_fully_offset"]
        assert record["opening_fill_index"]==1 and record["closing_fill_index"]==i
        assert D(record["unit_quantity"])==amount
    assert matched==D(".0398") and delivered-matched==D(".0373228")
    net=gross-fees
    assert abs(net-sum((D(c["net_usdt"]) for c in closed),D(0)))<D("1e-23")
    out={
        "strategy_id":4925,
        "coverage":[[4925,"Pending · tighter published drift allows partial ETH sellbacks",
                     "At the fixed 0.25 percentage point sensitivity, 10 source fills include three ETH sales. They offset 0.0398 ETH of the 0.0771228 ETH initial acquired lot under fixed FIFO. The original lot and cumulative overlay stay open. Default threshold can permit future incremental closures after reversals, but no entire cycle is established in this sample."]],
        "results":[],
        "source_replay_sha256":SEALED,
        "checked_order_count":len(orders),"whole_incremental_cycles":0,
        "partial_realizations":{"sale_slices":len(closed),"matched_eth":str(matched),
                                "initial_order_received_eth":str(delivered),
                                "remaining_initial_order_eth":str(delivered-matched),
                                "gross_usdt":str(gross),"allocated_fees_usdt":str(fees),"net_usdt":str(net)},
        "all_fill_fees_usdt_equivalent":str(quote_fees),
        "terminal_differences":{s:str(inventory[s]-before[s]) for s in inventory},
        "published_default_deadband":{
            "rule":"With a positive configured weight, an opposite rebalance remains possible. A buy requires a holding weight below target less delta. A later overshoot above target plus delta triggers a sell if size and held-value gates pass.",
            "from_normalized_40pct_target_to_upper_41pct_when_other_marks_fixed":str(D(".41")*D(".60")/(D(".40")*D(".59"))),
            "scope":"Algebraic existence and timing conditions only. Complete offset requires sufficient opposite execution size. Rebalance cannot liquidate positive-target whole-wallet holdings.",
        },
        "cost_scope":"Binance spot only. Quote snapshots match the prior published archive digests. The underlying session retains the prior two archived filter snapshots, without exact June contract filter or five-minute rolling price acceptance evidence.",
    }
    raw=(json.dumps(out,indent=2,sort_keys=True)+"\n").encode()
    args.output.write_bytes(raw)
    print(sha256(raw).hexdigest(),str(net),str(quote_fees),out["terminal_differences"])

if __name__=="__main__":
    main()
