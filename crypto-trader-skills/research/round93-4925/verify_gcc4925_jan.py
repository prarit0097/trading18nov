import csv
import gzip
import hashlib
import json
from bisect import bisect_left
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent
COINS = ("BTC", "ETH", "BCH", "LTC")
TWO_SECONDS = 2_000_000
START = 1640995260000000
HORIZON = 1641081598000000
FEE = D("0.001")
REPORT = ROOT / "fmz-native-round93-4925-funding-basket.json"


def decimal_aligned(value, precision):
    factor = D(10) ** precision
    return int(value * factor) / factor


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def archive_points(coin, targets):
    path = ROOT / f"jan-{coin}USDT.csv.gz"
    ordered = sorted(targets)
    output = [None] * len(ordered)
    last = None
    track = 0
    with gzip.open(path, "rt", newline="", encoding="ascii") as stream:
        for row in csv.DictReader(stream):
            assert row["exchange"] == "binance" and row["symbol"] == coin + "USDT"
            recv = int(row["local_timestamp"])
            end = bisect_left(ordered, recv, lo=track)
            if end > track:
                output[track:end] = [last] * (end - track)
                track = end
            if track == len(ordered):
                break
            fields = tuple(row[field] for field in ("bid_price", "ask_price", "bid_amount", "ask_amount"))
            last = (recv, int(row["timestamp"]), *(D(x) for x in fields)) if all(fields) else None
    output[track:] = [last] * (len(ordered) - track)
    return dict(zip(ordered, output, strict=True))


def close(a, b):
    return abs(D(a) - D(b)) < D("1e-19")


def safe(book, time):
    if book is None:
        return False
    recv, time_event, bid, ask, bid_qty, ask_qty = book
    return time_event <= recv <= time < recv + 15_000_001 and 0 < bid <= ask and min(ask_qty, bid_qty) > 0


def report_book_array(doc):
    runs = doc["cases"].values()
    grid_end = max(r["stop"]["timestamp_us"] for r in runs)
    targets = set(range(START, grid_end + 1, TWO_SECONDS))
    targets.update(e["seek_us"] for run in runs for e in run["original_order_calls"])
    points = {c: archive_points(c, targets) for c in COINS}
    for c in COINS:
        file = ROOT / f"jan-{c}USDT.csv.gz"
        assert digest(file) == doc["book_archives"][c]["sha256"]
    return points


def verify_case(case, books):
    positions = {c: D(case["opening_holdings"][c]) for c in COINS}
    cash = D(case["starting_cash"])
    executed, gross_fees = 0, D(0)
    stop = case["stop"]
    end = stop["timestamp_us"]
    expected, n = 0, 0
    events = case["original_order_calls"]
    max_dd = max_amount = D(0)
    peak = D(case["opening_mark_usdt"])
    for clock in range(START, end + 1, TWO_SECONDS):
        book = {c: books[c][clock] for c in COINS}
        if not all(safe(x, clock) for x in book.values()):
            assert clock == end and stop["reason"] == "InvalidBook"
            coin, timestamp, receive = stop["arguments"]
            assert timestamp == clock and not safe(book[coin], clock)
            assert receive == book[coin][0] if book[coin] is not None else receive is None
            break
        mids = {c: (book[c][2] + book[c][3]) / 2 for c in COINS}
        values = {c: positions[c] * mids[c] for c in COINS}
        nav = cash + sum(decimal_aligned(values[c], 4) for c in COINS)
        for coin in COINS:
            weight = values[coin] / nav
            if D("0.19") <= weight <= D("0.21"):
                continue
            step_digits = {"BTC": 5, "ETH": 4, "BCH": 3, "LTC": 3}[coin]
            quantity = decimal_aligned(abs(values[coin] - nav * D("0.2")) / mids[coin], step_digits)
            if quantity < D(10) ** -step_digits or quantity * values[coin] <= 10:
                continue
            assert coin != "BCH" or clock == end
            if coin == "BCH":
                assert stop["reason"] == "KeyError" and stop["arguments"] == ["BCH"]
                assert stop["last_call"] == ["SetCurrency", "BCH_USDT"]
                return executed, gross_fees
            order = events[n]
            n += 1
            buying = weight < D("0.19")
            assert (order["asset"], order["side"], order["decision_us"]) == (
                coin, "BUY" if buying else "SELL", clock)
            assert D(order["amount"]) == quantity
            price_prec = 1 if coin == "LTC" else 2
            expected_limit = decimal_aligned(book[coin][2] * (D("1.03") if buying else D("0.97")), price_prec)
            assert expected_limit == D(order["limit"])
            should_reject_filters = expected_limit * quantity < 10
            if order["state"] == "rejected_archived_filters":
                assert should_reject_filters
                continue
            assert not should_reject_filters
            if order["state"] == "rejected_funds_in_model":
                assert (buying and cash < expected_limit * quantity) or (not buying and positions[coin] < quantity)
                continue
            recv_at = clock + case["latency_us"]
            assert recv_at == order["seek_us"]
            display = books[coin][recv_at]
            if order["state"] == "unresolved_book":
                assert not safe(display, recv_at) and clock == end
                return executed, gross_fees
            assert safe(display, recv_at)
            recv, time_event, bid, ask, bid_qty, ask_qty = display
            price = ask if buying else bid
            size = ask_qty if buying else bid_qty
            assert D(order["displayed_price"]) == price and D(order["displayed_qty"]) == size
            assert (order["book_receive_us"], order["book_event_us"]) == (recv, time_event)
            supported = size >= quantity and (expected_limit >= ask if buying else expected_limit <= bid)
            if order["state"] == "unresolved_resting_or_deeper_fill":
                assert not supported and clock == end
                return executed, gross_fees
            assert supported and order["state"] == "modeled_immediate_displayed_fill"
            executed += 1
            gross = price * quantity
            fee = quantity * FEE if buying else gross * FEE
            assert D(order["fee"]) == fee and D(order["fee_usdt"]) == gross * FEE
            assert D(order["value_usdt"]) == gross
            assert order["fee_asset"] == (coin if buying else "USDT")
            cash += -gross if buying else gross - fee
            positions[coin] += quantity - fee if buying else -quantity
            gross_fees += gross * FEE
        eq = cash + sum(positions[c] * mids[c] for c in COINS)
        peak = max(peak, eq)
        max_amount = max(max_amount, peak - eq)
        max_dd = max(max_dd, (peak - eq) / peak)
        expected += 1
    assert expected == case["elapsed_polls"] and n == len(events)
    assert all(close(positions[c], case["retained_holdings"][c]) for c in COINS)
    assert close(cash, case["retained_cash_usdt"])
    assert close(max_dd, case["sampled_mid_mark_max_dd_pct"])
    assert close(max_amount, case["sampled_mid_mark_max_dd_usdt"])
    return executed, gross_fees


def main():
    doc = json.loads(REPORT.read_text(encoding="utf-8"))
    assert doc["results"] == []
    assert digest(ROOT / "4925.md") == doc["source"]["sha256"]
    assert digest(ROOT / "metadata.json") == doc["metadata"]["evidence_sha256"]
    assert doc["coverage"][0]["status"].startswith("Pending")
    books = report_book_array(doc)
    for name, case in doc["cases"].items():
        count, fees = verify_case(case, books)
        print(f"{name}: {case['elapsed_polls']} complete polls, {count} modeled eligible fills, {fees} USDT gross modeled fee, stop={case['stop']['reason']}")
    print("Verified causal books, unchanged-source order gates, displayed quantity, ledger and pending coverage")


if __name__ == "__main__":
    main()
