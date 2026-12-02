from decimal import Decimal, ROUND_DOWN
import json

from verify_archive import (END, HOUR, MS, PRIOR, ROLES, ROOT, SCHEMA, START,
                            dated_high_low, sha, utc, verified_receipts)


def read_decimal(receipt, start, end):
    assert receipt["status"] == 200
    raw = json.loads((ROOT / receipt["file"]).read_bytes(), parse_float=Decimal)
    assert raw["schema"] == SCHEMA
    assert raw["detail"]["eid"] == "Futures_OKX"
    assert raw["detail"]["symbol"] == receipt["symbol"]
    assert [row[0] for row in raw["data"]] == list(range(start, end + HOUR, HOUR))
    rows = {row[0] * MS: row[1:5] for row in raw["data"][:-1]}
    assert all(0 < low <= min(open_, close) <= max(open_, close) <= high for open_, high, low, close in rows.values())
    return rows, raw["detail"]


def compare(prices, trade_rows, step):
    highs_match = lows_match = both_match = disjoint = 0
    max_absolute_high_error = max_absolute_low_error = Decimal(0)
    for time, (actual_high, actual_low) in trade_rows.items():
        _, high, low, _ = prices[time]
        high, low = Decimal(high), Decimal(low)
        expected_high = actual_high.quantize(step, rounding=ROUND_DOWN)
        expected_low = actual_low.quantize(step, rounding=ROUND_DOWN)
        highs_match += high == expected_high
        lows_match += low == expected_low
        both_match += high == expected_high and low == expected_low
        disjoint += low > actual_high or high < actual_low
        max_absolute_high_error = max(max_absolute_high_error, abs(high - actual_high))
        max_absolute_low_error = max(max_absolute_low_error, abs(low - actual_low))
    return {"matching_truncated_high": highs_match, "matching_truncated_low": lows_match,
            "matching_truncated_high_and_low": both_match, "disjoint": disjoint,
            "max_absolute_high_error": str(max_absolute_high_error),
            "max_absolute_low_error": str(max_absolute_low_error)}


def main():
    precision = ROOT / "archive-precision-probe.json"
    receipts = verified_receipts(precision)
    previous = json.loads(PRIOR.read_bytes())
    results = {}
    for asset in ("BTC", "ETH"):
        exacts = [f"{asset}-USD-{expiry}" for expiry in ROLES.values()]
        trade_rows = {symbol: dated_high_low(symbol, previous["exact_venues"][symbol]["tape"])
                      for symbol in exacts}
        step = Decimal("0.1") if asset == "BTC" else Decimal("0.01")
        for role, exact in zip(ROLES, exacts):
            rolling = f"{asset}_USD.{role}"
            full, metadata = read_decimal(receipts["fmz-raw-warmup", rolling], START, END)
            full_false, metadata_false = read_decimal(receipts["fmz-false-warmup", rolling], START, END)
            assert full == full_false and metadata == metadata_false
            overlap, metadata_overlap = read_decimal(receipts["fmz-raw-overlap", rolling], END, END + 24 * HOUR)
            overlap_false, metadata_overlap_false = read_decimal(receipts["fmz-false-overlap", rolling], END, END + 24 * HOUR)
            assert overlap == overlap_false and metadata == metadata_overlap == metadata_overlap_false
            assert len(full) == 51 and len(overlap) == 24
            scores = {symbol: compare(overlap, dated_rows, step) for symbol, dated_rows in trade_rows.items()}
            results[rolling] = {
                "target_dated_contract": exact,
                "response_metadata_alias": metadata["alias"],
                "precision_used_for_comparison": str(step),
                "warmup_hour_count": len(full),
                "warmup_first_open_utc": utc(next(iter(full))),
                "warmup_last_open_utc": utc(next(reversed(full))),
                "raw_fmz_first_overlap_high_and_low": [str(i) for i in overlap[END * MS][1:3]],
                "dated_first_overlap_high_and_low": [str(i) for i in trade_rows[exact][END * MS]],
                "dated_24_hour_comparisons": scores,
            }
            print(rolling, scores, flush=True)
    output = ROOT / "fmz-raw-decimal-overlap.json"
    report = {"source_receipt_sha256": sha(precision), "overlap_open_utc": utc(END * MS),
              "overlap_hours": 24, "methods": ["Compare independent dated trade extrema by exchange time.",
                "The two raw variants were checked to produce identical row values and metadata.",
                "The trade highs and lows were truncated down to the decimal precision FMZ returned."],
              "rolling_symbols": results}
    output.write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(output.name, sha(output))


if __name__ == "__main__":
    main()

