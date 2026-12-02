from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import json
import re
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
PIN = "6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f"
PUBLISHER = "ad1a941f78e7225e25134879478331c298f646e80e30ce6e3829b2c307cbed7a"
RECEIPTS = ("archive-probe-results.json", "provider-check-results.json")
PAIRS = ("BTC", "ETH", "CET", "DASH", "EOS", "LTC", "XRP")
CUT = datetime.fromisoformat("2023-05-09T08:00:00+00:00")

def digest(data):
    return sha256(data).hexdigest()

def text_from_html(body):
    return " ".join(BeautifulSoup(body, "html.parser").stripped_strings)

def check_receipts():
    combined = {}
    for filename in RECEIPTS:
        rows = json.loads((ROOT / filename).read_bytes())
        for record in rows.values():
            if "file" not in record:
                continue
            body = (ROOT / record["file"]).read_bytes()
            assert len(body) == record["bytes"] and digest(body) == record["sha256"], record["file"]
        combined.update(rows)
    return combined

receipts = check_receipts()
source_bytes = (ROOT / "source831.md").read_bytes()
publisher = (ROOT / "fmz-publisher831.body").read_bytes()
assert digest(source_bytes) == PIN
assert digest(publisher) == PUBLISHER
source = source_bytes.decode("utf-8")
assert "2019-07-16 14:28:24" in source
assert "https://www.fmz.com/strategy/157366" in source
for token in (
    "var order_wait_secs=120000", "var wait_ms=1000", "Sleep(order_wait_secs);",
    "var currency=exc_obj.GetCurrency();", "var ticker=_C(exc_obj.GetTicker);",
    "var depth = _C(exc_obj.GetDepth);", "var records = _C(exc_obj.GetRecords);",
    "records.length<=50", "TA.ATR(records, 20)", "TA.RSI(records, 6)", "TA.RSI(records, 12)",
    "for (i=0; i<exchange_num; ++i){", "processors[i].work();", "var sxf=0.0005;",
):
    assert token in source, token
assert source.count("Sleep(order_wait_secs);") == 6
assert set(re.findall(r"([A-Z]+)_BCH:", source)) == set(PAIRS)

official = text_from_html((ROOT / "notice-official-new.body").read_bytes())
legacy = json.loads((ROOT / "notice-official-api.body").read_bytes())["article"]
assert legacy["id"] == 15377235225748 and legacy["created_at"].startswith("2023-05-04")
legacy_text = text_from_html(legacy["body"])
assert "8:00 May 9, 2023 (UTC)" in official
assert "2023" in legacy_text and "16:00" in legacy_text
assert "cancellation will be done by the order system automatically" in official
assert "refunded assets can be checked in your account" in official
affected = {pair for pair in PAIRS if f"{pair}/BCH" in official and f"{pair}/BCH" in legacy_text}
assert affected == {"CET", "ETH", "LTC", "XRP"}

cessation = text_from_html((ROOT / "platform-cessation.body").read_bytes())
assert "Starting from September 29, 2026" in cessation
assert "All spot trading services will cease, and the platform will cancel all unexecuted spot orders" in cessation
assert "businesses related to the CoinEx exchange platform" in cessation
assert "CoinEx Wallet and CoinEx Vault" in cessation
catalog = {}
for asset in PAIRS:
    rows = receipts[f"kaiko-{asset.lower()}-bch-catalog"]["coinex"]
    if not rows:
        assert asset == "BTC"
        catalog[asset + "/BCH"] = {"catalogue_entry": None}
        continue
    assert len(rows) == 1
    row = rows[0]
    assert row["base_asset"] == asset.lower() and row["quote_asset"] == "bch"
    assert row["exchange_code"] == "cnex" and row["class"] == "spot"
    start = datetime.fromisoformat(row["trade_start_time"])
    end = datetime.fromisoformat(row["trade_end_time"])
    assert int(start.timestamp() * 1000 + 0.5) == row["trade_start_timestamp"]
    assert int(end.timestamp() * 1000 + 0.5) == row["trade_end_timestamp"]
    assert start < end < CUT
    result = {"symbol": row["exchange_pair_code"], "first_provider_trade_utc": row["trade_start_time"],
              "last_provider_trade_utc": row["trade_end_time"], "provider_trade_count": row["trade_count"]}
    if asset in affected:
        result["last_trade_seconds_before_announced_cutoff"] = (CUT - end).total_seconds()
        assert 0 < result["last_trade_seconds_before_announced_cutoff"] < 14 * 60
    else:
        assert end.date().isoformat() == "2021-11-12"
    catalog[asset + "/BCH"] = result
starts = [datetime.fromisoformat(r["first_provider_trade_utc"]) for r in catalog.values() if "symbol" in r]
ends = [datetime.fromisoformat(r["last_provider_trade_utc"]) for r in catalog.values() if "symbol" in r]
assert max(starts).isoformat(timespec="milliseconds") == "2019-04-09T05:49:15.109+00:00"
assert min(ends).isoformat(timespec="milliseconds") == "2021-11-12T06:47:17.602+00:00"

cc_lanes = {k: v for k, v in receipts.items() if k.startswith("cc-") or k in {"cd-ethbch", "cd-ethbtc", "cd-btcusd-coinbase"}}
for record in cc_lanes.values():
    body = json.loads((ROOT / record["file"]).read_bytes())
    assert body["Data"] == {} and body["Err"]["http_status_code"] == record["http"] == 401
    assert "API key required" in body["Err"]["message"]
assert len({v["sha256"] for v in cc_lanes.values()}) == 1

report = {
    "id": 831,
    "title": "CoinEx published spot delisting boundary and synchronized market catalogue",
    "coverage": [[831, "Pending · Official BCH delisting and six CoinEx market histories mapped",
                  "CoinEx scheduled the ETH/BCH, CET/BCH, LTC/BCH and XRP/BCH cutoff for 08:00 UTC on May 9, 2023 and provided for automatic cancellation of unexecuted orders. Kaiko records the last trade for each 3–14 minutes before the cutoff and ends DASH/BCH and EOS/BCH in November 2021. CoinDesk's historical candle endpoints required access. Original settings, warmup bars, synchronized tape and executable closes remain unverified."]],
    "results": [],
    "metrics": [],
    "original_source": {
        "pinned_listing": "https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/RSI%E7%BB%9F%E8%AE%A1%E5%A5%97%E5%88%A9%E7%AD%96%E7%95%A5.md",
        "sha256": PIN, "original_publication": "https://www.fmz.com/strategy/157366", "original_publication_sha256": PUBLISHER,
        "market_keys": [asset + "_BCH" for asset in PAIRS], "minimum_records": 51,
        "poll_clock": "A processor runs synchronously for each FMZ exchanges item in its configured order. Each work pass reads account, ticker, depth and records sequentially. The 1 s regular pause and 120 s order waits delay later lanes. RSI and ATR use the last returned bar, so the adapter's handling of a forming bar affects decision timing.",
        "historical_effect": "An order sent after 07:58:00 UTC would reach its earliest 120 s source status poll after the scheduled 08:00 UTC cutoff. A limit exit's market fallback cannot execute on the cut venue after the cutoff. The issuer's pending-order refund releases reserves and supplies no sale of previously held inventory.",
        "earliest_order_sent_with_poll_at_cutoff_utc": (CUT - timedelta(seconds=120)).isoformat(),
        "configuration": "The publisher describes configurable timeframes, venues and pairs. The actual array order, candle period, starting holdings and binding of the published example remain unverified.",
    },
    "official_2023_bch_delisting": {
        "effective_utc": CUT.isoformat(),
        "covered_source_markets": sorted(asset + "/BCH" for asset in affected),
        "lifecycle": "CoinEx scheduled trading termination, automatic cancellation and release of reserved assets for remaining unexecuted orders, and withdrawal of remaining AMM liquidity.",
        "receipts": {key: receipts[key] for key in ("notice-official-new", "notice-official-api")},
    },
    "catalogue": {
        "venue_code": "cnex",
        "markets": catalog,
        "intersection_of_six_provider_range_envelopes": [max(starts).isoformat(), min(ends).isoformat()],
        "limitations": "Range endpoints and trade counts per instrument. Actual continuity, matching top of book and the author configuration require separate evidence. The BTC/BCH catalogue query returned no row for CoinEx. Inverse BCH/BTC is a different instrument.",
        "receipts": {key: value for key, value in receipts.items() if key.startswith("kaiko-")},
    },
    "public_warmup_access": {
        "coindesk_crypto_compare": cc_lanes,
        "interpretation": "The identical access responses, including the cross-venue Coinbase control, establish an unauthenticated access boundary. This probe yielded no exact pre-May or May candles and supplies no instrument retention finding.",
    },
    "official_2026_platform_scope": {
        "exchange_spot_service_cessation_date_as_published": "2026-09-29",
        "exchange_platform_closure_date_as_published": "2026-12-22",
        "scope": "The issuer's global English CoinEx.com site describes its exchange platform. Section III says all spot trading services will cease, and section VII defines the scope with CoinEx Wallet and CoinEx Vault as separate operations. This explains why an apparently major ticker cannot be presumed a live control following the published cutoff. It establishes neither 2023 historical retention nor the cause of the endpoint status.",
        "receipt": receipts["platform-cessation"],
    },
    "remaining": "Recover the authored venue, timeframe and market configuration and date-matched native warmup, causal trades and quote-side depth, market filters and fees, and filled order lifecycles. Use the published cancellation cutoff if testing a lane near May 9, 2023."
}
encoded = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
name = "round109-coinex831-issuer-and-archives.json"
(ROOT / name).write_bytes(encoded)
print(digest(encoded), name)
