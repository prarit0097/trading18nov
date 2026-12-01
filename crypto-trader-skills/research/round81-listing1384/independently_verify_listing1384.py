from __future__ import annotations

import argparse
import csv
from datetime import datetime
from decimal import Decimal
import hashlib
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile


def verify_pair(folder, pair, entry, opening):
    tape = folder / entry["archive_url"].split("/")[-1]
    assert hashlib.sha256(tape.read_bytes()).hexdigest() == entry["sha256"]
    assert (folder / (tape.name + ".CHECKSUM")).read_text().split()[0] == entry["sha256"]
    start = int(datetime.fromisoformat(opening).timestamp() * 1000)
    early = []
    observed_quote = Decimal(0)
    observed_base = Decimal(0)
    total = 0
    with ZipFile(tape) as stream, stream.open(stream.namelist()[0]) as contents:
        for raw in csv.reader(io.TextIOWrapper(contents)):
            total += 1
            offset = int(raw[4]) - start
            if offset < 120_000:
                early.append((offset, int(raw[0]), Decimal(raw[1]), raw[2], raw[3]))
                if offset < 15_000:
                    observed_quote += Decimal(raw[3])
                    observed_base += Decimal(raw[2])
    assert total == entry["rows"]
    for trade, item in zip(early[:2], (entry["first_trade"], entry["second_trade"])):
        assert (trade[0], trade[1], trade[2], trade[3], trade[4]) == (
            item["listing_offset_ms"], item["id"], Decimal(item["price_quote_per_base"]),
            item["base_amount"], item["quote_amount"],
        )
    assert observed_quote == Decimal(entry["observed_first_15s_print_turnover_quote"])
    assert observed_base == Decimal(entry["observed_first_15s_print_turnover_base"])

    contexts = [
        ("first_public_print_clock_mock", early[0]),
        ("second_public_print_clock_alternative", early[1]),
    ]
    for field, anchor in contexts:
        x = entry[field]
        orders = x["unfilled_mock_calls"]
        launch = anchor[0] + 1
        assert x["start_listing_offset_ms"] == launch
        bit = 0
        for div, call in zip((1, 2, 4, 8, 16), orders[:5], strict=True):
            amount = Decimal(200) / (Decimal(div) * anchor[2])
            assert call["side"] == "buy" and call["documented_amount_unit"] == "quote"
            assert call["listing_offset_ms"] == launch and call["fmz_price_argument"] == -1
            assert call["last_print"]["id"] == anchor[1]
            assert call["documented_integer_truncation"] == int(amount)
            assert math.isclose(float(amount), call["raw_fmz_amount"], rel_tol=5e-15)
            bit += int(amount)
        assert x["sum_truncated_quote_requests"] == bit
        first_exit_poll = None
        cursor = 0
        for stamp in range(launch + 15_000, 120_001, 30):
            while cursor < len(early) and early[cursor][0] < stamp:
                cursor += 1
            if cursor and early[cursor - 1][2] > anchor[2]:
                first_exit_poll = (stamp, early[cursor - 1])
                break
        if first_exit_poll is None:
            assert len(orders) == 5 and not x["returned_with_unchecked_empty_order_status"]
            continue
        stamp, observed = first_exit_poll
        assert len(orders) == 6 and x["returned_with_unchecked_empty_order_status"]
        close = orders[-1]
        assert close["side"] == "sell" and close["documented_amount_unit"] == "base"
        assert close["listing_offset_ms"] == stamp and close["fmz_price_argument"] == -1
        assert close["last_print"]["id"] == observed[1]
        assert close["documented_integer_truncation"] == int(Decimal(200) / (3 * anchor[2]))
        assert math.isclose(close["raw_fmz_amount"], float(Decimal(200) / (3 * anchor[2])), rel_tol=5e-15)
        assert observed[0] < stamp
    return 2


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    folder = p.parse_args().folder
    report = json.loads((folder / "fmz-native-round81-1384-binance-listing.json").read_text("utf8"))
    assert report["strategy_id"] == 1384 and report["results"] == []
    count = 0
    for _, group in report["public_opening_prints"].items():
        for pair, e in group["pairs"].items():
            count += verify_pair(folder, pair, e, group["listing_utc"])
    assert count == 12
    print("Independently verified all 12 exact source-clock diagnostics using a forward cursor and Decimal sizing.")
