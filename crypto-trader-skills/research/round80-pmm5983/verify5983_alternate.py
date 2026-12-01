
"""Verify both isolated historical PMM controls without joining noncontiguous days."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from replay5983_alternate import BASE_SHA, PINS, load


def confirm_day(args, date, prior):
    lane = args.history/date
    first = (lane/"replay-first.json").read_bytes()
    assert first == (lane/"replay-repeat.json").read_bytes()
    replay = json.loads(first)
    assert replay["date"] == date and replay["asset"] == "ETH"
    assert not replay["matched_fifo_lots"]
    assert replay["counters"]["full_orders"]==1
    assert replay["counters"]["maximum_reference_age_us"]>=0
    ns = load(args.base,date)
    quote_archive = lane/"feb-ETHUSDT-quotes.csv.gz"
    tape_archive = lane/"feb-ETHUSDT-trades.csv.gz"
    official = lane/f"ETHUSDT-trades-{date}.zip"
    for f, pin in zip((quote_archive,tape_archive,official),PINS[date],strict=True):
        assert ns["digest"](f)==pin
    assert official.with_suffix(".zip.CHECKSUM").read_text().split()[0]==PINS[date][-1]
    fills = replay["fills"]
    side = "BUY" if date=="2025-12-01" else "SELL"
    aggressor = "SELL" if side=="BUY" else "BUY"
    sign = 1 if side=="BUY" else -1
    assert len(fills)>0 and set(f["side"] for f in fills)=={side}
    assert len({f["order"] for f in fills})==1
    assert sum(D(f["size"]) for f in fills)==1
    assert D(replay["inventory_delta"])==D(sign)
    ids = {f["trade_id"]:f for f in fills}
    assert len(ids)==len(fills)
    ack = fills[0]["ack_us"]
    matched = {}
    for ident, stamp, price, amount, taker in prior.market_prints(official,"ETH"):
        if ident not in ids:
            continue
        f = ids[ident]
        assert (stamp, price, amount, taker.name)==(f["exchange_us"],D(f["trade_price"]),D(f["trade_quantity"]),aggressor)
        assert f["ack_us"]==ack<stamp<=f["receipt_us"]
        assert D(f["size"])<=amount and D(f["size"])>0
        assert (D(f["price"])-price)*sign>0
        matched[ident]=[stamp,str(price),str(amount),taker.name]
        if matched.keys()==ids.keys():
            break
    assert matched.keys()==ids.keys()
    native = set()
    for ident, stamp, price, amount, taker, arrival in prior.archive_prints(tape_archive,"ETH"):
        if ident not in ids:
            continue
        f = ids[ident]
        official_stamp, official_price, official_size, official_side = matched[ident]
        assert (official_stamp,D(official_price),D(official_size),official_side)==(stamp,price,amount,taker.name)
        assert arrival==f["receipt_us"]
        native.add(ident)
        if native==ids.keys():
            break
    assert native==ids.keys()
    source_time = ack-1_250_000
    quote_rows = []
    for q in ns["quotes"](quote_archive,"ETH"):
        quote_rows.append(q)
        if q[0]>ack:
            break
    clocks = [q[0] for q in quote_rows]
    before = quote_rows[bisect_right(clocks,source_time)-1]
    at_ack = quote_rows[bisect_right(clocks,ack)-1]
    reference_age_us = source_time-before[0]
    ack_quote_age_us = ack-at_ack[0]
    assert 0<=reference_age_us<3_000_000 and 0<=ack_quote_age_us<3_000_000
    mid = (before[2]+before[3])/2
    price = ((mid*(D(1)-D(".01")*sign))//D(".01"))*D(".01")
    assert all(D(f["price"])==price for f in fills)
    assert price<at_ack[3] if side=="BUY" else price>at_ack[2]
    fees = price*D(".001")
    assert D(replay["all_fees_quote"])==fees
    assert D(replay["cash_delta"])==-sign*price-fees
    assert all(tick>=minimum for _,tick,minimum in replay["cooldown_requotes"])
    return {"date":date,"source_action_utc":datetime.fromtimestamp(source_time/1e6,timezone.utc).isoformat(),
            "order_ack_us":ack,"earlier_bid_ask":[str(v) for v in before[2:]],
            "reference_age_at_action_us":reference_age_us,"reference_age_at_ack_us":ack_quote_age_us,
            "modeled_fill_side":side,"maker_limit_price_usdt":str(price),"matched_prints":len(matched),
            "full_quantity_eth":"1","fee_quote_equivalent_usdt":str(fees),"day_end_base_delta_eth":str(sign),
            "replay_sha256":sha256(first).hexdigest(),"verified_prints":matched,"replay":replay}


def main(args):
    prior = load(args.base,next(iter(PINS)))["load_prior"](args.prior)
    dates = {date: confirm_day(args,date,prior) for date in PINS}
    screen_data = args.history/"minute-volatility-screen.json"
    raw = screen_data.read_bytes()
    full = json.loads(raw)
    assert len(full)==42 and Counter(r["asset"] for r in full)=={"BTCUSDT":21,"ETHUSDT":21}
    def score(row):
        return -min(row["upper_bound_up_candidates"],row["upper_bound_down_candidates"]),row["date"]
    lanes = {asset: sorted((r for r in full if r["asset"]==asset),key=score) for asset in ("BTCUSDT","ETHUSDT")}
    assert [r["date"] for r in lanes["ETHUSDT"][:2]]==list(PINS)
    assert all(score(r)[0]==0 for r in lanes["BTCUSDT"])
    source_files = {}
    for date, (book, trades, official) in PINS.items():
        slash=date.replace("-","/")
        source_files[date]={
            "quotes":{"sha256":book,"url":f"https://datasets.tardis.dev/v1/binance/quotes/{slash}/ETHUSDT.csv.gz"},
            "trades":{"sha256":trades,"url":f"https://datasets.tardis.dev/v1/binance/trades/{slash}/ETHUSDT.csv.gz"},
            "official":{"sha256":official,"url":f"https://data.binance.vision/data/spot/daily/trades/ETHUSDT/ETHUSDT-trades-{date}.zip"},
        }
    report = {
        "coverage":[[5983,"Pending · native PMM one-sided ETH fills on three historical days",
                     "The two candidate days selected from 21 first-of-month samples each reproduce one modeled ETH fill with original 1% spreads and one-unit size. "
                     "December buys 1 ETH and March sells 1 ETH from separately seeded inventory, with no offset on either day. "
                     "The February buy and BTC zero-fill result remain independently verified. "
                     "The gap between archived replay windows prevents a continuous trading cycle."]],
        "results":[],
        "prior_evidence":"nonpine-round79-hummingbot-pmm-v1-5983.json",
        "prior_replay_sha256":BASE_SHA,
        "minute_volatility_screen_sha256":sha256(raw).hexdigest(),
        "screen_scope":"42 public 1m archives across 21 first-of-month dates. Rank separately by the smaller of two necessary up/down envelope counts. Break ties by date. Use two top ETH windows. Ranges are only a coarse filter, not executable quotes.",
        "market_files":source_files,
        "session_assumptions":"Independent flat-offset spot seeds and fixed original 1.0% spreads, 1 ETH size, 30s refresh and 60s native cooldown. The sell uses seeded ETH. Maker cost is modeled as 0.1% quote equivalent.",
        "receipts":dates,
    }
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified independent PMM lanes:",[(d,v["modeled_fill_side"],v["matched_prints"],v["fee_quote_equivalent_usdt"]) for d,v in dates.items()])


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("base","prior","history","output"):
        p.add_argument("--"+k,type=Path,required=True)
    main(p.parse_args())
