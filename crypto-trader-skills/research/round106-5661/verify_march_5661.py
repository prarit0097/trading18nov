"""Replay the original #5661 Python branches using a bounded March 1 market snapshot."""

import argparse
from collections import defaultdict
import csv
from datetime import UTC, datetime
from decimal import Decimal
import gzip
import hashlib
from io import StringIO
import json
from math import inf, nextafter
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit


DAY = "2024-03-01"
SECOND = 1_000_000
START = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * SECOND
END = START + 86_400 * SECOND
WIDTH = 300 * SECOND
WAIT = 100_000
VENUE = "kucoin-futures"
MARKET = "XBTUSDTM"
SOURCE_DOC = "e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559"
SOURCE_CODE = "d08a1886a3f7ef568d1e8a1ad575cb9bfcf8079e0846139602102fb1b484cb06"
CAPTURE_SHA = "59272e919718a69d2528710cf35d71a39071f2ef62411b48828689689f096f63"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def utc(stamp):
    seconds, micros = divmod(stamp, SECOND)
    return datetime.fromtimestamp(seconds, UTC).replace(microsecond=micros).isoformat()


def pin_inputs(root):
    archive = root / "round105" / "kumex"
    capture = archive / "tardis-oldest-response.json"
    assert digest(capture) == CAPTURE_SHA
    staged = json.loads(capture.read_bytes())
    tape = {}
    for kind in ("trades", "quotes"):
        receipt = staged[f"march01-{kind}"]
        assert receipt["url"] == f"https://datasets.tardis.dev/v1/{VENUE}/{kind}/2024/03/01/{MARKET}.csv.gz"
        path = archive / f"march01-{kind}.csv.gz"
        assert receipt["status"] == 200 and receipt["size"] == path.stat().st_size
        assert receipt["sha256"] == digest(path)
        tape[kind] = path
    document = root / "round94" / "kumex5661" / "5661.md"
    assert digest(document) == SOURCE_DOC
    fence = chr(96) * 3
    code = document.read_text(encoding="utf-8").split(f"{fence} python\n", 1)[1].split(f"\n{fence}", 1)[0] + "\n"
    assert hashlib.sha256(code.encode()).hexdigest() == SOURCE_CODE
    return tape, staged, compile(code, "archived-fmz-207155.py", "exec")


def trade_census(path):
    buckets = defaultdict(list)
    stats = {"rows": 0, "event_outside_session": 0, "event_after_receipt": 0}
    prior_receipt = START
    with gzip.open(path, "rt", encoding="ascii", newline="") as file:
        for line in csv.DictReader(file):
            assert line["exchange"] == VENUE and line["symbol"] == MARKET
            event, receipt = int(line["timestamp"]), int(line["local_timestamp"])
            assert prior_receipt <= receipt < END and line["side"] in ("buy", "sell")
            prior_receipt = receipt
            price, size = Decimal(line["price"]), int(line["amount"])
            assert price > 0 and size > 0
            stats["rows"] += 1
            stats["event_outside_session"] += not START <= event < END
            stats["event_after_receipt"] += event > receipt
            if START <= event < END:
                buckets[event - event % WIDTH].append((event, receipt, price))
    all_openings = list(range(START, END, WIDTH))
    assert list(sorted(buckets)) == all_openings
    extrema = {
        stamp: (
            max(trade[2] for trade in trades),
            min(trade[2] for trade in trades),
            max(trades)[2],
            max(trade[1] for trade in trades),
        )
        for stamp, trades in buckets.items()
    }
    cases = []
    for i, boundary in enumerate(all_openings[30:], start=30):
        history = all_openings[max(0, i - 35):i]
        window = history[-30:]
        high = max(extrema[stamp][0] for stamp in window)
        low = min(extrema[stamp][1] for stamp in window)
        known_through = max(extrema[stamp][3] for stamp in history)
        for event, receipt, trade_price in buckets[boundary]:
            if known_through <= receipt < boundary + SECOND and event <= receipt:
                cases.append({
                    "boundary": boundary, "event": event, "receipt": receipt,
                    "raw_price": trade_price, "price": int(trade_price), "high": high, "low": low,
                    "history": history, "history_known_through": known_through,
                })
    assert all(a["receipt"] <= b["receipt"] for a, b in zip(cases, cases[1:]))
    stats.update({"nonempty_five_minute_buckets": len(buckets), "same_session_warmup_buckets": 30})
    return cases, extrema, stats


def quote_census(path, cases):
    times = sorted({case["receipt"] + WAIT for case in cases})
    witnesses = {}
    index = 0
    previous_quote = None
    previous_receipt = START
    stats = {"rows": 0, "event_after_receipt": 0, "missing_or_crossed_bbo": 0}
    with gzip.open(path, "rt", encoding="ascii", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["exchange", "symbol", "timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]
        for venue, market, event, receipt, ask_size, ask, bid, bid_size in rows:
            assert venue == VENUE and market == MARKET
            event, receipt = int(event), int(receipt)
            assert previous_receipt <= receipt < END
            previous_receipt = receipt
            while index < len(times) and times[index] < receipt:
                witnesses[times[index]] = previous_quote
                index += 1
            if ask and bid and ask_size and bid_size:
                ask, bid = float(ask), float(bid)
                ask_size, bid_size = int(ask_size), int(bid_size)
                assert ask > 0 and bid > 0 and ask_size >= 0 and bid_size >= 0
                usable = bid < ask
            else:
                usable = False
            stats["rows"] += 1
            stats["event_after_receipt"] += event > receipt
            stats["missing_or_crossed_bbo"] += not usable
            if usable:
                previous_quote = (event, receipt, bid, ask, bid_size, ask_size)
            else:
                previous_quote = None
    assert index == len(times)
    stats["unique_model_arrival_times"] = len(times)
    stats["valid_bbo_by_arrival"] = sum(quote is not None and quote[0] <= quote[1] <= stamp for stamp, quote in witnesses.items())
    return witnesses, stats


class EndReplay(BaseException):
    pass


def exact_source(code, sample, extrema, qty, valve, include_forming=True):
    """Feed one causal snapshot to the pinned script with in-memory predictors and sink."""
    opening = sample["boundary"]
    clock = opening // SECOND
    latched = False
    position_reads = []
    orders = []
    setup = {
        "api_key": "", "api_secret": "", "api_passphrase": "", "is_sandbox": False,
        "symbol": MARKET, "resolution": 5, "valve": valve, "leverage": 3, "size": 1,
    }

    def now():
        nonlocal latched
        if latched:
            raise EndReplay
        latched = True
        return sample["receipt"] / SECOND

    def config(filename, mode):
        assert (filename, mode) == ("config.json", "r")
        return StringIO(json.dumps(setup))

    def history(method, url, headers, timeout):
        request = urlsplit(url)
        assert method == "GET" and headers == {} and timeout == 5
        assert request.netloc == "kitchen.kumex.com" and request.path == "/kumex-kline/history"
        assert parse_qs(request.query) == {
            "symbol": [MARKET], "resolution": ["5"], "from": [str(clock - 35 * WIDTH // SECOND)], "to": [str(clock)],
        }
        stamps = sample["history"]
        data = {
            "s": "ok", "t": [stamp // SECOND for stamp in stamps],
            "h": [float(extrema[stamp][0]) for stamp in stamps],
            "l": [float(extrema[stamp][1]) for stamp in stamps],
            "c": [float(extrema[stamp][2]) for stamp in stamps],
        }
        if include_forming:
            data["t"].append(clock)
            for key in ("h", "l", "c"):
                # The strategy only consumes the forming close.
                data[key].append(float(sample["raw_price"]))
        return SimpleNamespace(status_code=200, json=lambda: data)

    def position(symbol):
        position_reads.append(symbol)
        return {"currentQty": qty, "realLeverage": 3}

    def limit(symbol, side, leverage, size, price):
        orders.append((symbol, side, leverage, size, price))
        return {"orderId": "offline-intent"}

    api = SimpleNamespace(get_position_details=position, create_limit_order=limit)
    modules = {
        "json": json, "time": SimpleNamespace(time=now), "requests": SimpleNamespace(request=history),
        "kumex.client": SimpleNamespace(Trade=lambda *args, **kwargs: api),
    }
    environment = {
        "__name__": "__main__", "__builtins__": {
            "__build_class__": __build_class__, "__import__": lambda name, *args: modules[name],
            "open": config, "print": lambda *args: None, "object": object, "int": int, "float": float,
            "Exception": Exception, "ValueError": ValueError,
        },
    }
    try:
        exec(code, environment)
    except EndReplay:
        assert position_reads == ([MARKET] if include_forming else [])
        return orders
    raise AssertionError("Replay did not reach its one-request boundary")


def audit(cases, extrema, code, quotes):
    report = defaultdict(int)
    for case in cases:
        price, high, low = case["price"], float(case["high"]), float(case["low"])
        width = (high - low) / (high + low)
        admitted = exact_source(code, case, extrema, 0, nextafter(width, inf))
        below_or_equal = exact_source(code, case, extrema, 0, width)
        held_long = exact_source(code, case, extrema, 1, width)
        held_short = exact_source(code, case, extrema, -1, width)
        exclusive = exact_source(code, case, extrema, 0, nextafter(width, inf), include_forming=False)
        assert below_or_equal == [] and exclusive == []
        assert admitted == ([(MARKET, "buy" if price > high else "sell", 3, 1, price)] if price != high else [])
        assert held_long == ([(MARKET, "sell", 3, 1, price)] if price < low else [])
        assert held_short == ([(MARKET, "buy", 3, -1, price)] if price > high else [])
        report["pinned_source_executions"] += 5
        report["flat_buy_prefixes_if_valve_admits"] += price > high
        report["flat_sell_prefixes_if_valve_admits"] += price < high
        report["held_long_exit_prefixes"] += len(held_long)
        report["held_short_exit_prefixes"] += len(held_short)
        report["exclusive_response_intents"] += len(exclusive)
        target = case["receipt"] + WAIT
        quote = quotes[target]
        valid = quote is not None and quote[0] <= quote[1] <= target
        report["prefixes_with_causal_bbo"] += valid
        report["flat_sell_prefixes_marketable_with_one_lot_at_100ms"] += bool(
            price < high and valid and quote[2] >= price and quote[4] >= 1
        )
    assert report["flat_buy_prefixes_if_valve_admits"] == report["held_long_exit_prefixes"] == report["held_short_exit_prefixes"] == 0
    return dict(report)


def bound_witness(case, band):
    result = {
        key: case[key] for key in ("boundary", "event", "receipt", "raw_price", "price", "high", "low", "history_known_through")
    }
    result["boundary_utc"] = utc(result["boundary"])
    result["source_price_minus_band_usdt"] = case["price"] - case[band]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    input_files, capture, code = pin_inputs(args.root)
    cases, extrema, trades = trade_census(input_files["trades"])
    quotes, quote_stats = quote_census(input_files["quotes"], cases)
    replay = audit(cases, extrema, code, quotes)
    closest_high = max(cases, key=lambda case: case["price"] - case["high"])
    closest_low = min(cases, key=lambda case: case["price"] - case["low"])
    assert closest_high["price"] - closest_high["high"] == -1
    report = {
        "coverage": [[5661, "Pending · March KuCoin exact branch boundary",
                      "March 1 published XBTUSDTM quotes and trades pass archived hashes. Five-minute causal prefixes contain no above-upper long entry or short exit and no below-lower held-long exit. A same-session closed trade and the original KuMEX configuration, response semantics and fills remain unavailable."]],
        "results": [],
        "session": DAY, "exchange": VENUE, "symbol": MARKET,
        "source_document_sha256": SOURCE_DOC, "source_python_sha256": SOURCE_CODE,
        "stage_manifest_sha256": CAPTURE_SHA,
        "input": {kind: capture[f"march01-{kind}"] for kind in input_files},
        "trade_input_validation": trades, "quote_input_validation": quote_stats,
        "causal_prefixes": len(cases), "unique_prefix_boundaries": len({case["boundary"] for case in cases}),
        "exact_source_branch_census": replay,
        "closest_to_upper": bound_witness(closest_high, "high"),
        "closest_to_lower": bound_witness(closest_low, "low"),
        "prior_evidence": {
            "file": "research/round100-5661/fmz-native-round103-5661-kumex-long-exit-boundary.json",
            "2023-01-01": "One potential long timestamp, no later admitted lower break under the market-origin-time proxy.",
            "2024-02-01": "No above-upper opening-second prices among 505 causal prefixes in 95 opening seconds.",
        },
        "scope": {
            "interval_minutes": 5,
            "history": "Use the 30 previous completed nonempty bars from the prior 35-bar range, within the same UTC day and already observed by collector receipt.",
            "clock": "Earlier limits retained: inclusive forming-bar case uses only prints originating and received before the first second ends. The exclusive-upper control supplies only earlier candles. Archive timing is collector reception, and the author's historical Kitchen response semantics are unresolved.",
            "entry_exit": "The original close is truncated to int. Buy entry and short exit require strictly above the previous high. Long exit requires strictly below the previous low. The flat sell gate uses strictly below the previous high.",
            "valve": "Evaluate exact source with the range as its valve and with the next larger Python float. This brackets the strict inequality for each snapshot without selecting a single threshold.",
            "quotes": "Latest causal received BBO at signal receipt + 100ms for one lot is only an immediate marketability check for a hypothetical order. Prefixes need not correspond to distinct polling decisions.",
            "score": "No source-aligned same-session closed trade can be credited in the tested model. No fees, funding, P&L or drawdown assigned. Prior dates remain separate.",
        },
        "references": {
            "publication": "https://www.fmz.com/strategy/207155",
            "clock_convention": "https://www.tradingview.com/charting-library-docs/latest/connecting_data/UDF/",
            "collector_clock": "https://docs.tardis.dev/downloadable-csv-files/data-types",
        },
    }
    target = Path(__file__).resolve().with_name("fmz-native-round106-5661-march-causal-boundary.json")
    target.write_text(json.dumps(report, indent=2, sort_keys=True, default=str, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"report": target.name, "sha256": digest(target), "trades": trades, "quotes": quote_stats, "prefixes": len(cases), "branch_census": replay}, indent=2))


if __name__ == "__main__":
    main()
