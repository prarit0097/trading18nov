"""Screen six dated July contracts under each compatible provisional FMZ warmup."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import numpy as np

DAY = "2020-07-01"
START = int(datetime.fromisoformat(DAY).replace(tzinfo=timezone.utc).timestamp()) * 1_000_000
HOUR = 3_600_000_000
END = START + HOUR * 24
CLOCK = np.arange(START, END, 3_000_000, dtype=np.int64)
THRESHOLD = 0.02
ROLES = ("200703", "200710", "200925")
SOURCE = "125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47"


def digest(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    raw = path.read_bytes()
    assert digest(raw) == expected, path.name
    return raw


def traded(paths, symbol):
    trades = []
    path, pin = paths
    checked(path, pin)
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for i, row in enumerate(csv.DictReader(stream)):
            assert row["exchange"] == "okex-futures" and row["symbol"] == symbol
            event, receipt = int(row["timestamp"]), int(row["local_timestamp"])
            if START <= event < END:
                assert event <= receipt
                trades.append((event, i, receipt, Decimal(row["price"])))
    hourly = defaultdict(list)
    for event, i, receipt, price in trades:
        hourly[event // HOUR * HOUR].append((event, i, receipt, price))
    assert sorted(hourly) == list(range(START, END, HOUR))
    closings = {moment: max(items) for moment, items in hourly.items()}
    ordered = sorted(trades, key=lambda row: (row[2], row[1]))
    receipts = np.array([r[2] for r in ordered], dtype=np.int64)
    events = np.array([r[0] for r in ordered], dtype=np.int64)
    prices = np.array([float(r[3]) for r in ordered], dtype=np.float64)
    return closings, receipts, events, prices


def book(path, expected, symbol):
    checked(path, expected)
    dtype = [("event", "i8"), ("receipt", "i8"), ("ask_qty", "f8"), ("ask", "f8"), ("bid", "f8"), ("bid_qty", "f8")]
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        rows = csv.reader(stream)
        assert next(rows) == ["exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]
        def lines():
            for row in rows:
                if not row:
                    continue
                assert len(row) == 8
                venue, instrument, event, receipt, *prices = row
                assert venue == "okex-futures" and instrument == symbol
                yield (int(event), int(receipt), *(float(x) if x else float("nan") for x in prices))
        events = np.fromiter(lines(), dtype=dtype)
    assert np.all(events["receipt"][1:] >= events["receipt"][:-1])
    index = np.searchsorted(events["receipt"], CLOCK, side="right") - 1
    view = events[np.maximum(index, 0)]
    valid = (index >= 0) & (view["bid"] > 0) & (view["ask"] >= view["bid"])
    valid &= (view["bid_qty"] > 0) & (view["ask_qty"] > 0)
    fresh = valid & (view["event"] <= CLOCK) & (CLOCK - view["event"] <= 5_000_000)
    fresh &= (CLOCK - view["receipt"] <= 5_000_000)
    return view, valid, fresh, len(events)


def warmup(path, expected, exact_close):
    raw = checked(path, expected)
    rows = json.loads(raw)
    tick = Decimal(str(rows["detail"]["priceTick"]))
    bars = {int(r[0])*1000: r for r in rows["data"]}
    assert all(t in bars for t in range(START-51*HOUR, END, HOUR))
    differences = [abs(Decimal(bars[t][4]) * tick - item[3]) for t, item in exact_close.items()]
    earlier = {t: (Decimal(bars[t][4]) * tick, t + HOUR) for t in range(START-51*HOUR, START, HOUR)}
    earlier.update({t: (item[3], max(t + HOUR, item[2])) for t, item in exact_close.items()})
    return earlier, {"july_closes_within_tick": sum(d <= tick for d in differences),
                     "maximum_july_close_gap": str(max(differences)), "tick": str(tick)}


def moving_average(rows, trades, forming):
    receipts, events, prices = trades
    query = np.searchsorted(receipts, CLOCK, side="right") - 1
    safe = np.maximum(query, 0)
    hour_open = CLOCK - CLOCK % HOUR
    current_valid = (query >= 0) & (events[safe] >= hour_open) & (events[safe] <= CLOCK)
    averages = np.full(CLOCK.size, np.nan)
    for hour in range(24):
        start = START + hour * HOUR
        valid = hour_open == start
        periods = 29 if forming else 30
        recent = [rows[t] for t in range(start - periods * HOUR, start, HOUR)]
        historical = float(sum(item[0] for item in recent))
        causal = valid & (CLOCK >= max(item[1] for item in recent))
        if forming:
            causal &= current_valid
            averages[causal] = (historical + prices[safe[causal]]) / 30
        else:
            averages[causal] = historical / 30
    return averages


def asof(time):
    return datetime.fromtimestamp(int(time) / 1_000_000, tz=timezone.utc).isoformat()


def gates(books, means):
    view, raw_valid, strict_valid, _ = zip(*books)
    shift = (0, means[1]-means[0], means[2]-means[0])
    bids = [q["bid"]-bias for q, bias in zip(view, shift)]
    asks = [q["ask"]-bias for q, bias in zip(view, shift)]
    common = np.logical_and.reduce([*raw_valid, *(np.isfinite(x) for x in means)])
    fresh_common = np.logical_and.reduce([common, *strict_valid])
    comparisons = []
    for buy, sell in ((0, 1), (1, 0), (0, 2), (2, 0), (1, 2), (2, 1)):
        with np.errstate(invalid="ignore", divide="ignore"):
            ratio = (bids[sell]-asks[buy]) / asks[buy]
        valid = common & (asks[buy] > 0)
        fresh = valid & fresh_common
        assert valid.any() and fresh.any()
        best = int(np.argmax(np.where(valid, ratio, -np.inf)))
        recent = int(np.argmax(np.where(fresh, ratio, -np.inf)))
        first = np.flatnonzero(fresh & (ratio > THRESHOLD))
        comparisons.append({
            "buy_expiry": ROLES[buy], "sell_expiry": ROLES[sell],
            "raw": int(np.sum(valid & (ratio > THRESHOLD))),
            "strict": int(first.size),
            "max_raw": float(ratio[best]), "max_raw_at": asof(CLOCK[best]),
            "max_strict": float(ratio[recent]), "max_strict_at": asof(CLOCK[recent]),
            "first_strict_pass": asof(CLOCK[first[0]]) if first.size else None,
        })
    return {"polls": int(common.sum()), "fresh_polls": int(fresh_common.sum()), "comparisons": comparisons}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--prior-inputs", type=Path, required=True)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--prior-report", type=Path, required=True)
    args = p.parse_args()
    source = checked(args.source, SOURCE).decode("utf-8")
    for token in ("tw_records.length<=50", 'TA.MA(tw_records, 30)', "nw_buy1-(nw_price_ma-tw_price_ma)",
                  'tw_nw:0.02,tw_qt:0.02,nw_qt:0.02', 'var wait_ms=3000'):
        assert token in source, token
    previous = json.loads(args.prior_report.read_bytes())
    assert previous["strategy_id"] == 643 and not previous["exact_warmup_proven"]
    quote_pins = json.loads((args.scratch/"quotes-receipts.json").read_bytes())
    all_trades = json.loads((args.prior_inputs/"receipts-643-july.json").read_bytes())
    trade_pins = {r["symbol"]: r for r in all_trades if r["kind"] == "trades"}
    all_warmups = json.loads((args.prior_inputs/"july-warmup-receipts.json").read_bytes())
    warm_pins = {r["tag"].removeprefix("july-fmz-"): r for r in all_warmups if r.get("http") == 200 and r["tag"].startswith("july-fmz-")}
    overlap = {}
    cases = []
    for coin in ("BTC", "ETH"):
        symbols = [f"{coin}-USD-{role}" for role in ROLES]
        quote_data, baselines = [], []
        for symbol in symbols:
            item, = (r for r in quote_pins if r["symbol"] == symbol)
            quote_data.append(book(args.scratch/item["file"], item["sha256"], symbol))
            trade = trade_pins[symbol]
            close, *tapes = traded((args.prior_inputs/f"{symbol}-trades.bin", trade["sha256"]), symbol)
            lane_models = {}
            overlap[symbol] = {"quote_event_count": quote_data[-1][-1]}
            for lane in previous["candidates_by_dated_contract"][symbol]:
                pin = warm_pins[lane]
                bars, comparison = warmup(args.prior_inputs/f"july-fmz-{lane}.body", pin["sha256"], close)
                overlap[symbol][lane] = comparison
                lane_models[lane] = [moving_average(bars, tapes, forming) for forming in (False, True)]
            assert lane_models
            baselines.append(lane_models)
        for lanes in product(*(tuple(item) for item in baselines)):
            for mode, forming in enumerate(("completed_hours", "including_forming_hour")):
                arrays = [item[lane][mode] for item, lane in zip(baselines, lanes)]
                cases.append({"asset": coin, "warmup_lanes": lanes, "bar_model": forming} | gates(quote_data, arrays))
    totals = [r for s in cases for r in s["comparisons"]]
    widest = max(totals, key=lambda a: a["max_strict"])
    strict = sum(x["strict"] for x in totals)
    count = sum(case["fresh_polls"] for case in cases)
    summary = (
        f"Six dated BTC and ETH books and compatible but unconfirmed FMZ pre-day history give {count:,} five-second "
        f"fresh 3-second observations across {len(cases)} variants. {strict} strict directional checks passed 2%. "
        f"Maximum strict gate was {100*widest['max_strict']:.4f}%. Original Botvstools and pre-day data remain unverified."
    )
    report = {"id": 643, "coverage": [[643, "Pending · July calendar gates checked over full dated sessions", summary]],
              "results": [], "cases": cases, "archive_pins": quote_pins, "july_close_overlap": overlap,
              "protocol_sha256": digest((args.scratch/"protocol.md").read_bytes()), "source_sha256": SOURCE,
              "prior_report_sha256": digest(args.prior_report.read_bytes()),
              "scope": "A conditional price gate only. Candidate FMZ pre-day bars are not independently tied to exact maturities. "
                       "Five-second freshness is a diagnostic. Variants overlap in market time. Amounts, account state and USD face sizes do not enter this ratio. "
                       "No order or settled score is simulated."}
    output = args.scratch / "round113-643-july-full-day.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")
    print(summary)
    print(digest(output.read_bytes()))


if __name__ == "__main__":
    main()

