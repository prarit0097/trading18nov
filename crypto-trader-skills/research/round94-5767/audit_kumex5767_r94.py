import csv
import gzip
import json
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPORT = HERE / "fmz-native-round94-5767-kumex-pair.json"
DAY = "2025-03-01"
SYMBOLS = {"XBTUSDM": "BTCUSDM", "XBTMH25": "XBTMH25"}


def epoch(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def trade_values(symbol):
    file = HERE / f"{SYMBOLS[symbol]}-trades-{DAY}.zip"
    with ZipFile(file) as zipped, zipped.open(zipped.namelist()[0]) as contents:
        lines = contents.read().decode("utf-8-sig").splitlines()
    return [(int(s["trade_time"]), D(s["price"])) for s in csv.DictReader(lines)]


def quote_witness(symbol, arrivals):
    result = {}
    latest = None
    ordered = iter(sorted(arrivals))
    stamp = next(ordered)
    file = HERE / f"20250301-{symbol}-quotes.csv.gz"
    with gzip.open(file, "rt", encoding="ascii") as stream:
        next(stream)
        for line in stream:
            fields = line.rstrip().split(",")
            assert fields[1] == symbol
            receive = int(fields[3])
            while stamp < receive:
                result[stamp] = latest
                stamp = next(ordered, None)
                if stamp is None:
                    return result
            latest = (receive, D(fields[4]), D(fields[5]), D(fields[6]), D(fields[7]))
    raise RuntimeError("missing later quote support")


def main():
    doc = json.loads(REPORT.read_text(encoding="utf-8"))
    assert doc["coverage"][0][1].startswith("Pending") and doc["results"] == []
    modern = doc["modeled_2025_partial_lifecycle"]
    first = epoch(modern["first_joint_minute_utc"])
    last = epoch(modern["last_sampled_minute_utc"])
    assert first == 1740866280000
    cases = modern["cases"]
    traces = {s: trade_values(s) for s in SYMBOLS}
    basis = []
    for clock in range(first, last + 1, 60_000):
        a = next(p for m,p in reversed(traces["XBTUSDM"]) if m <= clock)
        b = next(p for m,p in reversed(traces["XBTMH25"]) if m <= clock)
        basis.append(a-b)
    assert max(basis) == D(modern["maximum_spread_ever_after_open"]) < 35
    assert basis[0] < 20
    witnesses = {}
    for sym in SYMBOLS:
        desired = {fill["modeled_order_arrival_us"] for case in cases
                   for fill in case["modeled_market_fills"] if fill["market"] == sym}
        witnesses[sym] = quote_witness(sym, desired)
    for case in cases:
        assert len(basis) == case["polls"] == 122 and case["open_inventory"] == {"XBTUSDM":1,"XBTMH25":-1}
        total = D(0)
        assert len(case["modeled_market_fills"]) == 2
        for leg in case["modeled_market_fills"]:
            receive, asksize, ask, bid, bidsize = witnesses[leg["market"]][leg["modeled_order_arrival_us"]]
            qty, limit, price = leg["lots"], D(leg["limit"]), D(leg["modeled_fill_price"])
            assert receive == leg["quote_receive_utc_us"]
            if leg["order_side"] == "buy":
                assert asksize >= qty and limit >= price == ask
            else:
                assert bidsize >= qty and limit <= price == bid
            total += D(qty) * D("0.0006") / price
        assert total == D(case["total_opening_fee_XBT"])
    print("Independent quote streaming, two-sided capacity, fees, spread window and Pending coverage verified")


if __name__ == "__main__":
    main()
