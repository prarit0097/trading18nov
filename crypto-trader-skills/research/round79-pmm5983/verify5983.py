
"""Independently reconcile the PMM V1 historical receipts to Binance and the quote tape."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from replay5983 import DAY, DELAY, FEE, INPUTS, US, digest, load_prior, quotes

DATE = "2026-02-01"


def report_asset(prior, root, symbol):
    raw = (root/f"{symbol}-first.json").read_bytes()
    assert raw == (root/f"{symbol}-repeat.json").read_bytes()
    replay = json.loads(raw)
    venues = {
        "book": root/f"feb-{symbol}USDT-quotes.csv.gz",
        "signed_trades": root/f"feb-{symbol}USDT-trades.csv.gz",
        "official_trades": root/f"{symbol}USDT-trades-{DATE}.zip",
    }
    for path, pin in zip(venues.values(),INPUTS[symbol],strict=True):
        assert digest(path) == pin
    official = venues["official_trades"]
    assert official.with_suffix(".zip.CHECKSUM").read_text().split()[0] == INPUTS[symbol][-1]
    assert not replay["matched_fifo_lots"]
    fills = replay["fills"]
    if symbol == "BTC":
        assert not fills and replay["inventory_delta"]=="0"
        tape_count = replay["counters"]["prints"]
        return {"replay_sha256":sha256(raw).hexdigest(),"count_observed_signed_prints":tape_count,
                "book_event_count":replay["counters"]["quotes"],"matched_trade_receipts":[],"replay":replay}
    assert len(fills)==41 and len({f["order"] for f in fills})==1
    required = {f["trade_id"]: f for f in fills}
    official_matches = {}
    for row in prior.market_prints(official,symbol):
        record_id, stamp, price, amount, side = row
        if record_id not in required:
            continue
        fill = required[record_id]
        assert (stamp,price,amount,side.name)==(fill["exchange_us"],D(fill["trade_price"]),D(fill["trade_quantity"]),"SELL")
        assert fill["ack_us"] < stamp <= fill["receipt_us"] and fill["side"]=="BUY"
        assert D(fill["price"]) > price and D(fill["size"]) <= amount
        assert record_id not in official_matches
        official_matches[record_id] = {"timestamp_us":stamp,"price":str(price),"quantity":str(amount),"aggressor":side.name}
        if set(official_matches) == set(required):
            break
    assert set(official_matches) == set(required)
    native_matches = set()
    for record_id, stamp, price, amount, side, receipt in prior.archive_prints(venues["signed_trades"],symbol):
        if record_id not in required:
            continue
        fill = required[record_id]
        assert (stamp,price,amount,side.name,receipt)==(fill["exchange_us"],D(fill["trade_price"]),D(fill["trade_quantity"]),"SELL",fill["receipt_us"])
        native_matches.add(record_id)
        if native_matches == set(required):
            break
    assert native_matches == set(required)
    order_ack = fills[0]["ack_us"]
    source_clock = order_ack-DELAY-US
    assert source_clock%US==0 and all(f["ack_us"]==order_ack for f in fills)
    book_rows = []
    for row in quotes(venues["book"],symbol):
        book_rows.append(row)
        if row[0] > order_ack:
            break
    receipts = [row[0] for row in book_rows]
    _,_,bid,ask = book_rows[bisect_right(receipts,source_clock)-1]
    mid = (bid+ask)/2
    placed_limit = ((mid*D(".99"))//D(".01"))*D(".01")
    ack_book = book_rows[bisect_right(receipts,order_ack)-1]
    assert placed_limit == D(fills[0]["price"]) < ack_book[-1]
    inventory = sum(D(f["size"]) for f in fills)
    cost = sum(D(f["size"])*D(f["price"]) for f in fills)
    assert inventory==D(1)==D(replay["inventory_delta"])
    assert cost*FEE == D(replay["all_fees_quote"])
    assert -cost*(1+FEE)==D(replay["cash_delta"])
    first_after_hold = replay["cooldown_requotes"][0]
    assert first_after_hold[0]=="buy_0" and first_after_hold[1]==first_after_hold[2]
    assert first_after_hold[1] == max(f["receipt_us"] for f in fills)//US+1+60
    assert all(tick>=minimum for _,tick,minimum in replay["cooldown_requotes"])
    return {"replay_sha256":sha256(raw).hexdigest(),"source_clock_us":source_clock,
            "quote_reference":[str(bid),str(ask)],"ack_reference":[str(ack_book[2]),str(ack_book[3])],
            "independently_verified_fill_receipts":official_matches,"replay":replay}


def main(args):
    prior = load_prior(args.prior)
    results = {symbol:report_asset(prior,args.market,symbol) for symbol in INPUTS}
    urls = {}
    for symbol, (bbo,trades,official) in INPUTS.items():
        market = f"{symbol}USDT"
        urls[symbol] = {
            "quotes":{"url":f"https://datasets.tardis.dev/v1/binance/quotes/2026/02/01/{market}.csv.gz","sha256":bbo},
            "prints":{"url":f"https://datasets.tardis.dev/v1/binance/trades/2026/02/01/{market}.csv.gz","sha256":trades},
            "independent":{"url":f"https://data.binance.vision/data/spot/daily/trades/{market}/{market}-trades-{DATE}.zip","sha256":official},
        }
    report = {
        "coverage":[[5983,"Pending · native ETH maker inventory fill and cooldown verified",
                     "The original 1% spreads, 1-base order size, 30-second refresh and 60-second fill cooldown ran on both February Binance spot archives. "
                     "Forty-one strict signed prints independently verify one modeled 1 ETH buy, with no sell to settle it within the day. "
                     "BTC made no fills. Closed win rate and P&L remain blank."]],
        "results":[],
        "source":"https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/generic/pmm_v1.py",
        "exchange":"Binance BTC and ETH spot",
        "date":DATE,
        "historical_data":urls,
        "setup":{"fixed_delay_us":DELAY,"controller_tick_s":1,"native_executor_tick_s":1,
                 "fees_maker_rate":str(FEE),"ledger_fee_asset":"USDT equivalent",
                 "seed_base_units":"4","seed_quote":"6 times first available midpoint",
                 "quote_policy":"Latest previous visible quote with first order decision after discovery. Both assets stayed below 3s maximum recorded age.",
                 "fill_policy":"A print strictly through a resting limit, with opposite aggressor and unused original quantity, after modeled receipt. GTC placement must remain passive.",
                 "remaining_exposure":"The ETH buy remains in inventory. Fee 2.36667 USDT is included as quote equivalent without treating the held ETH as closed.",
                 "result_selection":"Predetermined complete February 1 sample for both assets, and causal FIFO checks for any opposing closed lots."},
        "diagnostics":results,
    }
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified full replay repeats, 41 official and native ETH print receipts, 1 ETH held, 60-second cooldown, and no closed row")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("prior","market","output"):
        p.add_argument("--"+name,type=Path,required=True)
    main(p.parse_args())
