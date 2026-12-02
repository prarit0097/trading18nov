from decimal import Decimal
import json

from verify_archive import (END, HOUR, PRIOR, ROOT, START, dated_high_low, sha,
                            source_boundary, verified_receipts)
from verify_precision import compare, read_decimal


def read(name):
    return json.loads((ROOT / name).read_bytes())


def receipt(name):
    return {"file": name, "sha256": sha(ROOT / name)}


def main():
    raw_name = "archive-probe.json"
    decimal_probe = "archive-precision-probe.json"
    decimal_report = "fmz-raw-decimal-overlap.json"
    alternatives = "alternate-archive-probe.json"
    official_name = "okx-official-probe.json"
    first_pass = read("strategy-643-archive-boundary.json")
    precise = read(decimal_report)
    assert precise["source_receipt_sha256"] == sha(ROOT / decimal_probe)
    raw = verified_receipts(ROOT / raw_name)
    decimals = verified_receipts(ROOT / decimal_probe)
    official = verified_receipts(ROOT / official_name)
    archived = json.loads(PRIOR.read_bytes())
    alternate_results = {}
    alternates = {item["symbol"]: item for item in read(alternatives)["requests"] if item["label"] == "okx-dated"}
    assert len(alternates) == 6 and all("timed out" in item["error"] for item in alternates.values())
    aq = {item["label"]: {} for item in read(alternatives)["requests"]}
    for item in read(alternatives)["requests"]:
        if "file" in item:
            assert item["sha256"] == sha(ROOT / item["file"])
            assert item["bytes"] == (ROOT / item["file"]).stat().st_size
            aq[item["label"]][item["symbol"]] = item
    routes = dict(precise["rolling_symbols"])
    for asset in ("BTC", "ETH"):
        alternate_symbol = f"{asset}_USD.next_quarter"
        alternate_warmup, metadata = read_decimal(aq["fmz-next-quarter-warmup"][alternate_symbol], START, END)
        alternate_overlap, metadata_overlap = read_decimal(aq["fmz-next-quarter-overlap"][alternate_symbol], END, END + 24 * HOUR)
        assert metadata == metadata_overlap and len(alternate_warmup) == 51 and len(alternate_overlap) == 24
        step = Decimal("0.1") if asset == "BTC" else Decimal("0.01")
        scores = {}
        for expiry in ("200605", "200612", "200626"):
            symbol = f"{asset}-USD-{expiry}"
            exact = dated_high_low(symbol, archived["exact_venues"][symbol]["tape"])
            scores[symbol] = compare(alternate_overlap, exact, step)
        alternate_results[alternate_symbol] = {
            "response_metadata_alias": metadata["alias"],
            "warmup_hour_count": len(alternate_warmup),
            "dated_24_hour_comparisons": scores,
        }
        if asset == "BTC":
            week = f"{asset}_USD.next_week"
            week_warmup, _ = read_decimal(decimals["fmz-raw-warmup", week], START, END)
            week_overlap, _ = read_decimal(decimals["fmz-raw-overlap", week], END, END + 24 * HOUR)
            assert alternate_warmup == week_warmup and alternate_overlap == week_overlap
            alternate_results[alternate_symbol]["same_51_warmup_and_24_overlap_ohlc_as"] = week
        routes[alternate_symbol] = alternate_results[alternate_symbol]
    official_statuses = {}
    for (label, symbol), result in official.items():
        payload = json.loads((ROOT / result["file"]).read_bytes())
        assert result["status"] == 200
        assert payload["code"] == ("0" if label == "okx-official-control" else "51001")
        official_statuses[symbol] = {"code": payload["code"], "data_rows": len(payload["data"]),
                                     "url": result["url"], "sha256": result["sha256"]}
    dated_candidates = {}
    for symbol, details in first_pass["contracts"].items():
        asset = symbol.split("-")[0]
        tick = Decimal("0.1") if asset == "BTC" else Decimal("0.01")
        candidates = {}
        for alias, route in routes.items():
            if not alias.startswith(asset + "_"):
                continue
            scores = route["dated_24_hour_comparisons"][symbol]
            worst = max(Decimal(scores[k]) for k in ("max_absolute_high_error", "max_absolute_low_error"))
            if worst <= tick:
                candidates[alias] = scores
        dated_candidates[symbol] = {
            "source_role": details["role"],
            "venue_trade_archive": details["overlap_tape"],
            "candidate_rolling_matches_on_June_1_only": candidates,
            "dated_warmup_proven": False,
        }
    found = [symbol for symbol, candidate in dated_candidates.items()
             if candidate["candidate_rolling_matches_on_June_1_only"]]
    assert len(found) == 5 and "BTC-USD-200612" not in found
    assert alternate_results["ETH_USD.next_quarter"]["dated_24_hour_comparisons"]["ETH-USD-200605"]["matching_truncated_high_and_low"] == 20
    tardis = raw["tardis-warmup-boundary", "BTC-USD-200612"]
    assert tardis["status"] == 401
    report = {
        "id": 643,
        "title": "FMZ Futures_OKX rolling aliases and dated 2020 contract backfill",
        "coverage": [[643, "Pending · incomplete dated BTC/ETH backfill and authored helper",
                      "FMZ returned 51 in-window hourly timestamps per rolling symbol. Comparison with June 1, 2020 trades found five of six maturities on that day, sometimes under a different role; none of the tested aliases matched BTC-USD-200612. The May 29–31 dated tapes and original Botvstools/BTC/ETH configuration remain required for exact replay."]],
        "results": [],
        "metrics": [],
        "interval_utc": first_pass["interval_utc"],
        "source_and_adapter": source_boundary(),
        "historical_eid": "Futures_OKX",
        "market_proof": {
            "raw_ids_returning_no_data": 6,
            "pair_dot_dated_ids_returning_no_data": 6,
            "dated_contract_count": 6,
            "rolling_lanes_with_51_contiguous_exclusive_warmup_hours": len(routes),
            "dated_contracts_with_24_hour_overlap_match_at_fmz_tick": len(found),
            "dated_contracts_with_independently_verified_complete_warmup": 0,
            "dated_contract_with_no_matching_overlap_lane": "BTC-USD-200612",
            "overlap_match_rule": "All 24 highs and lows are within one tick of exact dated exchange-time trade prices. Matching counts after decimal truncation are reported separately.",
            "rolling_metadata": {alias: route["response_metadata_alias"] for alias, route in routes.items()},
            "scope": "June 1 overlap identifies likely input markets for that day. Before June 1, rolling symbols have only nominal timestamps and later-expiry response metadata. Exact date-matched bars are required to independently verify the 51-hour warmup.",
        },
        "dated_candidates": dated_candidates,
        "next_quarter_checks": alternate_results,
        "direct_okx_api": official_statuses,
        "anonymous_tardis_exact_trade": tardis,
        "evidence_receipts": {name: receipt(name) for name in (raw_name, decimal_probe, decimal_report, alternatives, official_name)},
        "links": first_pass["links"] | {
            "okx_history_candles": "https://www.okx.com/docs-v5/en/#order-book-trading-market-data-get-candlesticks-history",
            "pinned_strategy": "https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/OKEx%E8%B7%A8%E6%9C%9F%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5.md",
        },
        "replay_run": False,
    }
    output = ROOT / "nonpine-round106-643-fmz-archive-boundary.json"
    output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    print(output.name, sha(output))
    for symbol, item in dated_candidates.items():
        print(symbol, list(item["candidate_rolling_matches_on_June_1_only"]))
    for symbol, result in official_statuses.items():
        print(symbol, result["code"], result["data_rows"])


if __name__ == "__main__":
    main()

