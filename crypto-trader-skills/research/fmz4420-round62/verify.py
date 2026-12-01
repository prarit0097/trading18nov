from csv import reader
from gzip import open as gzopen
from hashlib import file_digest
from math import isclose
from pathlib import Path
import json
from collections import defaultdict
import sys

def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()

def eq(left, right):
    assert isclose(left, right, rel_tol=1e-11, abs_tol=1e-10), (left, right)

def archive_rows(raw, name, times, cutoff_override):
    result = {}
    t = sorted(set(times))
    live = None
    i = 0
    with gzopen(raw, "rt", encoding="utf-8", newline="") as stream:
        rows = reader(stream)
        next(rows)
        for row in rows:
            arrival = int(row[3])
            while i < len(t) and arrival > cutoff_override(t[i]):
                assert live is not None, (raw, str(t[i]))
                result[t[i]] = live
                i += 1
            if i == len(t):
                break
            if name != "derivative_ticker" or row[10]:
                live = row
    assert i == len(t)
    return result

def independent_drawdown(run, markets, data, first_second):
    symbols = tuple(markets)
    tapes = {}
    for s in symbols:
        tape = data / f"{s}-tape.jsonl"
        assert sha(tape) == markets[s]["compact_tape_sha256"]
        tapes[s] = [json.loads(line) for line in tape.read_text(encoding="utf-8").splitlines()]
    first_order = min(event["requestAt"] for event in run["fills"])
    by_time = defaultdict(list)
    for event in run["fills"]:
        by_time[event["requestAt"]].append(event)
    funding_at = defaultdict(float)
    for event in run["fundingReceipts"]:
        funding_at[((event["timestamp"] + 999) // 1000) * 1000] += event["cost"]
    positions = {s: (0.0, 0.0) for s in symbols}
    starting = run["openingCash"]
    cumulative_fees, cumulative_funding, realized = 0.0, 0.0, 0.0
    peaks = [starting] * 3
    losses = [0.0] * 3
    dd_pct = 0.0
    for t in range(first_order, run["ending"] + 1, 1000):
        mars = {s: tapes[s][t // 1000 - first_second][7] for s in symbols}
        cumulative_funding += funding_at[t]
        for event in [None, *by_time[t]]:
            if event is not None:
                s = event["symbol"]
                qty, cost = positions[s]
                if event["direction"] == "buy":
                    positions[s] = (qty + event["quantity"], cost + event["quantity"] * event["fill"])
                else:
                    eq(qty, event["quantity"])
                    realized += qty * event["fill"] - cost
                    positions[s] = (0.0, 0.0)
                cumulative_fees += event["fee"]
            unrealized = sum(qty * mars[s] - cost for s, (qty, cost) in positions.items())
            gross = starting + realized + unrealized
            readings = [gross, gross - cumulative_fees, gross - cumulative_fees - cumulative_funding]
            for i, value in enumerate(readings):
                peaks[i] = max(peaks[i], value)
                losses[i] = max(losses[i], peaks[i] - value)
            dd_pct = max(dd_pct, (peaks[2] - readings[2]) / peaks[2])
    for metric, expected in zip(("gross", "fee", "net", "netPct"), (*losses, dd_pct), strict=True):
        eq(run["maxDrawdown"][metric], expected)

def audit(path, data):
    report = json.loads(path.read_text(encoding="utf-8"))
    run = report["baseline"]
    manifest = report["market_inputs"]
    assert sha(Path("4420.md")) == report["source"]["pinned_document_sha256"]
    assert not run["orderRejections"]
    wallet = run["openingCash"]
    all_fills = sorted(run["fills"], key=lambda row: row["requestAt"])
    by_symbol = {}
    for symbol, market in manifest["markets"].items():
        filled = [fill for fill in all_fills if fill["symbol"] == symbol]
        funds = [funding for funding in run["fundingReceipts"] if funding["symbol"] == symbol]
        tapes = {}
        for name, feed in market["archives"].items():
            raw = data / feed["path"]
            assert sha(raw) == feed["sha256"]
            targets = [fill["requestAt"] for fill in filled]
            if name == "derivative_ticker":
                targets += [funding["timestamp"] for funding in funds]
            tapes[name] = archive_rows(raw, name, targets, lambda t: t // 1000 * 10**6)
        assert sha(data / f"{symbol}-funding.json") == market["funding_history"]["sha256"]
        for fill in filled:
            t = fill["requestAt"]
            trade = tapes["trades"][t]
            quote = tapes["quotes"][t]
            book = tapes["book_snapshot_5"][t]
            mark = tapes["derivative_ticker"][t]
            assert trade[4] == fill["decisionTradeId"] and int(trade[3]) == fill["decisionTradeAt"]
            eq(float(trade[6]), fill["decisionTradePrice"])
            assert int(quote[3]) == fill["quoteAt"]
            eq(float(quote[5]), fill["quotedAsk"])
            eq(float(quote[6]), fill["quotedBid"])
            assert int(mark[3]) == fill["markAt"]
            eq(float(mark[10]), fill["mark"])
            assert int(book[3]) == fill["depthAt"]
            assert 0 <= t - int(book[3]) / 1000 < 1000
            start = 4 if fill["direction"] == "buy" else 6
            qty = fill["quantity"]
            independently_filled = []
            for i in range(start, 24, 4):
                take = min(qty, float(book[i + 1] or 0))
                if take <= 1e-12:
                    break
                qty -= take
                independently_filled.append((float(book[i]), take))
            assert qty < 1e-12
            assert len(independently_filled) == len(fill["execution"])
            for (price, size), actual in zip(independently_filled, fill["execution"], strict=True):
                eq(price, actual["price"])
                eq(size, actual["quantity"])
            notional = sum(price * size for price, size in independently_filled)
            eq(notional / fill["quantity"], fill["fill"])
            eq(notional * run["rate"], fill["fee"])
        for receipt in funds:
            t = receipt["timestamp"]
            raw = next(entry for entry in market["funding_history"]["rows"] if entry["fundingTime"] == t)
            assert raw["fundingRate"] == receipt["rate"]
            if receipt["markDerivedFromTape"]:
                eq(float(tapes["derivative_ticker"][t][10]), receipt["mark"])
            eq(receipt["cost"], receipt["quantity"] * receipt["mark"] * float(raw["fundingRate"]))
        cohorts = []
        open_fills = []
        open_funding = 0.0
        total_fee = 0.0
        for t, kind, event in sorted([(f["requestAt"], 1, f) for f in filled] +
                                     [(f["timestamp"], 0, f) for f in funds], key=lambda v: v[:2]):
            if not kind:
                assert open_fills
                eq(event["quantity"], sum(entry["quantity"] for entry in open_fills))
                open_funding += event["cost"]
                wallet -= event["cost"]
            else:
                wallet -= event["fee"]
                total_fee += event["fee"]
                if event["direction"] == "buy":
                    open_fills.append(event)
                else:
                    qty = sum(entry["quantity"] for entry in open_fills)
                    eq(event["quantity"], qty)
                    buy_cost = sum(entry["fill"] * entry["quantity"] for entry in open_fills)
                    gross = event["fill"] * qty - buy_cost
                    fees = sum(entry["fee"] for entry in open_fills) + event["fee"]
                    cohorts.append((gross, fees, open_funding))
                    wallet += gross
                    open_fills = []
                    open_funding = 0.0
        symbol_closes = [trade for trade in run["closed"] if trade["symbol"] == symbol]
        for output, (gross, fees, funding) in zip(symbol_closes, cohorts, strict=True):
            eq(output["gross"], gross)
            eq(output["fees"], fees)
            eq(output["funding"], funding)
            eq(output["net"], gross - fees - funding)
        if open_fills:
            pos = run["position"][symbol]
            eq(pos["quantity"], sum(entry["quantity"] for entry in open_fills))
            eq(pos["funding"], open_funding)
        else:
            assert run["position"][symbol] is None
        by_symbol[symbol] = {"verified_fills":len(filled), "verified_closes":len(cohorts),
                             "verified_funding_events":len(funds), "fee":total_fee}
    eq(run["wallet"], wallet)
    independent_drawdown(run, manifest["markets"], data, manifest["start_utc_second"])
    for output in report["results"]:
        eq(output["net"], sum(item["net"] for item in run["closed"]))
        eq(output["net_dd"], run["maxDrawdown"]["net"])
    print(path.name, by_symbol, "wallet", wallet, flush=True)
    return report

if len(sys.argv) == 3:
    audit(Path(sys.argv[1]), Path(sys.argv[2]))
