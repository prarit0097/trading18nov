from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
import gzip
import json
import re

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
BASKET = "IOST TRX XLM QTUM DASH ADA BNB XMR ZEC ATOM IOTA NEO ONT XRP BAT VET EOS ETC LTC BTC ETH".split()
SYMBOLS = [asset + "USDT" for asset in BASKET]

SOURCES = {
    "apr_api": ("exchange_www_20200426.json", "https://web.archive.org/web/20200426234916id_/https://www.binance.com/fapi/v1/exchangeInfo", "21c032ec9c0d6d48e8dcdbc89cea99bfedf6f0aa1f46e2e324adcf20d796a42b"),
    "may_ui": ("basic_btc_20200526224956.html", "https://web.archive.org/web/20200526224956id_/https://www.binance.com/en/futures/BTCUSDT", "93b98c13094eaf6a0195012fcbdd11ed922e7f1e4bfd1dabdbb618d0db76e771"),
    "may_31_ui": ("en_btc_index_20200531141147.html", "https://web.archive.org/web/20200531141147id_/https://www.binance.com/en/futures", "cf6c5f6b97b2d79d9c5c5af72a255f3b1286bbd8c713f93fb1eb9d032baea18f"),
    "jun_08_ui": ("locale_id_20200608065653.html", "https://web.archive.org/web/20200608065653id_/https://www.binance.com/id/futures/BTCUSDT", "b5bde1742f21d4027820065d89ec94b014153190374688aa4d307a01c2d7b90c"),
    "jun_13_ui": ("basic_btc_20200613014217.html", "https://web.archive.org/web/20200613014217id_/https://www.binance.com/en/futures/BTCUSDT", "83c8be3e522d70a4dfbccb6c3117e9d2b4ae18c30b5ff09bdf64e8ececc668f1"),
    "jul_api": ("alt_fapi_20200719064111.json", "https://web.archive.org/web/20200719064111id_/https://www.binance.com/fapi/v1/exchangeInfo", "034bb546f0acff858400bd3ffd3595ee55a333945d86e643a01220464e961ddd"),
    "jan_api": ("exchange_fapi_20210104.json", "https://web.archive.org/web/20210104195101id_/https://fapi.binance.com/fapi/v1/exchangeInfo", "0c3613accfe9acf01cb6fb0523835ee52dea17f1a7df9de84e6a1fe39e27dfd2"),
    "may_docs": ("archived_api_may.html", "https://web.archive.org/web/20200510231243id_/https://binance-docs.github.io/apidocs/futures/en/", "e097e5aba2899a30b842988ccaa03a6e3d28c38a57fb22483914ef625859ae65"),
    "jun_docs": ("archived_api_june.html", "https://web.archive.org/web/20200613014232id_/https://binance-docs.github.io/apidocs/futures/en/", "958d63cc7cc897aee142a8a40df19a904cb1a2709c72bb31b25270110b7d5832"),
    "fee": ("fee_old_20201031141142.html", "https://web.archive.org/web/20201031141142id_/https://www.binance.com/en/support/articles/360037673592", "6e037dc54f6125ceef3650ea205b81f5e4fdd5ee4430fd58f0d1f1877ea4c69d"),
}

def body_for(key):
    filename, url, expected = SOURCES[key]
    raw = (ROOT / filename).read_bytes()
    assert sha256(raw).hexdigest() == expected, filename
    body = gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw
    receipt = {"url": url, "sha256": expected, "bytes": len(raw)}
    if body is not raw:
        receipt.update(expanded_sha256=sha256(body).hexdigest(), expanded_bytes=len(body))
    return body, receipt

def unpack(key):
    body, receipt = body_for(key)
    if key.endswith("_ui"):
        marker = re.search(rb'"(?:tickSizeFilter|exchangeInfos|productMap)"\s*:\s*(?={)', body)
        symbols, _ = json.JSONDecoder().raw_decode(body[marker.end():].decode())
    else:
        parsed = json.load(StringIO(body.decode()))
        server_clock = parsed["serverTime"]
        receipt["server_time_utc"] = datetime.fromtimestamp(server_clock / 1000, timezone.utc).isoformat()
        symbols = {row["symbol"]: row for row in parsed["symbols"]}
    assert set(SYMBOLS) <= symbols.keys()
    return {
        symbol: {row["filterType"]: row for row in symbols[symbol]["filters"]}
        for symbol in SYMBOLS
    }, receipt

def quantities(filters):
    return {
        "min_price": filters["PRICE_FILTER"]["minPrice"],
        "tick": filters["PRICE_FILTER"]["tickSize"],
        "limit_min_qty": filters["LOT_SIZE"]["minQty"],
        "limit_qty_step": filters["LOT_SIZE"]["stepSize"],
        "limit_max_qty": filters["LOT_SIZE"]["maxQty"],
        "market_min_qty": filters["MARKET_LOT_SIZE"]["minQty"],
        "market_qty_step": filters["MARKET_LOT_SIZE"]["stepSize"],
    }

def docs_fields(key):
    body, receipt = body_for(key)
    soup = BeautifulSoup(body, "html.parser")
    order_heading = soup.select_one("#new-order-trade")
    for el in order_heading.next_siblings:
        if el.name != "table":
            continue
        values = {}
        for row in el.select("tbody tr"):
            cells = [td.get_text(" ", strip=True) for td in row.select("td")]
            if len(cells) == 4:
                values[cells[0]] = cells[3]
        return values, receipt
    raise AssertionError(key)

def verify_june_quotes(folder, lattices):
    receipts = {
        "BTC": "7c918e8257d195f41858305bb4bd17816c317979f3a4afad3d4fffc4bfaafce7",
        "ETH": "42604199ab877deec05a8de6d74f99eb4ae53d56e4c23d9ebffdfeda81f5b3e3",
    }
    result = {}
    for asset, digest in receipts.items():
        symbol = asset + "USDT"
        rules = lattices[symbol]
        raw = (folder / f"{asset}-sampled.json").read_bytes()
        assert sha256(raw).hexdigest() == digest
        tick = Decimal(rules["tick"])
        step = Decimal(rules["limit_qty_step"])
        prices, amounts, spreads = [], [], []
        for row in json.loads(raw):
            q = row["quote"]
            assert q["symbol"] == symbol and q["exchange"] == "binance-futures"
            assert int(q["timestamp"]) <= int(q["local_timestamp"]) <= row["decision_us"]
            bid, ask = Decimal(q["bid_price"]), Decimal(q["ask_price"])
            prices.extend((bid, ask))
            amounts.extend((Decimal(q["bid_amount"]), Decimal(q["ask_amount"])))
            spreads.append(ask - bid)
        assert len(spreads) == 17279
        assert min(spreads) == tick and min(amounts) == step
        assert all((price - Decimal(rules["min_price"])) % tick == 0 for price in prices)
        assert all(amount % step == 0 for amount in amounts)
        result[symbol] = {
            "url": f"https://datasets.tardis.dev/v1/binance-futures/quotes/2020/06/01/{symbol}.csv.gz",
            "derived_sample_sha256": digest,
            "five_second_samples": len(spreads),
            "observed_price_range": [str(min(prices)), str(max(prices))],
            "minimum_spread": str(min(spreads)),
            "one_tick_spreads": spreads.count(tick),
            "minimum_displayed_size": str(min(amounts)),
            "one_step_size_observations_across_both_sides": amounts.count(step),
            "off_grid_prices_or_sizes": 0,
        }
    return result

parser = ArgumentParser(description="Verify archived Binance trading rules for the June 2020 #4426 replay.")
parser.add_argument("--june-samples", type=Path, required=True, help="Round 129 folder with both sampled quote JSON files.")
args = parser.parse_args()

apr, apr_receipt = unpack("apr_api")
may, may_receipt = unpack("may_ui")
may_31, may_31_receipt = unpack("may_31_ui")
jun_08, jun_08_receipt = unpack("jun_08_ui")
jun_13, jun_13_receipt = unpack("jun_13_ui")
jul, jul_receipt = unpack("jul_api")
jan, jan_receipt = unpack("jan_api")
for table in (apr, may, may_31, jun_08, jun_13, jul, jan):
    assert all("MIN_NOTIONAL" not in row for row in table.values())
lattices = {symbol: quantities(may[symbol]) for symbol in SYMBOLS}
for symbol, rules in lattices.items():
    assert all(rules == quantities(source[symbol]) for source in (apr, may_31, jun_08, jun_13, jul)), symbol
assert Decimal(lattices["BTCUSDT"]["tick"]) == Decimal(lattices["ETHUSDT"]["tick"]) == Decimal("0.01")
assert all(lattices[symbol][field] == "0.001" for symbol in ("BTCUSDT","ETHUSDT")
           for field in ("limit_min_qty","market_min_qty","limit_qty_step","market_qty_step"))
assert all(lattices[symbol] == quantities(jan[symbol]) for symbol in ("BTCUSDT","ETHUSDT","VETUSDT"))
assert lattices["VETUSDT"]["tick"] == "0.000001" and lattices["VETUSDT"]["limit_qty_step"] == "1"

may_docs, may_docs_receipt = docs_fields("may_docs")
jun_docs, jun_docs_receipt = docs_fields("jun_docs")
assert "Default BOTH for One-way Mode" in may_docs["positionSide"]
assert "Defalt \"false\"" in may_docs["reduceOnly"]
assert "Defalt \"false\"" in jun_docs["reduceOnly"]
assert "Cannot be sent in Hedge Mode" in jun_docs["reduceOnly"]
assert "default \"ACK\"" in may_docs["newOrderRespType"]
fee_body, fee_receipt = body_for("fee")
fee_soup = BeautifulSoup(fee_body, "html.parser")
fee_rows = [[cell.get_text(" ", strip=True) for cell in row.select("td")] for row in fee_soup.select("table tr")]
assert any(row[:1] == ["VIP 0"] and row[-2:] == ["0.020%", "0.040%"] for row in fee_rows)
assert "2019/12/20 08:00 AM (UTC)" in fee_soup.get_text(" ", strip=True)

observed = {
    "apr_26": apr_receipt, "may_26": may_receipt, "may_31": may_31_receipt,
    "jun_08": jun_08_receipt, "jun_13": jun_13_receipt, "jul_19": jul_receipt, "jan_04": jan_receipt,
    "may_10_api_docs": may_docs_receipt, "jun_13_api_docs": jun_docs_receipt,
    "oct_31_fee_announcement": fee_receipt,
}
pair_conditions = {}
snapshots = (("apr_26",apr),("may_26",may),("may_31",may_31),("jun_08",jun_08),("jun_13",jun_13),("jul_19",jul),("jan_04",jan))
for symbol in ("BTCUSDT", "ETHUSDT", "VETUSDT"):
    assert all(source[symbol]["PERCENT_PRICE"]["multiplierDown"] == "0.7000" for source in (may_31, jun_08, jun_13))
    assert all(source[symbol]["PERCENT_PRICE"]["multiplierUp"] == "1.3000" for source in (may_31, jun_08, jun_13))
    pair_conditions[symbol] = {
        "price_max_by_capture": {date: snap[symbol]["PRICE_FILTER"]["maxPrice"] for date,snap in snapshots},
        "market_qty_max_by_capture": {date: snap[symbol]["MARKET_LOT_SIZE"]["maxQty"] for date,snap in snapshots},
        "percent_price_by_capture": {date: snap[symbol]["PERCENT_PRICE"] for date,snap in snapshots},
    }
report = {
    "strategy_id": 4426,
    "status": "pending",
    "results": [],
    "coverage": [[4426, "Pending · historical lot rules corroborated, full fill lifecycle open",
        "Archived Binance production responses and issuer trading pages before and after June 1, including May 31 and June 8, agree on price tick, limit and market minimum quantities, quantity step and limit quantity maxima for all 19 published assets, BTC and ETH. Same-day quote samples corroborate the BTC and ETH lattices. Complete strategy order chronology, fills and a booked close are unresolved."]],
    "sources": observed,
    "stable_across_apr_through_jul": lattices,
    "june_1_bbo_corroboration": verify_june_quotes(args.june_samples, lattices),
    "changing_fields": pair_conditions,
    "replay_date_bound": "The May 31 and June 8 issuer page data bracket the replay date. April and July API bodies independently match the retained filters. June 1 BTC and ETH BBO values corroborate the lattice. The precise June 1 rolling market-order maxima remain unknown. The nearest captures match on percent-price multipliers. No June 1 issuer settings capture was recovered.",
    "min_notional": {
        "observed_captures_without_min_notional": [date for date,_ in snapshots],
        "announced_first_all_contract_rule_utc": "2021-01-25T07:00:00Z",
        "threshold_usd": "1",
        "reduce_only_exempt": True,
        "source": "https://www.binance.com/en-BH/support/announcement/detail/76719bbaeeb847bbac4daa2906fcdcc0",
    },
    "position_mode": {
        "issuer_launch": "https://www.binance.com/en/support/announcement/detail/360041952611",
        "new_account_default": "One-way",
        "one_way_position_side_omission": "BOTH",
        "reduce_only_omission": False,
        "may_order_details": {field:may_docs[field] for field in ("positionSide","reduceOnly","newOrderRespType")},
        "jun_order_details": {field:jun_docs[field] for field in ("positionSide","reduceOnly","newOrderRespType","closePosition")},
        "fill_effect": "Unrestricted opposite-side fills net against the signed position. Exact quantity flattens it and an oversized fill can reverse it. Explicit reduce-only prevents increasing or opening exposure and can be rejected when it cannot reduce.",
        "account_and_adapter": "The strategy sends FMZ direction and order calls. Actual account mode, emitted Binance parameters, and fill responses are unobserved.",
    },
    "standard_fee": {
        "effective_utc":"2019-12-20T08:00:00Z", "maker_rate":"0.0002", "taker_rate":"0.0004",
        "option_to_pay_with_BNB_discount_percent":"10",
        "source":"https://www.binance.com/en/support/announcement/detail/360037673592",
    },
}
output = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode()
(ROOT / "round130-4426-era-venue-rules.json").write_bytes(output)
print(f"{len(lattices)} instruments with matching filters. Report SHA-256 {sha256(output).hexdigest()}.")

