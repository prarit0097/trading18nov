"""Verify public execution-data coverage for FMZ #831 without accessing accounts."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "fmz-round70-831-bch-archive-report.json"
REV = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
AUTHOR = "https://www.fmz.com/strategy/157366"
ORIGINAL = (
    "https://raw.githubusercontent.com/fmzquant/strategies/"
    + REV
    + "/"
    + quote("RSI统计套利策略.md")
)
SOURCE_SHA = "6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f"
SOURCE_CODE_SHA = "fe44700e0efdff4e39e12f25c0999564a3b99e4f7f4041dbfe2061ab53e292ed"
COINEX_DOCS = "https://docs.coinex.com/api/v1/spot/"
COINEX_ANNOUNCEMENT = (
    "https://www.reddit.com/r/Coinex/comments/ce6fjw/july_16_adding_bch_market_margin/"
)
COINEX_HISTORY = "https://www.coinex.com/en/markets/history"
KAIKO_DOCS = "https://docs.kaiko.com/coverage/instrument-explorer"
KAIKO_BASIC = "https://www.kaiko.com/products/l1-l2-data"
DATE = "2019-07-16T00:00:00Z"


def ur(base, **query):
    return base + "?" + urlencode(query)


def archive_control(venue, market, date, kind):
    kwargs = {
        "market_type": "SPOT",
        "type": kind,
        "market": market,
        "start_time": int(
            datetime.fromisoformat(date + "-01T00:00:00+00:00").timestamp()
        ),
    }
    if kind == "KLINE":
        kwargs.update(kline_type="DEAL_PRICE", kline_interval="MINUTE")
    return ur(f"https://{venue}/res/system/historical-data", **kwargs)


def tasks():
    yield "original", ORIGINAL
    yield "coinex-site-public-frontend", "https://www.coinex.com/_nuxt3/Ccdh5Oba00.js"
    yield "tardis-exchanges", "https://api.tardis.dev/v1/exchanges"
    origin = "https://instruments.kaiko.com/api/v1"
    yield "kaiko-exchanges", origin + "/exchanges"
    for base, quoted in (
        ("eth", "bch"),
        ("btc", "bch"),
        ("bch", "btc"),
        ("btc", "usdt"),
    ):
        yield (
            f"kaiko-{base}-{quoted}",
            ur(
                origin + "/instruments",
                limit=200,
                offset=0,
                include_total="false",
                base_asset=base,
                quote_asset=quoted,
                **{"class": "spot"},
            ),
        )
    for version in ("v2", "v3"):
        for symbol in ("eth-bch", "btc-usdt"):
            path = f"https://us.market-api.kaiko.io/{version}/data/trades.v1/exchanges/cnex/spot/{symbol}/trades"
            yield (
                f"kaiko-print-{version}-{symbol}",
                ur(
                    path,
                    start_time="2019-07-16T00:00:00.000Z",
                    end_time="2019-07-16T00:05:00.000Z",
                    page_size=10,
                ),
            )
    for host in ("www.coinex.com", "www.coinex.network"):
        for market, month in (
            ("ETHBCH", "2019-07"),
            ("ETHBCH", "2020-12"),
            ("BTCUSDT", "2026-10"),
        ):
            for kind in ("KLINE", "TRADE_HISTORY"):
                yield (
                    f"coinex-archive-{host}-{market}-{month}-{kind}",
                    archive_control(host, market, month, kind),
                )
    for market in ("ETHBCH", "BTCUSDT"):
        yield (
            f"coinex-public-v2-{market}",
            ur(
                "https://api.coinex.com/v2/spot/deals",
                market=market,
                limit=5,
            ),
        )
    for market in ("ETHBCH", "ETHBTC"):
        yield (
            f"hitbtc-print-{market}",
            ur(
                f"https://api.hitbtc.com/api/3/public/trades/{market}",
                sort="ASC",
                limit=5,
                **{"from": "2019-09-01T00:00:00Z", "till": "2019-09-01T01:00:00Z"},
            ),
        )
        yield (
            f"hitbtc-book-{market}",
            ur(
                f"https://api.hitbtc.com/api/3/public/orderbook/{market}",
                limit=1,
            ),
        )
    yield "source-linked-parameter-note", "https://www.pcclean.io/8cut"
    for label, address in (
        ("author-url-no-www", "https://pcclean.io/8cut"),
        (
            "coinex-ethbch-deals",
            "https://api.coinex.com/v1/market/deals?market=ETHBCH&limit=100",
        ),
    ):
        yield (
            "wayback-" + label,
            ur(
                "https://archive.org/wayback/available",
                url=address,
                timestamp="20200801",
            ),
        )


def digest(buf):
    return hashlib.sha256(buf).hexdigest()


def request_entry(entry):
    key, url = entry
    parse = urlsplit(url)
    assert parse.scheme == "https" and not parse.username and not parse.password
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0",
            "accept": "application/json, text/html;q=0.7, */*;q=0.5",
        },
    )
    try:
        response = urlopen(req, timeout=20)
    except HTTPError as error:
        response = error
    except (TimeoutError, URLError) as error:
        return key, {"url": url, "request_error": str(error)}, None
    with response:
        data = response.read(3_000_001)
        assert len(data) < 3_000_001
        if data.startswith(b"\x1f\x8b"):
            data = gzip.decompress(data)
        receipt = {
            "url": url,
            "http_status": response.status,
            "decoded_bytes": len(data),
            "decoded_sha256": digest(data),
        }
    try:
        parsed = json.loads(data)
    except (UnicodeError, ValueError):
        parsed = None
    if isinstance(parsed, dict):
        receipt["public_response_summary"] = {
            field: parsed[field]
            for field in ("code", "message", "err", "archived_snapshots")
            if field in parsed and (field != "err" or isinstance(parsed[field], str))
        }
        payload = parsed.get("data")
        if isinstance(payload, list):
            receipt["returned_rows"] = len(payload)
        if isinstance(payload, dict):
            receipt["returned_file_url"] = bool(payload.get("file_url"))
    elif isinstance(parsed, list):
        receipt["returned_rows"] = len(parsed)
    return key, receipt, data


def save_capture(directory):
    directory.mkdir(parents=True, exist_ok=True)
    captured = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for key, receipt, data in pool.map(request_entry, tasks()):
            captured[key] = receipt
            if data is not None:
                (directory / (key + ".response")).write_bytes(data)
    (directory / "index.json").write_text(
        json.dumps(captured, sort_keys=True, indent=2), encoding="utf8"
    )


def load_capture(directory):
    receipts = json.loads((directory / "index.json").read_bytes())
    raw = {}
    assert {k: r["url"] for k, r in receipts.items()} == dict(tasks())
    for key, receipt in receipts.items():
        if "decoded_sha256" in receipt:
            response = (directory / (key + ".response")).read_bytes()
            assert digest(response) == receipt["decoded_sha256"], key
            assert len(response) == receipt["decoded_bytes"]
            raw[key] = response
    return raw, receipts


def verify_source(raw):
    original = raw["original"]
    assert digest(original) == SOURCE_SHA
    text = original.decode("utf8")
    body = text.split("``` javascript\n", 1)[1].split("\n```", 1)[0]
    assert digest(body.encode()) == SOURCE_CODE_SHA
    assert "https://www.pcclean.io/8cut" in text
    for method in (
        "GetDepth",
        "GetRecords",
        "GetTicker",
        "GetAccount",
        "Buy",
        "Sell",
        "CancelOrder",
        "GetOrder",
    ):
        assert method in body
    assert "BTC_BCH" in body and "ETH_BCH" in body and "120000" in body


def metadata(raw):
    def rows(key):
        capture = json.loads(raw[key])
        assert capture["pagination"]["next"] is None
        return capture["data"]

    exchange_list = json.loads(raw["kaiko-exchanges"])["data"]
    exchange = next(r for r in exchange_list if r["code"] == "cnex")
    assert exchange["name"] == "CoinEx" and exchange["kaiko_legacy_slug"] == "cx"
    ethbch = rows("kaiko-eth-bch")
    asset = next(r for r in ethbch if r["exchange_code"] == exchange["code"])
    assert asset["exchange_pair_code"] == "ETHBCH"
    assert (
        asset["base_asset"] == "eth"
        and asset["quote_asset"] == "bch"
        and asset["class"] == "spot"
    )
    assert asset["trade_count"] > 11_000_000
    publish_ts = int(datetime.fromisoformat(DATE).timestamp()) * 1000
    assert asset["trade_start_timestamp"] < publish_ts < asset["trade_end_timestamp"]
    reversed_pair = next(
        r for r in rows("kaiko-bch-btc") if r["exchange_code"] == "cnex"
    )
    control = next(r for r in rows("kaiko-btc-usdt") if r["exchange_code"] == "cnex")
    assert (
        reversed_pair["exchange_pair_code"] == "BCHBTC"
        and control["exchange_pair_code"] == "BTCUSDT"
    )
    assert all(r["code"] == "btc-bch" for r in rows("kaiko-btc-bch"))
    assert not rows("kaiko-btc-bch")
    available = json.loads(raw["tardis-exchanges"])
    all_ids = {r["id"] for r in available}
    assert "binance" in all_ids and all(
        "coinex" not in ident.lower() for ident in all_ids
    )
    hit = next(r for r in ethbch if r["exchange_code"] == "hitb")
    hit_sources = [r for r in available if "hitbtc" in r["id"]]
    assert hit_sources and all(
        r["availableSince"] > hit["trade_end_time"] for r in hit_sources
    )
    return {
        "exchange": exchange,
        "exact_coinex_ethbch": asset,
        "same_venue_reverse_pair_control": reversed_pair,
        "same_venue_active_pair_control": control,
        "bitcoin_bch_spot_catalogue_count": 0,
        "bitcoin_bch_scope": "Exact direct base BTC / quote BCH query across the current Kaiko instrument catalogue. This is a coverage observation.",
        "other_ethbch_venues": [
            r for r in ethbch if r["exchange_code"] != exchange["code"]
        ],
        "tardis_checked_exchange_count": len(all_ids),
        "tardis_hitbtc_sources": hit_sources,
    }


def evaluate(directory):
    raw, receipts = load_capture(directory)
    verify_source(raw)
    reference = metadata(raw)
    official_frontend = raw["coinex-site-public-frontend"].decode("utf8")
    assert 'q("/system/historical-data",t)' in official_frontend
    for phrase in ("market_type", "TRADE_HISTORY", "start_time", "kline_interval"):
        assert phrase in official_frontend

    kaiko_access = {k: r for k, r in receipts.items() if k.startswith("kaiko-print-")}
    assert len(kaiko_access) == 4
    assert all(
        r["http_status"] == 403
        and "Unauthenticated" in r["public_response_summary"]["err"]
        for r in kaiko_access.values()
    )
    coinex_access = {
        k: r
        for k, r in receipts.items()
        if k.startswith(("coinex-archive-", "coinex-public-v2-"))
    }
    assert len(coinex_access) == 14
    assert all(
        not r.get("returned_rows") and not r.get("returned_file_url")
        for r in coinex_access.values()
    )
    hitbtc_checks = {k: r for k, r in receipts.items() if k.startswith("hitbtc-")}
    assert len(hitbtc_checks) == 4 and {
        r["http_status"] for r in hitbtc_checks.values()
    } == {403}

    return {
        "schema": "fmz_archived_market_data_access_v1",
        "strategy_id": 831,
        "coverage": [
            [
                831,
                "Pending · CoinEx ETH/BCH archived trades require access; matching book unverified",
                (
                    "Found exact public Kaiko reference evidence for CoinEx spot ETHBCH, spanning the 2019 strategy publication. The trade endpoint requires authentication on both the candidate and an active-pair control; CoinEx public archive checks supplied no trade file for either lane. Matching dated bid/ask tape and complete executable order lifecycles remain unverified."
                ),
            ]
        ],
        "results": [],
        "prior_evidence": "research/fmz-round57-831-bch-market.json",
        "source": {
            "author": "quant777",
            "published": "2019-07-16",
            "publisher": AUTHOR,
            "pinned_source": ORIGINAL,
            "source_sha256": SOURCE_SHA,
            "code_payload_sha256": SOURCE_CODE_SHA,
            "author_config_note": "The source exposes exact BTC_BCH and ETH_BCH gates and uses FMZ-configured GetRecords interval. Published prose allows multiple exchanges. The linked parameter page produced no recoverable authored venue or timeframe in the checked results.",
            "observable_execution_path": "GetDepth, GetTicker, GetRecords, account-aware size, limit submission at ticker last, order status, cancellation after its 120s wait and residual close requirements. Midpoint calculation is unused.",
        },
        "direct_venue_context": {
            "coincident_2019_07_16_addition": COINEX_ANNOUNCEMENT,
            "announcement_scope": "CoinEx Team announcement identifies an ETH/BCH margin market on the publication date. Kaiko independently identifies the exact spot instrument. The announcement establishes instrument availability and indicates no specific author account or observed strategy fills.",
            "exchange_api_market_orientation": COINEX_DOCS,
            "official_archive": COINEX_HISTORY,
        },
        "public_reference_data": reference,
        "provider_access_assessment": {
            "kaiko_reference_product": KAIKO_DOCS,
            "kaiko_tick_and_book_product": KAIKO_BASIC,
            "kaiko_tick_checks": kaiko_access,
            "coinex_archive_note": "Same selected public frontend route and GET argument contract for both candidate and a working catalogue control on two official domains. HTTP 200 for an error-shaped body establishes the probe result only.",
            "coinex_checks": coinex_access,
            "hitbtc_checks": hitbtc_checks,
            "clock_schema_references": {
                "coinex_v1_market_deals_and_depth": COINEX_DOCS,
                "coinex_v2_taker_side": "https://docs.coinex.com/api/v2/zh/spot/market/http/list-market-deals",
                "coinex_v2_depth_clock": "https://docs.coinex.com/api/v2/spot/market/http/list-market-depth",
                "kaiko_utc_millisecond_clock": "https://docs.kaiko.com/rest-api/general/getting-started/api-output/timestamp",
                "mapping": "CoinEx v1 deals identifies the print via id, date_ms and buy/sell type. CoinEx v2 specifically defines side as taker direction and created_at as milliseconds, with L1/L2 depth updated_at also in milliseconds. Kaiko UTC millisecond timestamps use their separate provider schema. No per-print or bid/ask timestamps were acquired for pairwise comparison.",
            },
            "clock_and_taker_side": "The public Kaiko catalogue timestamps describe the first and last observed trade. The trade files would need per-print exchange timestamps, side and size and corresponding bid/ask clock alignment; this catalogue does not provide those fields for individual observations. HitBTC and other reported ETH/BCH venue histories remain separately scoped.",
        },
        "remaining": "A usable no-subscription same-venue ETH/BCH trade and order-book window, market rules and timing selected from a supported source configuration, plus the historical model for timeouts, terminal partial fills and fees. A commercial metadata record, reversed BCH/BTC, and synthetic BCH cross prices supply no completed-trade P&L.",
        "receipt_index": receipts,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT / "public-receipts")
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if args.capture:
        save_capture(args.inputs)
    result = evaluate(args.inputs)
    report_bytes = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    target = ROOT / REPORT
    if args.build:
        target.write_bytes(report_bytes)
    else:
        assert target.read_bytes() == report_bytes
    print("OK", REPORT, digest(report_bytes))
    markets = result["public_reference_data"]
    record = markets["exact_coinex_ethbch"]
    print(
        record["exchange_code"],
        record["exchange_pair_code"],
        record["trade_count"],
        record["trade_start_time"],
        record["trade_end_time"],
    )
    print(
        "Authentication-required tick checks",
        len(result["provider_access_assessment"]["kaiko_tick_checks"]),
    )
    print("Closed results", len(result["results"]))


if __name__ == "__main__":
    main()
