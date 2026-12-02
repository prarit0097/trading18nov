"""Build the scored July 1 row and retain outcomes of all five registered sessions."""
import argparse
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

def read(path):
    return json.loads(path.read_bytes())

def stamp(micros):
    seconds, remainder = divmod(micros,1_000_000)
    return datetime.fromtimestamp(seconds,UTC).replace(microsecond=remainder).isoformat()

def worst_drop(pnl):
    equity = peak = drop = D(0)
    for value in pnl:
        equity += value
        peak = max(peak,equity)
        drop = max(drop,peak-equity)
    return drop

def seal(root):
    audit = read(root/"halfyear-audit.json")
    market = read(root/"july-venue-audit.json")
    first, *other = audit["sessions"]
    assert first["date_utc"]=="2022-07-01" and first["complete_offsets"]=={"ETH":2}
    assert all(not day["complete_offsets"] for day in other)
    assert [day["polls"] for day in audit["sessions"]]==[43170,43170,30729,43170,43170]
    assert sum(day["modeled_fills"] for day in audit["sessions"])==39
    assert market["same_utc_day_market_metadata_present"]
    assert set(market["checks"])=={"20220701234045","20220701234111","20220814005254"}
    assert all(len(checked)==18 for checked in market["checks"].values())

    path = root/"2022-07-01/replay.json"
    assert sha256(path.read_bytes()).hexdigest()==first["sha256"]
    source = read(path)
    assert source["modeled_fee_rates"] == {"BTC":"0.001","ETH":"0.001"}
    run = source["exact_source_replay"]
    orders = run["original_order_calls"]
    assert len(orders)==18 and run["elapsed_polls"]==43170 and run["stop"]["reason"]=="EndReplay"
    for window in market["checks"].values():
        for proof, order in zip(window,orders,strict=True):
            assert proof["market"]==order["asset"]+"USDT" and proof["side"]==order["side"]
            assert proof["limit"]==order["limit"] and proof["amount"]==order["amount"]
            assert proof["arrival_modeled_us"]==order["seek_us"]
    groups = defaultdict(list)
    for item in source["modeled_closed_incremental_matches"]:
        groups[item["opening_fill_index"]].append(item)
    completed = []
    for opening, slices in groups.items():
        if not slices[-1]["opening_increment_fully_offset"]:
            continue
        assert all(not x["opening_increment_fully_offset"] for x in slices[:-1])
        assert all(x["symbol"]=="ETH" for x in slices)
        first_order = orders[opening]
        assert first_order["asset"]=="ETH" and first_order["side"]=="BUY"
        q = sum(D(n["unit_quantity"]) for n in slices)
        assert q == D(first_order["amount"])-D(first_order["fee"])
        last = slices[-1]["closing_fill_index"]
        exit_orders = [x["closing_fill_index"] for x in slices]
        assert opening < min(exit_orders) and exit_orders==sorted(exit_orders)
        assert all(orders[i]["side"]=="SELL" and orders[i]["asset"]=="ETH" for i in exit_orders)
        assert first_order["seek_us"] < orders[last]["seek_us"]
        gross = sum(D(n["gross_usdt"]) for n in slices)
        fees = sum(D(n["fee_usdt"]) for n in slices)
        net = gross - fees
        assert abs(net - sum(D(n["net_usdt"]) for n in slices)) < D("1e-24")
        completed.append({"opening_order":opening,"opened_utc":stamp(first_order["seek_us"]),
                          "exit_orders":exit_orders,"closed_utc":stamp(orders[last]["seek_us"]),
                          "fully_offset_eth":str(q),"gross":gross,"fees":fees,"net":net})
    completed.sort(key=lambda trade:trade["closed_utc"])
    assert [trade["opening_order"] for trade in completed]==[1,4]
    gross = sum(t["gross"] for t in completed)
    fees = sum(t["fees"] for t in completed)
    net = gross-fees
    realized_gross = sum(D(part["gross_usdt"]) for part in source["modeled_closed_incremental_matches"])
    all_fees = sum(D(order["fee_usdt"]) for order in orders)
    realized_net = realized_gross - all_fees
    assert all_fees == D(first["all_fill_fees_usdt_equivalent"])
    assert realized_gross == sum(D(row["gross_usdt"]) for row in first["matched_legs"].values())
    open_lots = {c: len(lots) for c,lots in source["unmatched_incremental_inventory"].items()}
    pnl_gross = [t["gross"] for t in completed]
    pnl_net = [t["net"] for t in completed]
    gross_wins = sum(p > 0 for p in pnl_gross)
    net_wins = sum(p > 0 for p in pnl_net)
    dd_gross, dd_net = worst_drop(pnl_gross), worst_drop(pnl_net)
    assert net_wins==gross_wins==2 and dd_gross==dd_net==0
    results = [{
        "id":4925, "period":"2022-07-01 UTC", "group":"FMZ / source portfolio replay",
        "market":"Binance Spot BTCUSDT + ETHUSDT", "exit":"Full source FIFO ETH lot offset",
        "trades":2, "unsettled":sum(open_lots.values()), "gross_wins":gross_wins,
        "fee_wins":net_wins, "net_wins":net_wins, "gross":float(gross), "fees":float(fees),
        "after_fees":float(net), "execution":0.0, "funding":0.0, "net":float(net),
        "gross_dd":float(dd_gross), "fee_dd":float(dd_net), "net_dd":float(dd_net), "net_dd_pct":0.0,
        "realized_gross":float(realized_gross), "realized_after_fees":float(realized_net), "realized_net":float(realized_net),
        "interval":"2s polls", "archive_interval":"Causal quote updates and native aggregate trades",
        "order_family":"Marketable limit", "currency":"USDT",
    }]
    hashes = {}
    for filename in ("protocol.md","archive-receipts.json","halfyear-audit.json","july-venue-audit.json",
                     "july-exact-prefix-witnesses.json","july-trade-receipts.json","historical-filter-witnesses.json"):
        hashes[filename] = sha256((root/filename).read_bytes()).hexdigest()
    return {
        "strategy_id":4925,
        "coverage":[[4925, "Tested · verified July ETH lot offsets",
                     "July 1 Binance spot source replay completed two fully offset ETH lots. Both won after modeled fees. All 18 modeled limits pass two same-day venue rule witnesses and causal issuer-trade bounds. Four additional date outcomes remain in the report."]],
        "results":results, "completed_lots":completed, "opening_lots_unsettled":open_lots,
        "all_realized_context":{"gross_usdt":realized_gross,"fees_usdt":all_fees,"net_usdt":realized_net,
                                "scope":"All matched slices and every paid fill fee, including those on remaining lots."},
        "wallet_context":{"marked_drawdown_ratio":first["wallet_drawdown_ratio"],"marked_drawdown_usdt":first["wallet_drawdown_usdt"],
                          "terminal_mid_mark_usdt":first["terminal_mid_mark_usdt"]},
        "all_registered_sessions":audit["sessions"],"input_sha256":hashes,
        "scope":[
            "Two fully offset opening ETH lots belong in the score. Residual and partial lots remain outside those trade metrics. Wallet marks include BTC, ETH and outstanding inventory.",
            "The two late-day official exchangeInfo captures agree on BTC and ETH. Intraday rule continuity and 100 ms arrival are model assumptions. Issuer prints independently bound the percentage-price filter, and observed bid/ask and displayed size support modeled execution.",
            "The model charges the regular undiscounted 0.1% spot taker fee on both July legs. The BTC zero-fee program began July 8. Spot incurs no futures funding. The observed fill prices already include the quoted side of the spread.",
            "Strategy-side calls were replayed offline. The resulting win rate describes only the two completed modeled fills grouped by opening lot.",
        ],
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scratch",type=Path)
    args=p.parse_args()
    result=seal(args.scratch)
    out=args.scratch/"nonpine-round107-4925-july-score.json"
    out.write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(result["results"],indent=2))
    print(sha256(out.read_bytes()).hexdigest())
