"""Reconcile a June 1 #4547 continuation with earlier orders and signed minute marks."""

import csv
import json
import sys
from bisect import bisect_left
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

START = 1654041600000
FEE = D("0.0004")
ZERO = D(0)
TOLERANCE = D("1e-21")


def checked_rows(issuer, symbol, kind):
    root = issuer / symbol.replace("_", "")
    raw = root / (kind + "-file.body")
    expected = (root / (kind + "-checksum.body")).read_text(encoding="ascii").split()[0]
    assert sha256(raw.read_bytes()).hexdigest() == expected
    with ZipFile(raw) as archive:
        with TextIOWrapper(archive.open(archive.namelist()[0]), encoding="ascii") as stream:
            return [row for row in csv.reader(stream) if row[0].isdigit()]


def normalize_prefix(orders, symbol, axs):
    for row in orders:
        quantity = row["conditional_base_quantity"] if axs else row["quantity"]
        price = row["conditional_price"] if axs else row["price"]
        yield dict(symbol=symbol,direction=row["direction"],quantity=quantity,fills=[[price,quantity]],
                   vwap=price,fees=row["fee_usdt"],cash_after=row["wallet_after"],
                   gross=row["realized_usdt_before_fees"] if axs else row["gross_usdt"],
                   position_after=row["position_after_axs"] if axs else row["sushi_after"],
                   submitted_ms=row["submitted_ms"],arrival_ms=row["arrival_ms"])


def events(prior, replay):
    prefix = list(normalize_prefix(prior["axs_orders"],"AXS_USDT",True))
    prefix += list(normalize_prefix(prior["sushi_orders"],"SUSHI_USDT",False))
    followup = replay["order_ledger"]
    assert followup
    close = prefix[-1]
    assert all(close[k]==followup[0][k] for k in ("symbol","direction","quantity","arrival_ms"))
    return prefix[:-1]+followup


def match_signed_ticks(issuer, observed):
    indexes = {}
    matched = []
    for row in observed:
        symbol = row["symbol"]
        if symbol not in indexes:
            trades = checked_rows(issuer,symbol,"trades")
            last_ids = [int(trade[4]) for trade in trades]
            assert all(a<b for a,b in zip(last_ids,last_ids[1:]))
            indexes[symbol] = last_ids,trades
        ids,trades = indexes[symbol]
        for prefix,clock in (("","collector"),("venue_clock_","venue")):
            event_id = row[prefix+"trade_id"]
            index = bisect_left(ids,event_id)
            trade = trades[index]
            assert int(trade[3])<=event_id<=int(trade[4])
            if prefix+"price" not in row:
                assert event_id==row["trade_id"]
            price = row.get(prefix+"price",row["price"])
            event_time = row.get(prefix+"exchange_ms",row["exchange_ms"])
            assert D(trade[1])==D(price)
            delta = abs(int(trade[5])-event_time)
            assert delta<=100
            matched.append({"symbol":symbol,"clock":clock,"native_trade_id":event_id,
                            "issuer_aggregate_id":int(trade[0]),"price":trade[1],
                            "timestamp_difference_ms":delta})
    return matched


def check(prior_path, replay_path, issuer, target):
    prior = json.loads(prior_path.read_bytes())
    replay = json.loads(replay_path.read_bytes())
    assert prior["strategy_id"]==replay["strategy_id"]==4547
    assert replay["checkpoint_sha256"]==sha256(prior_path.read_bytes()).hexdigest()
    orders = events(prior,replay)
    assert all(a["arrival_ms"]<=b["submitted_ms"] for a,b in zip(orders,orders[1:]))
    end = orders[-1]["arrival_ms"]
    assert end<START+8*60*60_000
    symbols = {row["symbol"] for row in orders}
    marks = {symbol:checked_rows(issuer,symbol,"mark") for symbol in symbols}
    funding = {symbol:[int(row[0]) for row in checked_rows(issuer,symbol,"funding")]
               for symbol in symbols}
    assert not any(orders[0]["arrival_ms"]<=clock<=end for clocks in funding.values() for clock in clocks)
    minute_index = {symbol:{int(row[6])+1:D(row[4]) for row in rows} for symbol,rows in marks.items()}
    mark_envelopes = {symbol:{int(row[0]):(D(row[3]),D(row[2])) for row in rows}
                      for symbol,rows in marks.items()}
    checked_market_takes = []
    checkpoints = sorted([(row["arrival_ms"],0,row) for row in orders]
                         +[(ms,1,None) for ms in range(START+60_000,end+1,60_000)],key=lambda x:x[:2])
    cash = equity_peak = D(1000)
    held,entry,market = ZERO,ZERO,None
    gross_total = fee_total = max_drawdown = max_drawdown_pct = ZERO
    open_leg_net,closed_net = ZERO,[]
    for timestamp, kind, row in checkpoints:
        if kind==1:
            price = minute_index[market][timestamp] if held else ZERO
        else:
            direction,market_order = row["direction"],row["symbol"]
            quantity = D(row["quantity"])
            fills = [(D(p),D(q)) for p,q in row["fills"]]
            assert quantity>0 and sum(q for _,q in fills)==quantity
            assert all(p>0 and q>0 for p,q in fills)
            value = sum(p*q for p,q in fills)
            price = value/quantity
            fees = value*FEE
            assert abs(price-D(row["vwap"]))<TOLERANCE
            assert fees==D(row["fees"])
            assert row["arrival_ms"]-row["submitted_ms"]==40
            if "conservative_market_take_bound" in row:
                minute = timestamp-timestamp%60_000
                low,high = mark_envelopes[market_order][minute]
                assert ZERO<low<=high
                worst = max(abs(px/mark-1) for px,_ in fills for mark in (low,high))
                limit = D(row["conservative_market_take_bound"])
                assert worst<limit
                checked_market_takes.append({"symbol":market_order,"arrival_ms":timestamp,
                                             "minute_low":low,"minute_high":high,
                                             "maximum_displacement_fraction":worst,"cap_fraction":limit})
            if direction in {"buy","sell"}:
                assert held==0
                held = quantity if direction=="buy" else -quantity
                entry,market,gross = price,market_order,ZERO
                open_leg_net = -fees
            else:
                assert direction==("closebuy" if held>0 else "closesell")
                assert market_order==market and quantity<=abs(held)
                gross = (price-entry)*quantity*(1 if held>0 else -1)
                held += -quantity if held>0 else quantity
                open_leg_net += gross-fees
                if not held:
                    closed_net.append(open_leg_net)
            assert abs(gross-D(row["gross"]))<TOLERANCE
            gross_total += gross
            fee_total += fees
            cash += gross-fees
            assert abs(cash-D(row["cash_after"]))<TOLERANCE
            assert held==D(row["position_after"])
        equity = cash + (price-entry)*held
        equity_peak = max(equity_peak,equity)
        max_drawdown = max(max_drawdown,equity_peak-equity)
        max_drawdown_pct = max(max_drawdown_pct,(equity_peak-equity)/equity_peak)
    assert held==D(replay["terminal_position"])
    assert abs(cash-D(replay["terminal_cash_usdt"]))<TOLERANCE
    summary = {
        "strategy_id":4547,
        "checkpoint_sha256":sha256(prior_path.read_bytes()).hexdigest(),
        "continuation_report":replay_path.name,
        "continuation_sha256":sha256(replay_path.read_bytes()).hexdigest(),
        "modeled_order_count":len(orders),
        "closed_position_cycles":len(closed_net),
        "winning_cycles_after_fees":sum(net>0 for net in closed_net),
        "start_cash_usdt":"1000",
        "gross_realized_usdt":gross_total.quantize(D("0.0000000001")),
        "fees_usdt":fee_total.quantize(D("0.0000000001")),
        "funding_usdt":"0",
        "realized_net_usdt":(cash-D(1000)).quantize(D("0.0000000001")),
        "terminal_cash_usdt":cash.quantize(D("0.0000000001")),
        "terminal_quantity":held,
        "last_modeled_arrival_ms":end,
        "sampled_drawdown_usdt":max_drawdown,
        "sampled_drawdown_fraction":max_drawdown_pct,
        "market_take_checks":checked_market_takes,
        "signed_ticker_checks":match_signed_ticks(issuer,replay["ticker_observations"]),
        "drawdown_basis":"Completed signed one-minute marks and execution-price equity immediately after modeled fills.",
        "scope":"An early bounded June 1 diagnostic under fixed four-basis-point per-fill fees. Full-day and BTC/ETH scores remain unqualified.",
    }
    target.write_text(json.dumps(summary,default=str,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(summary,default=str))


if __name__=="__main__":
    check(*map(Path,sys.argv[1:]))
