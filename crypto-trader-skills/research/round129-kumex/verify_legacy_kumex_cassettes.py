"""Verify hash-pinned public KuMEX market samples and optional saved issuer controls."""

import argparse
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha1, sha256
from json import dumps, loads
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

import yaml

ROOT = Path(__file__).resolve().parent
GITHUB = "https://github.com/coingecko/cryptoexchange"
RAW = "https://raw.githubusercontent.com/coingecko/cryptoexchange"
CASSETTE = "spec/cassettes/vcr_cassettes/Kumex/integration_specs_"
COMMITS = {
    "merged-2019-09": "7e89aa991fecfb035a1f2d6da08285af42133d71",
    "merged-2019-11": "9f4b63c349c43afc67e1725c5b4ad98c5f5cdc0c",
    "merged-2020": "14718abbb70de7ea1750eaf1b9ec4505b1210eb9",
    "original-2020": "aef6fe5d0a72cd284c2827ecbd907e1f22496565",
    "coingecko-kumex": "6be0910d289121fb1e0d5b49c4e59c9c2e7964ec",
}
APRIL_TREE_BLOBS = {
    "order_book": "b69af310ea6ebfdd67fab67b04fa510d915c780f",
    "trade": "de8d4b425e58842ba5ceccfdcfefffb35d4c7695",
    "ticker": "8cb05d356bc36153bd3e852fbae7ff6beb8d2640",
    "pairs": "348e1df34e58573ebf6e11480a73690755ed9282",
    "contract_stat_fetch_contract_stat": "fa0c9cdd87efd5284c78b8931dc8a6ea01bb2248",
}
INTERVAL_NS = 300 * 10**9

def utc_ns(value):
    seconds, fraction = divmod(value, 10**9)
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%M:%S") + f".{fraction:09d}Z"

def utc_seconds(value):
    return datetime.fromtimestamp(value, UTC).isoformat()

def cassette(edition, kind, download, receipts):
    short_name = "fetch_" + kind
    stem = edition + "-" + (short_name if edition == "coingecko-kumex" else kind)
    url = f"{RAW}/{COMMITS[edition]}/{CASSETTE}{short_name}.yml"
    path = ROOT / (stem + ".raw")
    if not path.exists() and download:
        req = Request(url, headers={"User-Agent": "public-market-archive-verifier"})
        with urlopen(req, timeout=15) as response:
            data = response.read(100_001)
        assert len(data) <= 100_000, path
        path.write_bytes(data)
    raw = path.read_bytes()
    git_blob = sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    if edition in ("merged-2020", "original-2020", "coingecko-kumex"):
        assert APRIL_TREE_BLOBS[kind] == git_blob, path
    receipts[stem] = {"url": url, "sha256": sha256(raw).hexdigest(), "git_blob": git_blob}
    interactions = yaml.safe_load(raw)["http_interactions"]
    parsed = []
    for interaction in interactions:
        request = interaction["request"]
        response = interaction["response"]
        assert request["method"] == "get", path
        assert not request["body"]["string"], path
        assert not any(
            key.lower().startswith(("authorization", "kc-api", "cookie"))
            for key in request["headers"]
        ), path
        assert response["status"]["code"] == 200, path
        body = loads(response["body"]["string"])
        parsed.append({
            "route": request["uri"],
            "recorded_at": interaction["recorded_at"],
            "response_date": response["headers"]["Date"][0],
            "body": body.get("data", body),
        })
    return parsed

def inspected_slice(edition, download, receipts):
    trade, = cassette(edition, "trade", download, receipts)
    book, = cassette(edition, "order_book", download, receipts)
    ticker, market = cassette(edition, "ticker", download, receipts)
    assert trade["route"].endswith("symbol=XBTUSDM")
    assert book["body"]["symbol"] == ticker["body"]["symbol"] == "XBTUSDM"
    rows = sorted(trade["body"], key=lambda row: row["sequence"])
    seq_range = [rows[0]["sequence"], rows[-1]["sequence"]]
    assert len(rows) == 100
    assert [row["sequence"] for row in rows] == list(range(seq_range[0], seq_range[1] + 1))
    stamps = [r["ts"] for r in rows]
    assert stamps == sorted(stamps)
    assert len({row["tradeId"] for row in rows}) == len(rows)
    assert all(Decimal(row["price"]) > 0 and row["size"] > 0 for row in rows)
    buckets = defaultdict(list)
    for row in rows:
        buckets[row["ts"] // INTERVAL_NS * INTERVAL_NS].append(row)
    bars = []
    for start, bucket in sorted(buckets.items()):
        prices = [Decimal(row["price"]).normalize() for row in bucket]
        bars.append({
            "utc_start": utc_ns(start),
            "rows": len(bucket),
            "ohlc_usd": [format(price, "f") for price in (prices[0], max(prices), min(prices), prices[-1])],
            "volume_contracts": sum(row["size"] for row in bucket),
            "strictly_inside_first_and_last_event": start >= stamps[0] and start + INTERVAL_NS <= stamps[-1],
        })
    assert book["body"]["bids"][0][0] < book["body"]["asks"][0][0]
    return {
        "commit": COMMITS[edition],
        "tape": {
            **{k: v for k, v in trade.items() if k != "body"},
            "count": len(rows),
            "sequence_range": seq_range,
            "first_event_utc": utc_ns(stamps[0]),
            "last_event_utc": utc_ns(stamps[-1]),
            "span_seconds": (stamps[-1] - stamps[0]) / 10**9,
            "buckets": bars,
        },
        "book": {
            **{k: v for k, v in book.items() if k != "body"},
            "snapshot_sequence": book["body"]["sequence"],
            "has_native_event_timestamp": "ts" in book["body"],
            "bid_levels": len(book["body"]["bids"]),
            "ask_levels": len(book["body"]["asks"]),
            "top_bid_usd_and_lots": book["body"]["bids"][0],
            "top_ask_usd_and_lots": book["body"]["asks"][0],
        },
        "ticker": {
            **{k: v for k, v in ticker.items() if k != "body"},
            "last_trade_event_utc": utc_ns(ticker["body"]["ts"]),
            "last_trade_matches_tape_tail": ticker["body"]["tradeId"] == rows[-1]["tradeId"],
            "top_bid_usd_and_lots": [ticker["body"]["bestBidPrice"], ticker["body"]["bestBidSize"]],
            "top_ask_usd_and_lots": [ticker["body"]["bestAskPrice"], ticker["body"]["bestAskSize"]],
        },
        "kitchen_market_summary": {
            **{k: v for k, v in market.items() if k != "body"},
            "response_fields": sorted(market["body"]),
        },
    }

def saved_issuer_controls():
    receipts = {}
    for name in ("capture-receipts", "boundary-receipts", "november-receipts"):
        path = ROOT / (name + ".json")
        if path.exists():
            receipts.update(loads(path.read_text(encoding="utf-8")))
    if not receipts:
        return {}
    captures = {}
    for label, receipt in receipts.items():
        if not label.startswith("kucoin-uta-20"):
            continue
        raw = (ROOT / receipt["file"]).read_bytes()
        assert sha256(raw).hexdigest() == receipt["sha256"]
        response = loads(raw)
        assert response["code"] == "200000"
        data = response["data"]
        assert [data[k] for k in ("tradeType", "klineType", "symbol")] == ["FUTURES", "TRADE", "XBTUSDM"]
        rows = data["list"]
        ts = sorted(row[0] for row in rows)
        assert len(ts) == len(set(ts))
        query = parse_qs(urlparse(receipt['url']).query)
        day = utc_seconds(int(query['startAt'][0]))[:10]
        interval = query['interval'][0]
        captures[f'kucoin-uta-{day}-{interval}'] = {
            "date": day,
            "url": receipt["url"],
            "sha256": receipt["sha256"],
            "count": len(rows),
            "first_utc": utc_seconds(ts[0]) if ts else None,
            "last_utc": utc_seconds(ts[-1]) if ts else None,
        }
    for day in range(13, 20):
        assert captures[f"kucoin-uta-2020-04-{day}-5min"]["count"] == 0
    assert captures["kucoin-uta-2020-04-13-8hour"]["count"] == 3
    assert captures["kucoin-uta-2024-11-22-5min"]["count"] == 0
    assert captures["kucoin-uta-2024-11-23-5min"]["count"] == 200
    assert captures["kucoin-uta-2024-12-31-5min"]["count"] > 0
    return captures

def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--download", action="store_true", help="Fetch missing public CoinGecko cassette blobs.")
    options.add_argument("--write-report", action="store_true", help="Regenerate the report when all retained issuer captures are present.")
    args = options.parse_args()
    receipts = {}
    slices = [inspected_slice(edition, args.download, receipts) for edition in ("merged-2019-09", "merged-2019-11", "merged-2020")]
    april = slices[-1]
    interior_counts = [sum(bar["strictly_inside_first_and_last_event"] for bar in sample["tape"]["buckets"]) for sample in slices]
    assert interior_counts == [0, 5, 0]
    assert len(april["tape"]["buckets"]) == 2
    assert [bar["rows"] for bar in april["tape"]["buckets"]] == [15, 85]
    assert april["ticker"]["last_trade_matches_tape_tail"]
    assert not april["book"]["has_native_event_timestamp"]
    for kind in ("order_book", "trade", "ticker"):
        cassette("original-2020", kind, args.download, receipts)
        cassette("coingecko-kumex", kind, args.download, receipts)
        assert len({receipts[key]["sha256"] for key in (
            "original-2020-" + kind, "merged-2020-" + kind, "coingecko-kumex-fetch_" + kind,
        )}) == 1
    april_contracts, = cassette("coingecko-kumex", "pairs", args.download, receipts)
    november_contract, = cassette("coingecko-kumex", "contract_stat_fetch_contract_stat", args.download, receipts)
    april_contract = next(contract for contract in april_contracts["body"] if contract["symbol"] == "XBTUSDM")
    keys = (
        "symbol", "type", "baseCurrency", "quoteCurrency", "settleCurrency",
        "isInverse", "tickSize", "lotSize", "multiplier", "makerFeeRate",
        "takerFeeRate", "fundingFeeRate", "fundingRateSymbol",
    )
    contract = {
        "november_2019": {k: november_contract["body"][k] for k in keys if k in november_contract["body"]},
        "april_2020": {k: april_contract[k] for k in keys if k in april_contract},
    }
    assert november_contract["body"]["settleCurrency"] == "XBT"
    assert april_contract["isInverse"] is True
    issuer = saved_issuer_controls()
    result = {
        "strategy_id": 5661,
        "coverage": [[
            5661,
            "Pending · native April 2020 KuMEX trades and depth recovered",
            "CoinGecko preserved 100 consecutive April 6 XBTUSDM prints across 7m07s and a 273-by-123-level native book. The snapshot predates the pictured week. KuCoin UTA v2 returned no 5-minute bars for April 13–19, 2020, with an 8-hour control. The authored configuration, 30-bar causal Kitchen lookback and attributable order lifecycle remain unverified.",
        ]],
        "results": [],
        "closed_replays": 0,
        "metrics": None,
        "pinned_author_document_sha256": "e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559",
        "public_coin_gecko_pr": GITHUB + "/pull/2045",
        "raw_cassette_receipts": receipts,
        "native_snapshots": slices,
        "payload_contract_fields": contract,
        "issuer_uta_v2_probe_receipts": issuer,
        "issuer_uta_doc": "https://www.kucoin.com/docs-new/v2/rest/ua/get-klines",
        "scope": [
            "The April 6 public archive contains two touched five-minute buckets. Only the second begins after the first trade in the retained response. It ends before the HTTP response second, allowing a retrospective candidate bar under the latest-100 semantics. The strictly event-bracketed count remains zero.",
            "The November 2019 tape includes five complete five-minute intervals strictly bracketed by trades. None of the three separate captures has 30 preceding complete five-minute bars.",
            "The April trade receipt arrived 13 seconds after 06:30:00 UTC. It has exchange event timestamps and the HTTP response second, without individual collector receipt timestamps. The dated book is a single L2 snapshot, and the Kitchen market summary is a separate route from /kumex-kline/history.",
            "The April /contracts/active payload reports a maker fee field of 0.0002, while November's /web-front/contracts/XBTUSDM payload reports -0.00025. The dates and routes differ. Neither value is an attributable charged fee for an author trade.",
            "The observed November 22–23, 2024 boundary is a property of the recorded UTA v2 tests. Documentation states January 1, 2025 for intervals shorter than eight hours. No claim is made about the earliest retrievable bar on other routes or other query dates.",
        ],
        "next_distinct_evidence": "Find an author-period continuous public archive or dated author kline and order export that supplies configuration, Kitchen's exact seconds-based response semantics and a complete matched order lifecycle.",
    }
    if args.write_report:
        assert issuer, "Retained issuer receipts are required to regenerate the report"
        path = ROOT / "round129-5661-legacy-kumex-native-cassettes.json"
        path.write_text(dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(path)
    print("verified 3 KuMEX trade/book cohorts, 3 April lineage matches and", len(issuer), "UTA candle probes")

if __name__ == "__main__":
    main()
