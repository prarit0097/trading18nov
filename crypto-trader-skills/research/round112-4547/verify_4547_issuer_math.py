"""Independently check the published AXS diagnostic quantities and economics."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

ISSUER = "https://data.binance.vision/data/futures/um/"
FILES = {
    "mark-file": "daily/markPriceKlines/AXSUSDT/1m/AXSUSDT-1m-2022-06-01.zip",
    "funding-file": "monthly/fundingRate/AXSUSDT/AXSUSDT-fundingRate-2022-06.zip",
}
CAPTURES = ("20220318130953", "20220908123350")


def load(root, name, url, fetch):
    path = root / (name + ".body")
    if fetch:
        with urlopen(url, timeout=20) as response:
            assert response.url == url
            path.write_bytes(response.read())
    return path.read_bytes()


def file_sha(raw):
    return hashlib.sha256(raw).hexdigest()


def get_filters(root, fetch):
    filter_sets, receipt = [], []
    for stamp in CAPTURES:
        url = f"https://web.archive.org/web/{stamp}id_/https://fapi.binance.com/fapi/v1/exchangeInfo"
        raw = load(root, stamp, url, fetch)
        decoded = json.loads(gzip.decompress(raw) if raw.startswith(bytes.fromhex("1f8b")) else raw)
        market, = (x for x in decoded["symbols"] if x["symbol"] == "AXSUSDT")
        assert market["status"] == "TRADING" and market["contractType"] == "PERPETUAL"
        assert "MARKET" in market["orderTypes"]
        filters = {f["filterType"]: f for f in market["filters"]}
        filter_sets.append(filters)
        receipt.append({"url": url, "raw_sha256": file_sha(raw), "server_time_ms": decoded["serverTime"],
                        "filters": filters})
    assert filter_sets[0] == filter_sets[1]
    return filter_sets[0], receipt


def archive(root, label, fetch):
    path = FILES[label]
    url = ISSUER + path
    raw = load(root, label, url, fetch)
    checksum = load(root, label.replace("file", "checksum"), url + ".CHECKSUM", fetch)
    expected, name = checksum.decode().split()
    actual = file_sha(raw)
    assert actual == expected.lower() and name == path.rsplit("/", 1)[1]
    with ZipFile(io.BytesIO(raw)) as zipped:
        assert zipped.testzip() is None
        csvfile, = zipped.namelist()
        records = list(csv.reader(zipped.read(csvfile).decode().splitlines()))
    return records, {"url": url, "sha256": actual}


def audit(case, filters, marks, funding):
    first, last = case["orders"]
    assert [o["direction"] for o in (first, last)] == ["buy", "closebuy"]
    qty, q2 = (Decimal(o["base_quantity"]) for o in (first, last))
    assert qty == q2 == 20
    start, end = (o["modeled_arrival_ms"] for o in (first, last))
    entry, exit_ = (Decimal(o["displayed_cross_price"]) for o in (first, last))
    assert (entry, exit_) == (Decimal("23.86"), Decimal("22.99"))
    assert start < end and case["position_state"]["closed_leg_terminal_quantity"] == "0"
    lot = filters["MARKET_LOT_SIZE"]
    lo, hi, step = map(Decimal, (lot["minQty"], lot["maxQty"], lot["stepSize"]))
    assert lo <= qty <= hi and (qty - lo) % step == 0
    pfilter = filters["PRICE_FILTER"]
    pmin, pmax, tick = map(Decimal, (pfilter["minPrice"], pfilter["maxPrice"], pfilter["tickSize"]))
    for price in (entry, exit_):
        assert pmin <= price <= pmax and (price - pmin) % tick == 0
    mark_map = {int(row[0]): row for row in marks}
    assert len(mark_map) == 1440 and len(marks) == 1440
    marks_at_fills = [mark_map[t - t % 60_000] for t in (start, end)]
    assert all(Decimal(row[3]) * qty >= Decimal(filters["MIN_NOTIONAL"]["notional"]) for row in marks_at_fills)
    funding_times = [int(row[0]) for row in funding[1:]]
    assert funding[0][0] == "calc_time" and funding_times == sorted(set(funding_times))
    assert not any(start <= t <= end for t in funding_times)
    rate = Decimal("0.0004")
    fee_in, fee_out = (p * qty * rate for p in (entry, exit_))
    gross = (exit_ - entry) * qty
    fees = fee_in + fee_out
    net = gross - fees
    assert gross == Decimal(case["gross_usdt"]) and fees == Decimal(case["modeled_commission_usdt"])
    assert net == Decimal(case["net_usdt"])
    starting = Decimal(case["starting_balance_usdt"])
    def drawdown(series):
        peak = starting
        worst = Decimal(0)
        for mark in series:
            peak = max(mark, peak)
            worst = max(worst, peak - mark)
        return worst
    fully_inside = [r for r in marks if start <= int(r[0]) and int(r[6]) + 1 < end]
    close_inside = [r for r in marks if start < int(r[6]) + 1 < end]
    assert [int(r[0]) for r in fully_inside] == list(range(start - start % 60_000 + 60_000, end - end % 60_000, 60_000))
    def equity(series):
        return [starting, starting - fee_in] + [
            starting - fee_in + (Decimal(r[4]) - entry) * qty for r in series
        ] + [starting + net]
    complete = drawdown(equity(fully_inside))
    all_close = drawdown(equity(close_inside))
    assert complete == Decimal(case["marked_drawdown"]["closing_mark_peak_to_trough_usdt"])
    return {
        "modeled_order_arrivals_utc": [datetime.fromtimestamp(t/1000, timezone.utc).isoformat() for t in (start, end)],
        "quantity": str(qty), "entry_ask": str(entry), "exit_bid": str(exit_),
        "gross_usdt": str(gross), "modeled_fees_usdt": str(fees), "funding_usdt": "0",
        "net_usdt": str(net), "complete_mark_candle_count": len(fully_inside),
        "published_mark_drawdown_usdt": str(complete),
        "mark_close_count_during_exposure": len(close_inside),
        "drawdown_including_entry_minutes_close_usdt": str(all_close),
        "scope": "Diagnostics only. Bracketing filters agree, and the funding schedule excludes the modeled holding interval. "
                 "Calculations assume the observed top quote is executable for the modeled size and the regular 4 bp taker fee. "
                 "Actual FMZ clock, submitted orders, account fees and whole portfolio remain unverified."
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    original = args.report.read_bytes()
    case = json.loads(original)["conditional_axs_long_close"]
    filters, captures = get_filters(args.scratch, args.fetch)
    marks, mark_receipt = archive(args.scratch, "mark-file", args.fetch)
    funding, funding_receipt = archive(args.scratch, "funding-file", args.fetch)
    result = audit(case, filters, marks, funding)
    payload = {"strategy_id": 4547, "input_report_sha256": file_sha(original),
               "dated_rules": captures, "mark_receipt": mark_receipt, "funding_receipt": funding_receipt, "audit": result}
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

