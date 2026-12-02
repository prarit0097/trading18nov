"""Check public post-listing spot rules and signed opening trades for strategy 1384."""

import csv
import gzip
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

MARKETS = ("DARUSDT", "DARBUSD", "DARBNB", "DARBTC")
DATES = ("20211121030201", "20220102134838")
LISTED_MS = int(datetime(2021, 11, 4, 8, tzinfo=timezone.utc).timestamp() * 1000)
RATE = D("0.001")


def get_receipts(root):
    raw = json.loads((root / "issuer-dar-receipts.json").read_bytes())
    assert [r["capture"] for r in raw] == list(DATES)
    receipts = []
    for row in raw:
        body = (root / (row["capture"] + ".body")).read_bytes()
        assert len(body) == row["bytes"] and sha256(body).hexdigest() == row["sha256"]
        parsed = json.loads(gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body)
        assert parsed["serverTime"] == row["serverTime"]
        captured_ms = int(datetime.strptime(row["capture"], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).timestamp() * 1000)
        assert abs(captured_ms - parsed["serverTime"]) < 60_000 and LISTED_MS < parsed["serverTime"]
        markets = {m["symbol"]: m for m in parsed["symbols"] if m["symbol"] in MARKETS}
        assert markets == row["markets"] and set(markets) == set(MARKETS)
        receipts.append(dict((k, v) for k, v in row.items() if k != "markets") | {
            "markets": {
                symbol: {
                    "status": market["status"],
                    "quote_order_qty_market_allowed": market["quoteOrderQtyMarketAllowed"],
                    "filters": {
                        f["filterType"]: {k: v for k, v in f.items() if k != "filterType"}
                        for f in market["filters"]
                        if f["filterType"] in ("PRICE_FILTER", "LOT_SIZE", "MARKET_LOT_SIZE", "MIN_NOTIONAL")
                    },
                }
                for symbol, market in markets.items()
            },
        })
    return receipts


def check_opening(tape, rules):
    digest = sha256(tape.read_bytes()).hexdigest()
    assert digest == tape.with_name(tape.name + ".CHECKSUM").read_text().split()[0]
    ticks = [D(r["markets"]["DARUSDT"]["filters"]["PRICE_FILTER"]["tickSize"]) for r in rules]
    steps = [D(r["markets"]["DARUSDT"]["filters"]["LOT_SIZE"]["stepSize"]) for r in rules]
    seen = invalid = 0
    with ZipFile(tape) as z:
        with TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8") as t:
            for rec in csv.reader(t):
                if rec[0] == "id":
                    continue
                ts, price, qty = int(rec[4]), D(rec[1]), D(rec[2])
                if ts > LISTED_MS + 120_000:
                    break
                assert ts >= LISTED_MS
                seen += 1
                invalid += int(any(price % tick for tick in ticks) or any(qty % step for step in steps))
    assert seen > 0 and invalid == 0
    return {"archive_sha256": digest, "prints_in_first_120_seconds": seen, "off_grid": invalid}


def main(root, tape, earlier, target):
    receipts = get_receipts(root)
    for item in receipts:
        assert all(m["status"] == "TRADING" and m["quote_order_qty_market_allowed"] for m in item["markets"].values())
    first, later = [r["markets"]["DARUSDT"]["filters"] for r in receipts]
    assert first["LOT_SIZE"] == later["LOT_SIZE"] and first["PRICE_FILTER"] == later["PRICE_FILTER"]
    assert D(first["LOT_SIZE"]["stepSize"]) == 1
    prior = json.loads(earlier.read_bytes())
    prices = prior["darusdt_aggregate_quantity_diagnostic"]["clocks"]
    fee_sensitivity = {}
    for label, clock in prices.items():
        units = D(clock["base_to_match_full_sell_ignoring_fees"])
        fee_sensitivity[label] = {
            "published_sell_request_dar": str(units),
            "required_run_inventory_if_fee_is_zero_dar": str(units),
            "inventory_if_equal_gross_fill_and_hypothetical_10bp_base_buy_fee_dar": str(units * (1 - RATE)),
            "minimum_integer_gross_inventory_if_buy_fee_is_10bp_of_base_dar": str((units / (1 - RATE)).__ceil__()),
        }
    result = {
        "strategy_id": 1384,
        "sources": {
            "issuer_listing": "https://www.binance.com/en/support/announcement/detail/28c68286fe9340cd97740774b4e13af9",
            "issuer_filters": "https://developers.binance.com/docs/binance-spot-api-docs/filters",
            "listing_archive": "https://data.binance.vision/data/spot/daily/trades/DARUSDT/DARUSDT-trades-2021-11-04.zip",
            "round110_receipt_sha256": sha256(earlier.read_bytes()).hexdigest(),
        },
        "coverage": [1384, "Pending · Dated DAR spot rules and opening print grid verified",
            "November 21 and January 2 issuer captures allow quote-sized market orders for all four DAR pairs. DARUSDT opening prints match the documented price and base grids. The captures postdate listing. Fee asset, opening book, accepted inventory and attributable terminal sale remain unverified."],
        "results": [],
        "archives": receipts,
        "opening_trade_grid": check_opening(tape, receipts),
        "fee_currency_sensitivity_without_prior_inventory": fee_sensitivity,
        "qualification_boundary": "The fee is hypothetical. Post-listing rules cannot prove the original first-minute rules, accepted quantities, actual fee asset or user ownership of an aggregate. Fractional alternatives and inventory from another order cannot be assumed.",
    }
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(result["opening_trade_grid"], result["fee_currency_sensitivity_without_prior_inventory"])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
