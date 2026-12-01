import ast
import csv
import hashlib
import io
import json
import tarfile
from bisect import bisect_left
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ASSET = "https://historical-data.kucoin.com"
DAY = 1_672_531_200_000
WIDTH = 300_000
STRATEGY = "https://www.fmz.com/strategy/207155"
SF = "e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559"
SOURCE = "d08a1886a3f7ef568d1e8a1ad575cb9bfcf8079e0846139602102fb1b484cb06"


def open_json(filename):
    return json.loads((ROOT / filename).read_bytes(), parse_float=D)


def public_listing(kind, symbol):
    stem = f"data-list-{kind}-{symbol}.xml"
    raw = (ROOT / stem).read_bytes()
    xml = ET.fromstring(raw)
    keys = [x.text for x in xml.findall("./{*}Contents/{*}Key")]
    assert xml.find("./{*}Prefix").text == f"data/futures/daily/{kind}/{symbol}/"
    loc = xml.find("./{*}Prefix").text
    return {
        "url": f"{ASSET}/?prefix={loc}&delimiter=/",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "returned_objects": len(keys),
        "truncated": xml.find("./{*}IsTruncated").text == "true",
        "first_object": keys[0] if keys else None,
    }


def sample(kind, symbol):
    name = f"{symbol}-{kind}-2023-01-01.zip"
    archive = ROOT / name
    raw = archive.read_bytes()
    vendor = (ROOT / (name + ".CHECKSUM")).read_text(encoding="ascii").split()
    assert vendor[1] == name and vendor[0] == hashlib.md5(raw).hexdigest()
    with ZipFile(io.BytesIO(raw)) as file:
        assert file.testzip() is None and file.namelist() == [name.removesuffix(".zip") + ".csv"]
        data = file.read(file.namelist()[0]).decode("utf-8-sig")
    return list(csv.DictReader(data.splitlines())), {
        "url": f"{ASSET}/data/futures/daily/{kind}/{symbol}/{name}",
        "sha256": hashlib.sha256(raw).hexdigest(), "published_md5": vendor[0],
        "size": len(raw),
    }


def branches(price, high):
    p = int(price)
    return "buy" if p > high else "sell" if p < high else "no_open_branch"


def clock_diagnostic(trades):
    bars = defaultdict(list)
    for ms, price, _, _ in trades:
        bars[ms - ms % WIDTH].append((ms, price))
    times = list(bars)
    assert times == sorted(times)
    timeline = []
    missed_by_lack_of_prior = 0
    for stamp in range(DAY, DAY + 86_400_000, WIDTH):
        idx = bisect_left(times, stamp)
        last_35 = [b for b in times[max(0, idx - 35):idx] if 0 < stamp - b <= 35 * WIDTH]
        if len(last_35) < 30:
            missed_by_lack_of_prior += 1
            continue
        history = [p for b in last_35[-30:] for _, p in bars[b]]
        high, low = max(history), min(history)
        movement = (high - low) / (high + low)
        current = bars.get(stamp, [])
        possible_prefix = list(dict.fromkeys(int(p) for ms, p in current if ms < stamp + 1000))
        rounded_final = int(current[-1][1]) if current else None
        timeline.append({
            "time_ms": stamp, "window_high": str(high), "window_low": str(low),
            "strict_valve_lower_bound": str(movement),
            "first_print_delay_ms": current[0][0]-stamp if current else None,
            "same_second_snapshots": [{"truncated_price": p, "flat_branch": branches(p, high)}
                                      for p in possible_prefix],
            "completed_bar_close_in_int_at_open_hindsight": rounded_final,
            "completed_bar_branch_if_backdated": branches(rounded_final, high) if current else None,
        })
    return {
        "sample_period_minutes": 5, "nonempty_buckets": len(times),
        "same_day_bins": 288, "bins_with_fewer_than_30_prior_bars_in_requested_35_bars": missed_by_lack_of_prior,
        "completed_prefix_ready_bins": len(timeline),
        "ready_bins_with_first_print_in_same_timestamp_second": sum(bool(x["same_second_snapshots"]) for x in timeline),
        "ready_bins_with_no_first_second_trade_but_completed_bar": sum(
            x["completed_bar_branch_if_backdated"] is not None and not x["same_second_snapshots"] for x in timeline),
        "same_second_buy_branch_bins_before_unknown_valve": sum(
            any(s["flat_branch"] == "buy" for s in x["same_second_snapshots"]) for x in timeline),
        "backdated_buy_branch_bins_before_unknown_valve": sum(
            x["completed_bar_branch_if_backdated"] == "buy" for x in timeline),
        "hindsight_buy_but_no_causal_prefix_buy": sum(
            x["completed_bar_branch_if_backdated"] == "buy" and not any(
                s["flat_branch"] == "buy" for s in x["same_second_snapshots"]) for x in timeline),
        "predeclared_clock_conventions": {
            "documented_udf_exclusive_to": "The original request passes to=time_to. If the legacy endpoint obeys the documented UDF exclusive upper bound, no returned t can equal time_to and the original loop never enters its position or order branches.",
            "inclusive_bucket_open_prefix": "Conditional latency-free reconstruction includes an opening-timestamp bar only if at least one actual trade occurred by that moment during the opening second. The earliest first-second availability is not proof that the original endpoint delivered it.",
            "close_labeled_completed_or_right_inclusive": "The original response timing under a nonstandard close label cannot be established with a present-day trade archive."
        },
        "falsifying_hindsight_examples": [item for item in timeline if
            item["completed_bar_branch_if_backdated"] == "buy" and not any(
                x["flat_branch"] == "buy" for x in item["same_second_snapshots"])][:4],
    }


def inspect_group(symbol, old):
    direct = public_listing("trades", symbol)
    legacy = public_listing("trades", old)
    funding_list = public_listing("fundingRates", symbol)
    assert direct["first_object"].endswith("trades-2023-01-01.zip")
    assert funding_list["first_object"].endswith("fundingRates-2023-01-01.zip")
    assert not legacy["first_object"] and not legacy["truncated"]
    t, archive = sample("trades", symbol)
    funding, f_receipt = sample("fundingRates", symbol)
    pre = open_json(f"classic-bar-{old}.json")
    ref = next(b for b in pre["data"] if b[0] == DAY)
    spec = open_json(f"contract-{old}.json")["data"]
    assert open_json(f"contract-{symbol}.json")["code"] == "404000"
    assert spec["symbol"] == old and spec["firstOpenDate"] < DAY
    assert all(x["symbol"] == symbol for x in funding)
    trades = [(int(x["trade_time"]), D(x["price"]), int(x["size"]), x["side"]) for x in t]
    assert len(set(x["trade_id"] for x in t)) == len(t)
    assert trades[0][0] >= DAY and trades[-1][0] < DAY + 86_400_000
    side = Counter(s for _, _, _, s in trades)
    assert set(side) == {"buy", "sell"} and all(a[0] <= b[0] for a, b in zip(trades, trades[1:]))
    assert all(size > 0 for _, _, size, _ in trades)
    prices = [x[1] for x in trades]
    computed = [prices[0], max(prices), min(prices), prices[-1], sum(x[2] for x in trades)]
    assert computed == ref[1:6]
    assert len(funding) == 3
    archive.update(
        rows=len(t), trade_side_counts=side, first_trade_ms=trades[0][0], last_trade_ms=trades[-1][0],
        reference_classic_daily_bar={"url": f"https://api-futures.kucoin.com/api/v1/kline/query?symbol={old}&granularity=1440&from={DAY}&to={DAY+86_400_000}",
                                     "verified_ohlc_and_volume_matches": computed},
    )
    f_receipt["rows"] = [{"timestamp_ms": int(x["time"]), "funding_rate": x["fundingRate"]} for x in funding]
    return {
        "public_archive_symbol": symbol, "classic_api_symbol": old,
        "public_contract_fields": {k: spec[k] for k in ("firstOpenDate","multiplier","isInverse","settleCurrency","lotSize","tickSize")},
        "public_archive_listing": direct, "legacy_symbol_archive_listing": legacy,
        "funding_archive_listing": funding_list, "trades": archive, "funding": f_receipt,
        "causal_clock_sensitivity": clock_diagnostic(trades),
    }


def audit_sdk(version, driver):
    publication = open_json("pypi-kumex-python.json")
    candidate, = [p for p in publication["releases"][version] if p["packagetype"] == "sdist"]
    file = ROOT / candidate["filename"]
    raw = file.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == candidate["digests"]["sha256"]
    with tarfile.open(fileobj=io.BytesIO(raw)) as handle:
        name, = [n for n in handle.getnames() if n.endswith("/kumex/trade/trade.py")]
        code = handle.extractfile(name).read().decode("utf-8")
    method, = [x for x in ast.walk(ast.parse(code)) if isinstance(x, ast.FunctionDef) and x.name == "create_limit_order"]
    assert "positive number" in ast.get_docstring(method)
    source = ast.parse(driver)
    calls = [x for x in ast.walk(source) if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute)
             and x.func.attr == "create_limit_order"]
    signed = [(x.args[1].value, x.args[3].id) for x in calls
              if isinstance(x.args[3], ast.Name) and x.args[3].id == "position_qty"]
    assert sorted(signed) == [("buy", "position_qty"), ("sell", "position_qty")]
    assert sum(isinstance(x, ast.Call) for x in ast.walk(method)) == 2
    assert sorted(x.func.attr for x in ast.walk(method) if isinstance(x, ast.Call)) == ["_request", "update"]
    ns = {}
    method.name = "fixture_only"
    exec(compile(ast.Module(body=[method], type_ignores=[]), "standalone-verified-sdk-method", "exec"), ns)
    captured = []
    def collect(method, path, params):
        assert method == "POST" and path == "/api/v1/orders"
        captured.append(dict(params))
        return None
    sdk = SimpleNamespace(_request=collect, return_unique_id="offline")
    for qty, side in ((-3,"buy"),(+3,"sell")):
        ns["fixture_only"](sdk, "XBTUSDM", side, 1.0, qty, 16000)
    assert captured[0]["size"] == -3 and captured[1]["size"] == 3
    assert all(x not in captured[0] and x not in captured[1]
               for x in ("closeOrder","reduceOnly","timeInForce"))
    return {
        "public_distribution": f"https://pypi.org/project/kumex-python/{version}/",
        "distribution_sha256": candidate["digests"]["sha256"],
        "published_at": candidate["upload_time_iso_8601"],
        "sdk_trade_source_sha256": hashlib.sha256(code.encode()).hexdigest(),
        "offline_negative_unchanged": captured[0]["size"],
        "offline_positive_unchanged": captured[1]["size"],
        "explicit_limit_type_present": "type" in captured[0],
        "reduce_close_or_tif_override_present": False,
        "server_acceptance_verified": False,
    }


def main():
    md = (ROOT / "5661.md").read_bytes()
    assert hashlib.sha256(md).hexdigest() == SF
    driver = md.decode().replace("\r\n", "\n").split("\x60\x60\x60 python\n", 1)[1].split("\n\x60\x60\x60", 1)[0]
    driver += '\n'
    assert hashlib.sha256(driver.encode()).hexdigest() == SOURCE
    series = [inspect_group("BTCUSDM","XBTUSDM"),inspect_group("BTCUSDTM","XBTUSDTM")]
    output = {
        "archive_strategy_id": 5661,
        "publisher_strategy_id": 207155,
        "source_markdown_sha256": SF, "python_from_pinned_markdown_sha256": SOURCE,
        "publisher": STRATEGY, "coverage": [[5661, "Pending · first-party signed futures archive begins in 2023",
              "Both public 2023 BTC market aliases and signed event aggregates verified. Exact April 2020 tape, config, legacy UDF timing and venue fill ledger remain absent; classic SDK forwards invalid signed short-close size without normalizing it."]],
        "results": [],
        "market_census": series,
        "classic_sdk_independent_packages": [audit_sdk(v, driver) for v in ("2.0.0","2.0.3","2.0.5")],
        "scope": [
            "The match of first-party signed archive OHLC and lot volume to both classic perpetuals verifies file-to-market lineage for this one date. These are public taker-side prints, without the trading account's venue order identifiers or match priority.",
            "The venue’s archive first objects begin on 2023-01-01. The original publisher's April 2020 5-minute candidate window remains outside this recovered archive.",
            "This is a symbolic flat-state gate diagnostic. The original valve is unavailable; each example retains the strict lower bound rather than selecting a new capital/threshold profile. Neither inferred historical limit fills nor profit statistics are reported.",
            "The contemporary public SDK docs require a positive order quantity. The July/August released methods transmit the exact signed short position quantity. No venue order or server validation request was made.",
            "SDK release 2.0.0 omits explicit type in the captured method; v2.0.3 and v2.0.5 add it. The actual original dependency version is unknown."
        ],
        "sources": [
            "https://www.kucoin.com/markets/historydata",
            "https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-symbol",
            "https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-trade-history",
            "https://www.kucoin.com/docs-new/v2/rest/ua/get-klines",
            "https://www.tradingview.com/charting-library-docs/latest/connecting_data/UDF/",
            "https://www.tradingview.com/charting-library-docs/latest/connecting_data/Datafeed-Issues/"
        ],
    }
    p = ROOT / "fmz-native-round94-5661-kumex-archives.json"
    p.write_text(json.dumps(output, default=str, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    for x in series:
        print(x["classic_api_symbol"], x["trades"]["rows"], x["causal_clock_sensitivity"] |
              {"falsifying_hindsight_examples": None, "predeclared_clock_conventions": None})
    print("Verified signed archive lineage, opening-second replay and three independently distributed offline SDK methods")


if __name__ == "__main__":
    main()
