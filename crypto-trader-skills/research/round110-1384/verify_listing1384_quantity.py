from __future__ import annotations

from collections import defaultdict
from csv import reader
from decimal import Decimal
from hashlib import sha256
from io import TextIOWrapper
import re
import json
from pathlib import Path
from zipfile import ZipFile

SCRATCH = Path(__file__).resolve().parent
BASE = SCRATCH.parents[1] / "round81" / "listing1384"
REFERENCE = BASE / "fmz-native-round81-1384-binance-listing.json"
CATALOGUE = "https://api.tardis.dev/v1/exchanges/binance"
TARDIS = "https://api.tardis.dev/v1/data-feeds/binance?from=2021-11-04&offset=480&filters=%5B%7B%22channel%22%3A%22depth%22%2C%22symbols%22%3A%5B%22darusdt%22%5D%7D%5D"
ARCHIVE = "https://data.binance.vision/data/spot/daily/aggTrades/DARUSDT/"


def checksum(path):
    expected, name = path.with_name(path.name + ".CHECKSUM").read_text().split()
    assert name == path.name and sha256(path.read_bytes()).hexdigest() == expected
    return expected


def stream_rows(path):
    with ZipFile(path) as zipped:
        assert len(zipped.namelist()) == 1
        with zipped.open(zipped.namelist()[0]) as source:
            yield from reader(TextIOWrapper(source, encoding="ascii"))


def row(id_, price, qty, notional, ts, is_buyer_maker, _):
    return int(id_), Decimal(price), Decimal(qty), Decimal(notional), int(ts), is_buyer_maker == "True"


def exact_bins(raw_zip, agg_zip, cutoff_ms):
    raw_iterator = (row(*r) for r in stream_rows(raw_zip))
    next_trade = next(raw_iterator)
    opening = next_trade[4]
    windows = defaultdict(list)
    row_count = print_count = 0
    next_agg, next_raw = 0, 0
    for aid, px, qty, first, last, ts, maker, _ in stream_rows(agg_zip):
        aid, first, last, ts = map(int, (aid, first, last, ts))
        if ts > opening + cutoff_ms:
            break
        px, qty = Decimal(px), Decimal(qty)
        assert aid == next_agg and first == next_raw <= last
        summed = Decimal(0)
        while next_trade[0] <= last:
            tid, price, size, amount, timestamp, is_maker = next_trade
            assert next_raw == tid and (ts, px, maker == "True") == (timestamp, price, is_maker)
            assert px * size == amount
            summed += size
            next_raw += 1
            next_trade = next(raw_iterator)
        assert next_trade[0] == last + 1 and summed == qty
        windows[maker == "True"].append((ts - opening, aid, first, last, px, qty))
        print_count += last - first + 1
        row_count += 1
        next_agg += 1
    assert next_trade[4] > opening + cutoff_ms
    return windows, row_count, print_count


def quote_cost(rows, sell_qty, reverse):
    current = Decimal(sell_qty)
    quote = Decimal(0)
    for _, _, _, _, px, qty in sorted(rows, key=lambda r: r[-2], reverse=reverse):
        offered = min(current, qty)
        quote += px * offered
        current -= offered
        if not current:
            return quote
    return None


def source_completion_witness():
    source = (BASE / "1384.md").read_text(encoding="utf8")
    code = re.search(r"``` python\n(.*?)```", source, re.S).group(1)
    assert sha256(code.encode()).hexdigest() == "28f948c182d18f238e54ac794af7e6131a0a5f5157b03553dacae3f1335daa8a"
    fills = iter(((400, Decimal("4")), (179, Decimal("4.5")), (0, Decimal(0)),
                  (0, Decimal(0)), (0, Decimal(0))))

    class Mock:
        def __init__(self):
            self.base = 0
            self.calls = []
            self.now = 0

        def GetAccount(self):
            return {"Stocks": 0}

        def GetCurrency(self):
            return "DAR_USDT"

        def GetTicker(self):
            return {"Last": 0.115 if not self.now else 7.0}

        def SetPrecision(self, *spec):
            assert spec == (1, 0)

        def Buy(self, price, amount):
            size, fill_price = next(fills)
            assert price == -1 and size * fill_price <= int(amount)
            self.base += size
            self.calls.append({"side": "buy", "quote_request": int(amount),
                               "mock_base_fill": size, "mock_spend_quote": size * fill_price})
            return "mock" if size else None

        def Sell(self, price, amount):
            assert price == -1 and self.base == int(amount) and self.now == 15_000
            self.base -= int(amount)
            self.calls.append({"side": "sell", "base_request": int(amount),
                               "mock_base_fill": int(amount)})
            return "mock"

        def sleep(self, increment):
            self.now += increment
            assert self.now == 15_000

    mock = Mock()
    env = {"exchange": mock, "Sleep": mock.sleep, "Log": lambda *args: None, "XX": 200}
    exec(compile(code, "<pinned FMZ strategy>", "exec"), env)
    env["main"]()
    assert len(mock.calls) == 6 and mock.base == 0
    return {
        "assumption": "Pure response fixture for documented XX=200 and the DARUSDT second-print opening ticker. The two accepted buys fill partially, the next three return null, the base fee is zero, and the full sell returns normally. This fixture verifies that published code can end flat for selected adapter responses. It establishes no market fill, timestamp, fee or P&L.",
        "calls": mock.calls,
        "end_base": mock.base,
    }


def main():
    prior = json.loads(REFERENCE.read_text())
    report = {
        "strategy_id": 1384,
        "coverage": [[1384, "Pending · Binance aggregate fills and original close quantity checked",
                      "The signed DARUSDT aggregate record matches the raw opening prints. It supplies side and same-price taker fill groupings. Tight quantity bounds under the published default differ by opening clock and market. Depth catalogue lists all DAR pairs from the listing date, but the opening-minute raw depth request requires authorization. Original configuration, order IDs, accepted amounts, fees and stop-out remain unverified."]],
        "results": [],
        "sources": {
            "author": "https://www.fmz.com/strategy/324178",
            "binance_market_schema": "https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints",
            "binance_amount_units": "https://www.fmz.com/syntax-guide/exchanges/cex/binance",
            "tardis_symbol_metadata": CATALOGUE,
            "tardis_depth_request": TARDIS,
            "tardis_access_policy": "https://docs.tardis.dev/api/http-api-reference",
        },
        "public_depth": {
            "metadata": json.loads((SCRATCH / "tardis-spot-listing-metadata.json").read_text(encoding="utf-8-sig")),
            "unauthenticated_listing_depth_http_status": 401,
            "listing_depth_response": json.loads((SCRATCH / "tardis-darusdt-depth-401.json").read_text()),
            "later_free_control": {"time_utc": "2021-12-01T00:00:00Z", "http_status": 200, "wire_bytes": 41113},
            "scope": "Provider catalogue advertises all six symbols with incremental L2 and snapshots from their listing dates; this is date-level catalogue evidence. No 4 November opening depth records were obtained."
        },
        "default": {
            "source_sha256": sha256((BASE / "1384.md").read_bytes()).hexdigest(),
            "parameter": "XX=200 publisher default",
            "buy_request": "floor(XX / Last / (1,2,4,8,16)) in quote currency",
            "sell_request": "floor(XX / Last / 3) in base currency",
            "completion": "With initially zero base and a single fully filled sell whose fee is not debited from base, net base bought must equal the sell quantity. Purchase rejections/partial fills and changing VWAP make exact equality logically possible. A normal Sell return, including null, exits the routine; an exception allows repeated sell calls."
        },
        "daily_print_limits_for_round81_clocks": {},
    }
    assert report["default"]["source_sha256"] == prior["source_audit"]["document_sha256"]
    for listing in prior["public_opening_prints"].values():
        for symbol, evidence in listing["pairs"].items():
            filename = evidence["archive_url"].rsplit("/", 1)[1]
            raw_zip = BASE / filename
            assert checksum(raw_zip) == evidence["sha256"]
            taker_buy = taker_sell = Decimal(0)
            for r in stream_rows(raw_zip):
                if r[5] == "False":
                    taker_buy += Decimal(r[3])
                else:
                    assert r[5] == "True"
                    taker_sell += Decimal(r[2])
            clocks = {}
            for key in ("first_public_print_clock_mock", "second_public_print_clock_alternative"):
                config = evidence[key]
                orders = config["unfilled_mock_calls"]
                quote = [o["documented_integer_truncation"] for o in orders if o["side"] == "buy"]
                base = next((o["documented_integer_truncation"] for o in orders if o["side"] == "sell"), None)
                clocks[key] = {
                    "first_poll_offset_ms": config["start_listing_offset_ms"],
                    "first_print_bridge_sell_call_ms": next((o["listing_offset_ms"] for o in orders if o["side"] == "sell"), None),
                    "quote_buy_arguments": quote,
                    "base_sell_argument": base,
                    "even_smallest_full_budget_exceeds_daily_taker_buy_quote": min(quote) > taker_buy,
                    "sell_argument_exceeds_daily_taker_sell_base": None if base is None else base > taker_sell,
                }
            report["daily_print_limits_for_round81_clocks"][symbol] = {
                "raw_signed_archive_sha256": evidence["sha256"],
                "daily_aggressive_buy_quote": taker_buy,
                "daily_aggressive_sell_base": taker_sell,
                "clocks": clocks,
            }
    agg_zip = SCRATCH / "DARUSDT-aggTrades-2021-11-04.zip"
    raw_zip = BASE / "DARUSDT-trades-2021-11-04.zip"
    agg_hash = checksum(agg_zip)
    by_side, agg_rows, raw_rows = exact_bins(raw_zip, agg_zip, 120_000)
    stable = report["daily_print_limits_for_round81_clocks"]["DARUSDT"]["clocks"]
    diagnostic = {
        "aggregate_archive": ARCHIVE + agg_zip.name,
        "aggregate_archive_checksum": ARCHIVE + agg_zip.name + ".CHECKSUM",
        "aggregate_archive_sha256": agg_hash,
        "aggregates_at_or_before_listing_plus_120s": agg_rows,
        "raw_prints_covered": raw_rows,
        "bounds_assumptions": (
            "Round81 first or second printed ticker, with unchanged publisher default XX. "
            "For a generous bounded witness overlay, permit any public aggressive buy prints "
            "from that poll through 15 seconds after it, and any aggressive sell prints from "
            "that boundary through the original +120-second horizon. Min/max spend for the exact "
            "one-sell inventory are computed across eligible buys, allowing divisible fills and "
            "ignoring chronology within each leg, account fees, precision beyond the FMZ integer "
            "arguments, competition and liquidity. Exact single aggregate equals one taker "
            "order's same-price group per Binance; the total parent order and ownership are unknown."
        ),
        "clocks": {},
    }
    for label, config in stable.items():
        start, sell = config["first_poll_offset_ms"], config["base_sell_argument"]
        buy_rows = [r for r in by_side[False] if start <= r[0] < start + 15_000]
        sell_rows = [r for r in by_side[True] if start + 15_000 <= r[0]]
        center = next(r[0] for r in sell_rows)
        exact_sale = [r for r in sell_rows if r[-1] == sell]
        all_buy_spend = sum(config["quote_buy_arguments"])
        min_cost = quote_cost(buy_rows, sell, False)
        max_cost = quote_cost(buy_rows, sell, True)
        diagnostic["clocks"][label] = {
            "buy_window_start_offset_ms": start,
            "sell_window_start_offset_ms": start + 15_000,
            "first_eligible_sell_print_offset_ms": center,
            "base_to_match_full_sell_ignoring_fees": sell,
            "all_five_buy_request_sum_quote": all_buy_spend,
            "exact_close_vwap_if_all_five_quote_amounts_spent_no_base_fee": Decimal(all_buy_spend) / sell,
            "lowest_witness_quote_for_sell_quantity": min_cost,
            "highest_witness_quote_for_sell_quantity": max_cost,
            "all_five_spend_within_relaxed_quote_bounds": min_cost <= all_buy_spend <= max_cost,
            "aggressive_sell_aggregate_groups_exactly_equal_to_request": len(exact_sale),
            "first_exact_sell_aggregate_matches": [
                {"offset_ms": t, "aggregate_id": aid, "first_trade_id": lo,
                 "last_trade_id": hi, "price": px, "base": qty,
                 "later_than_print_bridge_sell_by_ms": t - config["first_print_bridge_sell_call_ms"],
                 "total_all_seller_taker_base_at_same_ms_including_other_price_groups":
                     sum(r[-1] for r in sell_rows if r[0] == t)}
                for t, aid, lo, hi, px, qty in exact_sale[:3]
            ],
        }
    report["darusdt_aggregate_quantity_diagnostic"] = diagnostic
    report["source_completion_response_fixture"] = source_completion_witness()
    output = SCRATCH / "fmz-native-round110-1384-quantity-witness.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf8")
    print(json.dumps(diagnostic, indent=2, default=str))
    for sym, checks in report["daily_print_limits_for_round81_clocks"].items():
        print(sym, checks["daily_aggressive_buy_quote"], checks["daily_aggressive_sell_base"], [
            (x["even_smallest_full_budget_exceeds_daily_taker_buy_quote"], x["sell_argument_exceeds_daily_taker_sell_base"])
            for x in checks["clocks"].values()
        ])


if __name__ == "__main__":
    main()
