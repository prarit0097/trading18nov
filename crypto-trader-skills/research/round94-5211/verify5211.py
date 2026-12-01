import argparse
import csv
import io
import json
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from indicators5211 import D, END, FEE, INITIAL, MINUTE, PUBLIC, ROOT, START, TICKS, bars, funding_rates

PRIMARY = "cold|tp_first_at_close|False|0.0007"
OTHER_ORDER = "cold|tp_first_at_close|True|0.0007"
NATIVE = "https://www.fmz.com/lang/en/strategy/436221"
BINANCE = "https://data.binance.vision/data/futures/um/daily/aggTrades/"


def load(name):
    return json.loads((ROOT / name).read_bytes())


def date(stamp):
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).date().isoformat()


def stage_signed(replay):
    from concurrent.futures import ThreadPoolExecutor
    from stage5211 import stage

    tasks = []
    for market, data in replay.items():
        legs = tape_legs(data["scenarios"])
        for day in sorted({date(t) for t in legs}):
            name = f"{market}-aggTrades-{day}.zip"
            tasks.append((name, f"{BINANCE}{market}/{name}"))
    with ThreadPoolExecutor(4) as pool:
        result = dict(pool.map(stage, tasks))
    (ROOT / "signed5211.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n", encoding="utf8", newline="\n")


def tape_legs(scenarios):
    target = defaultdict(list)
    def add(stamp, kind, price, quantity, start=None, peak=None):
        leg = (kind, D(price), D(quantity), start, D(peak) if peak is not None else None)
        if leg not in target[stamp]:
            target[stamp].append(leg)

    for lot in scenarios[PRIMARY]["ledger"]:
        add(lot["timestamp_ms"], "market_entry", lot["price"], lot["quantity"])
        for leg in lot["exits"]:
            peak = lot["continuous_peak"] if leg["kind"] == "trail_stop" else None
            add(leg["timestamp_ms"], leg["kind"], leg["price"], leg["quantity"], lot["timestamp_ms"], peak)
    return target


def audit_tape(market, scenarios, archives):
    expected = tape_legs(scenarios)
    minute = {}
    stops = [(t, leg[3], leg[4]) for t, legs in expected.items() for leg in legs if leg[4] is not None]
    peaks = {}
    for name, archive in sorted(archives.items()):
        if not name.startswith(market):
            continue
        path = PUBLIC / name
        assert sha256(path.read_bytes()).hexdigest() == archive["sha256"]
        day = name[-14:-4]
        scope = {k for k in expected if date(k) == day}
        assert scope
        eligible_stops = [(stop, start, level) for stop, start, level in stops if date(start) <= day <= date(stop)]
        cutoff = max([*scope, *(stop for stop, _, _ in eligible_stops)])
        witness = defaultdict(list)
        with ZipFile(path) as z, z.open(z.namelist()[0]) as f:
            for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8")):
                ts = int(row["transact_time"])
                stamp = ts // MINUTE * MINUTE
                if stamp > cutoff:
                    break
                live = [lag for lag in eligible_stops if lag[1] <= ts < lag[0] + MINUTE and lag[0] not in peaks]
                if not live and stamp not in scope:
                    continue
                px = D(row["price"])
                for stop_minute, start, level in live:
                    if start <= ts < stop_minute + MINUTE and px == level and stop_minute not in peaks:
                        peaks[stop_minute] = (int(row["agg_trade_id"]), ts, px,
                                             D(row["quantity"]), row["is_buyer_maker"] == "true")
                if stamp in scope:
                    assert row["is_buyer_maker"] in ("true", "false")
                    witness[stamp].append((int(row["agg_trade_id"]), ts, px,
                                           D(row["quantity"]), row["is_buyer_maker"] == "true"))
        assert scope == witness.keys()
        minute.update(witness)

    wanted = set(expected)
    official = {}
    from indicators5211 import table
    for row in table(market, "1m"):
        stamp = int(row[0])
        if stamp in wanted:
            official[stamp] = tuple(D(x) for x in row[1:6])
        if stamp > max(wanted):
            break

    witnesses = {}
    for stamp, legs in expected.items():
        events = minute[stamp]
        assert all((a[1], a[0]) < (b[1], b[0]) for a, b in zip(events, events[1:]))
        tape_bar = (events[0][2], max(r[2] for r in events), min(r[2] for r in events), events[-1][2],
                    sum(r[3] for r in events))
        assert tape_bar[1:4] == official[stamp][1:4]
        assert abs(tape_bar[0] - official[stamp][0]) <= TICKS[market]
        if tape_bar != official[stamp]:
            print("Tape vs candle", market, stamp, tape_bar, official[stamp])
        receipts = []
        for kind, price, qty, _, peak in legs:
            peak_event = peaks[stamp] if peak is not None else None
            if kind == "market_entry":
                assert events[0][2] == price
                matching = [r for r in events if not r[4]]
            elif kind == "TP1_limit":
                matching = [r for r in events if not r[4] and r[2] >= price]
            else:
                matching = [r for r in events if r[4] and r[2] <= price and (peak_event is None or r[0] > peak_event[0])]
            assert matching, (market, stamp, kind, price)
            total = sum(row[3] for row in matching)
            reached = None
            amount, turnover = D(0), D(0)
            for r in matching:
                consumed = min(r[3], qty - amount)
                turnover += consumed * r[2]
                amount += consumed
                if amount >= qty:
                    reached = r
                    break
            assert reached is not None and total >= qty, (market, stamp, kind, total, qty)
            receipts.append({"role": kind, "modeled_price": price, "modeled_quantity": qty,
                             "first_side_and_price_evidence": matching[0], "matching_volume": total,
                             "cumulative_size_reached": reached, "all_minute_prints": len(events),
                             "trail_peak_witness": peak_event,
                             "signed_print_vwap_for_model_quantity": turnover / qty})
        witnesses[stamp] = {"published_minute_ohlcv": official[stamp], "tape_ohlcv": tape_bar, "legs": receipts}
    return witnesses


def independent_cash(market, results):
    official_funding = funding_rates(market)
    result_fields = ("trades", "unsettled", "gross_wins", "fee_wins", "net_wins", "gross", "fees",
                     "after_fees", "execution", "funding", "net", "gross_dd", "fee_dd", "net_dd",
                     "net_dd_pct", "realized_gross", "realized_after_fees", "realized_net", "events")
    for tag, case in results.items():
        fee = D(tag.split("|")[-1])
        assert case["unsettled"] == 0 and len(case["ledger"]) == case["trades"]
        flows, turnover, credits = [], D(0), D(0)
        for lot in case["ledger"]:
            assert len(lot["exits"]) in (1, 2)
            start, stop, qty = lot["timestamp_ms"], lot["exits"][-1]["timestamp_ms"], D(lot["quantity"])
            assert START <= start < stop < END
            entry = qty * D(lot["price"])
            exits = sum(D(x["quantity"]) * D(x["price"]) for x in lot["exits"])
            assert sum(D(x["quantity"]) for x in lot["exits"]) == qty
            flow, fund = exits - entry, D(0)
            wanted = [t for t in official_funding if start < t <= stop]
            rows = lot["funding"]
            assert len(wanted) == len(rows)
            for stamp, record in zip(wanted, rows, strict=True):
                rate, proxy, recorded_time = official_funding[stamp]
                remaining = qty - sum(D(x["quantity"]) for x in lot["exits"] if x["timestamp_ms"] < stamp)
                assert D(record["quantity"]) == remaining and record["timestamp_ms"] == recorded_time
                assert rate == D(record["rate"]) and proxy == D(record["mark_proxy"])
                fund -= remaining * rate * proxy
            commissions = (entry + exits) * fee
            assert D(lot["gross"]) == flow and D(lot["fees"]) == commissions and D(lot["funding_pnl"]) == fund
            assert D(lot["net"]) == flow - commissions + fund
            flows.append((flow, flow - commissions, flow - commissions + fund))
            turnover += entry + exits
            credits += fund
        assert D(case["fees"]) == turnover * fee and D(case["funding"]) == credits
        for i, (total, wins, drawdown) in enumerate(zip(("gross", "after_fees", "net"),
                                 ("gross_wins", "fee_wins", "net_wins"), ("gross_dd", "fee_dd", "net_dd"))):
            added, high, max_drop = D(0), D(0), D(0)
            ratio = D(0)
            for triad in flows:
                added += triad[i]
                high = max(high, added)
                max_drop = max(max_drop, high - added)
                ratio = max(ratio, (high - added) / (INITIAL + high))
            assert added == D(case[total]) and max_drop == D(case[drawdown])
            assert sum(r[i] > 0 for r in flows) == case[wins]
            if total == "net":
                assert ratio == D(case["net_dd_pct"])
    return result_fields


def report(replay, receipts):
    results, evidence = [], {}
    for market, inputs in replay.items():
        scenarios = inputs["scenarios"]
        fields = independent_cash(market, scenarios)
        main = scenarios[PRIMARY]
        other = scenarios[OTHER_ORDER]
        assert main["trades"] == other["trades"] == 2
        assert all(main[k] == other[k] for k in fields)
        assert main["events"]["partial exit fill"] > 0
        assert not any(x["exposed_day"] or x["signal_sample"] for x in inputs["minute_disputes"].values())
        witness = audit_tape(market, scenarios, receipts)
        if market == "BTCUSDT":
            assert [date(x["timestamp_ms"]) for x in main["ledger"]] == ["2023-06-18", "2023-09-29"]
        conversion = lambda value: float(D(value)) if isinstance(value, str) else value
        scores = {k: conversion(main[k]) for k in fields}
        results.append(dict(scores, id=5211, currency="USDT", market=f"Binance {market} USD-M",
                            group="Pine v4 / MACD-MFI partial and trail", period="2022-12-15–2023-12-21 UTC",
                            exit="20% TP1 / remaining trail or ATR", interval="1d", archive_interval="1m + 5m + tape",
                            pine_source_version=4, order_family="Market + limit + trail",
                            repairs="Last closed 5m sample, fixed reservation, 7 bp fee per fill"))
        evidence[market] = {"signals": inputs["gates"], "scenarios": scenarios, "signed_leg_witnesses": witness,
                            "unheld_mark_gaps": inputs["missing_mark_unheld_boundaries"],
                            "official_interval_differences": {"one_hour_vs_5m":inputs["hourly_mismatches"], "five_minute_vs_1m":inputs["minute_disputes"]}}
    return {
        "coverage": [[5211, "Tested · BTC/ETH Pine v4 partial-target and trail replay",
                       "Closed UTC daily signals use their last completed native 5m sample. Two BTC and two ETH positions fully close using authored entry, partial limit and trailing distance. Signed trade archives and independent cash accounting verify the replay scope. Exact FMZ fills and effective hosted fees remain unavailable."]],
        "results": results,
        "analysis": evidence,
        "market_archives": {**load("archives5211.json"), **load("minute5211.json"), **receipts},
        "research_scope": {
            "canonical": "Cold UTC daily indicator start from saved header; 100% available-equity sizing less entry commission; Binance USD-M, 7 basis points per filled leg; 50,000 USDT; 0.001 base-unit lot steps; BTC 0.1 and ETH 0.01 price steps.",
            "activity": "Last complete 5m within each completed UTC day. TP1 price available on first daily recalculation after position opens. Alternate tested policies disagree on whether the original trailing reserve can be reduced then. Main policy grants source call-order TP1 priority and limits the trail to remaining size.",
            "costs": "Published code rate is 7 bp. The separate 1 bp case is only a cost sensitivity. Funding uses exchange archive rates and proxy mark-hour open, applied before coincident simulated trade events. The reconciliation confirms opening, reduction and closure sizes.",
            "verification": "Opposite within-minute OHLC paths produce identical canonical money results and win counts; some fill minutes differ. The headline low-first lane matches the signed tape sequence on the October BTC stop: the 28,365.2 peak precedes the stop crossing by 8.288 seconds, so the high-first OHLC minute is invalid there. Exit print VWAP is separate from the modeled order price. Exact queue, individual execution order and FMZ venue settings remain unverified.",
            "drawdown": "Closed-equity drawdown. It does not describe floating losses or bar-by-bar equity.",
            "native": "Both source-anchored BTC opening date markers match June 18 and September 29, but the first modeled close differs from the published daily bucket and gross, fees and net differ. This is a separate reproducible Binance USD-M research scope."
        },
        "sources": {
            "FMZ_publication": NATIVE,
            "Pine_v4_orders": "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
            "LTF_merge": "https://www.tradingview.com/pine-script-docs/en/v5/concepts/Other_timeframes_and_data.html/",
            "MFI_overload": "https://www.tradingview.com/pine-script-docs/migration-guides/to-pine-version-5/",
            "Binance_archives": "https://github.com/binance/binance-public-data"
        }
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--refresh-signed", action="store_true")
    args = p.parse_args()
    replay = load("replay5211.json")
    if args.refresh_signed or not Path("signed5211.json").exists():
        stage_signed(replay)
    result = report(replay, load("signed5211.json"))
    out = ROOT / "fmz-round94-5211-causal-partial-trail.json"
    out.write_text(json.dumps(result, ensure_ascii=False, default=str, indent=2)+"\n", encoding="utf-8", newline="\n")
    print("Verified", out.name, sha256(out.read_bytes()).hexdigest())
    for row in result["results"]:
        print(row["market"], row["trades"], row["net"], row["net_dd"])
