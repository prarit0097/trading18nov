from __future__ import annotations

from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from html import unescape
from pathlib import Path
import json
import re


STRATEGY = "https://www.fmz.com/strategy/157366"
PINNED = "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/RSI%E7%BB%9F%E8%AE%A1%E5%A5%97%E5%88%A9%E7%AD%96%E7%95%A5.md"
CAPTURES = {
    "fmz-20190818.html": (
        f"https://web.archive.org/web/20190818120632id_/{STRATEGY}",
        "a66c2fb7612ca0023c93666c58728afed3abf33e6ac1bc8034a544da7989a534",
    ),
    "coinex-ticker-all-20210415.json": (
        "https://web.archive.org/web/20210415035956id_/https://api.coinex.com/v1/market/ticker/all",
        "bc432a914d670138cb047185308518871df2138edb924c764eef3cf8449b5cad",
    ),
    "coinex-market-info-20221228.json": (
        "https://web.archive.org/web/20221228063520id_/https://api.coinex.com/v1/market/info",
        "f415f55f8faad2ad36d449dd6d0d13416dd6a6ceda16cb352b5c7505373b3486",
    ),
}
SOURCE_HASH = "6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f"


def decoded_capture(folder, name):
    return (folder / name).read_bytes().decode("utf8")


def archived_code(html):
    pre, = re.findall(r"<pre\b[^>]*>(.*?)</pre>", html, re.DOTALL)
    return unescape(pre).strip()


def js_decimal_dict(code, name):
    items, = re.findall(rf"var {name}=\{{([^}}]+)\}};", code)
    return {
        key: Decimal(value)
        for key, value in (entry.split(":") for entry in items.split(","))
    }


def main():
    parser = ArgumentParser()
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    folder = args.folder
    receipts = {}
    for name, (url, expected) in CAPTURES.items():
        data = (folder / name).read_bytes()
        assert sha256(data).hexdigest() == expected, name
        receipts[name] = {"url": url, "sha256": expected, "bytes": len(data)}
    pinned = args.source.read_bytes()
    assert sha256(pinned).hexdigest() == SOURCE_HASH
    source_text = pinned.decode("utf8").replace("\r\n", "\n")
    code = re.search(r"``` javascript\n(.*?)```", source_text, re.DOTALL).group(1).strip()
    published = decoded_capture(folder, "fmz-20190818.html").replace("\r\n", "\n")
    assert archived_code(published) == code
    assert published.count("https://www.pcclean.io/8cut") == 2
    minimum = js_decimal_dict(code, "minest_buy")
    assert minimum == js_decimal_dict(code, "minest_sell")
    assert code.count("processor.retryBuy(exc_obj,last,position_unit)") == 2
    assert code.count("processor.retrySell(exc_obj, last, fixedAmount)") == 2
    assert code.count("processor.retrySell(exc_obj, -1, fixedAmount-sellOrder.DealAmount)") == 2
    source_fee = Decimal(re.search(r"var sxf=([^;]+);", code).group(1))
    ticker_response = json.loads(decoded_capture(folder, "coinex-ticker-all-20210415.json"))
    info_response = json.loads(decoded_capture(folder, "coinex-market-info-20221228.json"))
    assert ticker_response["code"] == info_response["code"] == 0
    snapshot = ticker_response["data"]
    date_ms = snapshot["date"]
    assert date_ms == 1618459196640
    symbols = snapshot["ticker"]
    instruments = info_response["data"]
    april, december = {}, {}
    for source_key, source_min in minimum.items():
        market = source_key.replace("_", "")
        ticker = symbols.get(market)
        if ticker:
            bid, ask, last = (Decimal(ticker[key]) for key in ("buy", "sell", "last"))
            bid_size, ask_size, vol = (
                Decimal(ticker[key]) for key in ("buy_amount", "sell_amount", "vol")
            )
            assert ask > bid > 0 and min(bid_size, ask_size, vol) > 0
            april[market] = {
                "issuer_ticker": ticker,
                "spread_bch": ask - bid,
                "last_strictly_inside_spread": bid < last < ask,
                "initial_limit_buy_price_bch": last,
                "initial_limit_sell_price_bch": last,
                "buy_price_reaches_ask": last >= ask,
                "sell_price_reaches_bid": last <= bid,
            }
        rule = instruments.get(market)
        if rule:
            base, quote = source_key.split("_")
            assert rule["trading_name"] == base and rule["pricing_name"] == quote
            decimal_places = {
                "quantity": rule["trading_decimal"],
                "price": rule["pricing_decimal"],
            }
            venue_min = Decimal(rule["min_amount"])
            december[market] = {
                "issuer_market_rule": rule,
                "source_minimum_base_quantity": source_min,
                "source_trigger_strictly_above_minimum": True,
                "source_threshold_divided_by_venue_minimum": source_min / venue_min,
                "can_pass_source_minimum_and_miss_venue_minimum": source_min < venue_min,
                "source_fee_rate": source_fee,
                "issuer_maker_rate_over_source": Decimal(rule["maker_fee_rate"]) / source_fee,
                "issuer_taker_rate_over_source": Decimal(rule["taker_fee_rate"]) / source_fee,
                "decimal_places_match_source": decimal_places == {"quantity": 8, "price": 8},
            }
    assert set(april) == set("CETBCH DASHBCH EOSBCH ETHBCH LTCBCH XRPBCH".split())
    assert all(r["last_strictly_inside_spread"] for r in april.values())
    assert set(december) == set("CETBCH ETHBCH LTCBCH XRPBCH".split())
    assert {m for m, r in december.items() if r["can_pass_source_minimum_and_miss_venue_minimum"]} == {"CETBCH", "XRPBCH"}
    assert "BTCBCH" not in symbols and "BTCBCH" not in instruments
    assert instruments["BCHBTC"]["trading_name"] == "BCH" and instruments["BCHBTC"]["pricing_name"] == "BTC"
    report = {
        "strategy_id": 831,
        "coverage": [[831, "Pending · archived CoinEx quotes show six passive limit prices and venue rule mismatches",
            "A native April 2021 all-market response shows positive bid/ask sizes on all six matched BCH pairs and a last trade inside every spread. The source's initial limit buys and sells would not cross that observed book. A December 2022 venue rules capture shows CET and XRP order minima above source thresholds, and listed fees four to six times the source assumption. The 2019 FMZ archive matches the pinned executable. Original settings, candle warmup, subsequent books, actual order and fee receipts remain absent."]],
        "results": [],
        "original_source": {
            "public_fmz": STRATEGY,
            "pinned_source": PINNED,
            "pinned_markdown_sha256": SOURCE_HASH,
            "normalized_published_executable_sha256": sha256(code.encode()).hexdigest(),
            "executable_lines": len(code.splitlines()),
            "2019_08_18_archive_matches_pinned_code": True,
            "parameter_guide_link_in_archive": "https://www.pcclean.io/8cut",
            "initial_order_price": "The first two buy call sites and both first sell call sites pass the sampled ticker Last as limit price. A separate market sell may follow an incomplete limit exit.",
        },
        "market_schema": "https://docs.coinex.com/api/v1/spot/#acquire-all-market-statistics",
        "public_capture_receipts": receipts,
        "april_2021_native_snapshot": {
            "endpoint_server_time_utc": datetime.fromtimestamp(date_ms / 1000, timezone.utc).isoformat(),
            "matched_source_market_count": len(april),
            "snapshot_total_market_count": len(symbols),
            "matched_source_markets": april,
            "btcbch_absent": "BTCBCH" not in symbols,
            "opposite_bchbtc_issuer_ticker": symbols["BCHBTC"],
            "chronology_boundary": "One server-stamped response contains all markets, without independent instrument book-event timestamps. The passive-limit comparison conditions on that price and book and accepts no signals, execution or later exits. The observed bid/ask sizes are top level only.",
        },
        "december_2022_native_market_rules": {
            "archive_capture_utc": "2022-12-28T06:35:20Z",
            "matched_source_markets": december,
            "btcbch_absent": "BTCBCH" not in instruments,
            "opposite_bchbtc_issuer_rule": instruments["BCHBTC"],
            "scope": "Venue rule rates are listed market rates. The user account tier, actual fees, venue rules on the April 2021 quote date and the 2019 author run remain unverified.",
        },
        "missing_requirements": "A configured pair and timeframe with causal warmup candles, continuous quotes and actual matched opening, exit and fee evidence. BTCBCH historical availability on the author date is still unresolved.",
    }
    payload = json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n"
    output = folder / "fmz-native-round110-831-archived-native-quotes-and-rules.json"
    output.write_bytes(payload.encode())
    print(output.name, sha256(payload.encode()).hexdigest())


if __name__ == "__main__":
    main()

