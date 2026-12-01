"""Assemble source and public quote evidence for the remaining FMZ #39 execution case."""

from collections import Counter
from datetime import UTC, datetime
from fractions import Fraction
from hashlib import file_digest
from pathlib import Path
import json

ROOT = Path(__file__).parent
SHARED = ROOT.parent.parent / "round57" / "fmz30"


def load(name):
    return json.loads((ROOT / name).read_bytes())


def digest(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def raw_file(key):
    date, venue, symbol = key.split("/")
    if date == "2021-09-01" and venue in ("binance", "huobi") and symbol == "BTCUSDT":
        return SHARED / f"{venue}-quotes.csv.gz"
    return ROOT / f"{date}-{venue}-{symbol}-quotes.csv.gz"


def main():
    base = load("quote-screen.json")
    expanded = load("supplemental-screen.json")
    auth = base["source"]
    assert auth == expanded["source"]
    assert digest(ROOT / "39.md") == auth["md_sha256"]
    assert digest(ROOT / "author.html") == auth["html_sha256"]
    source_check = load("verified39-native.json")
    assert source_check["native_replay_sha256"] == digest(ROOT / "native39-first.json") == digest(ROOT / "native39-repeat.json")
    assert source_check["verifier_sha256"] == digest(ROOT / "verify39.py")
    source_native = load("native39-first.json")
    assert source_native["orderIntent"] is None
    assert source_native["source_sha256"] == auth["js_sha256"]
    assert source_native["source_polls"] == source_check["independent_no_trigger_polls"] == 172795

    inputs = {}
    for evidence in (base, expanded):
        for key, metadata in evidence["quote_inputs"].items():
            if "sha256" in metadata:
                file = raw_file(key)
                assert digest(file) == metadata["sha256"]
                assert file.stat().st_size == metadata["bytes"]
                if key in inputs:
                    assert inputs[key]["sha256"] == metadata["sha256"]
            inputs[key] = metadata
    all_attempts = base["routes"] + expanded["routes"]
    scanned = [item for item in all_attempts if item["status"] == "scanned"]
    days = Counter(r["day"] for r in scanned)
    routes = {(r["day"], tuple(tuple(p) for p in r["legs"])) for r in scanned}
    assert len(routes) == len(scanned) == 56
    assert len(days) == 4 and sum("sha256" in v for v in inputs.values()) == 48
    total_polls = sum(r["usable_polls"] for r in scanned)
    assert total_polls == 9676398
    assert all(r["threshold_polls"] == [0, 0] for r in scanned)

    gaps = []
    for scan, scale in ((base, 10**8), (expanded, expanded["fixed_price_atoms"])):
        for route in scan["routes"]:
            if route["status"] == "scanned":
                for direction, quote in enumerate(route["gaps"]):
                    gap = Fraction(quote["numerator"], quote["denominator"] * scale)
                    assert gap <= Fraction(7, 10000)
                    gaps.append((gap, route, direction, quote))
    biggest, route, direction, witness = max(gaps, key=lambda item: item[0])

    result = {
        "schema": "fmz_original_spot_triangle_causal_quote_diagnostic_v1",
        "coverage": [[
            39,
            "Pending - original spot triangle execution",
            "Unchanged source replayed for 172,795 captured-quote polls. Across 56 compatible route-days and 9,676,398 usable 500ms route-polls, no route reached the fixed 0.0007 BTC/ETH trigger. The three-order execution branch and fees-adjusted performance remain unmeasured."
        ]],
        "results": [],
        "source": {
            **auth,
            "pinned_markdown": "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/60%E8%A1%8C%E4%B8%89%E8%A7%92%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%E6%95%99%E5%AD%A6.md",
            "example": "Separate A venue ETH/BTC hedged by ETH/USDT and BTC/USDT on one B/C spot account.",
            "deployment": "The author example fixes the pair structure without naming venue IDs, original balances or a backtest date.",
            "author_program": {
                "interval_ms": 500,
                "strict_gap_btc_per_eth": 0.0007,
                "base_eth_amount": 0.1,
                "market_slide_multiplier": 1,
                "tasks": [["Sell", "Buy", "Sell"], ["Buy", "Sell", "Buy"]],
                "market_order_boundary": "FMZ Go dispatches all three market orders before waiting. Spot market buys are quote sized and sells are base sized.",
                "wallet_and_pnl_boundary": "B and C share a physical USDT wallet on the named configuration. Author LogProfit adds the two account views. An economically correct execution ledger must account for the shared assets once."
            }
        },
        "historical_evidence": {
            "complete_route_days": len(routes),
            "complete_route_days_per_date": dict(days),
            "missing_route_days_due_to_missing_early_bitfinex_archive": len(all_attempts) - len(scanned),
            "usable_route_polls": total_polls,
            "strict_threshold_polls_both_directions": [0, 0],
            "datasets_verified_against_quoted_hashes": sum("sha256" in x for x in inputs.values()),
            "largest_observed_executable_side_gap_btc_per_eth": float(biggest),
            "largest_observed_gap_witness": {
                "day": route["day"], "legs": route["legs"],
                "direction": ["sell direct", "buy direct"][direction],
                "utc": datetime.fromtimestamp(witness["receipt_time_us"] / 1000000, UTC).isoformat(),
                "capture_ages_us": witness["ages_us"],
            },
            "native_sample": {
                "market": "Huobi ETH/BTC plus Binance ETH/USDT and BTC/USDT, 2021-09-01 UTC",
                "seed": "Huobi 1 ETH and 0.5 BTC. Binance shared 1 ETH, 0.5 BTC and 5,000 USDT.",
                "valid_range": "Start at the first usable three-feed poll, with zero modeled extra request latency.",
                "no_order_intents": True,
                "bounds": source_native["cutoff"],
                "twin_no_network_VM_runs": True,
                **source_check
            },
            "scope_limit": "Route-polls share captures across many comparisons. The no-order result pertains to the four public sample dates. A score requires time-ordered spot depth, executable quantities, exchange market rules, actual simulated order legs and a shared-wallet fee ledger after a valid trigger."
        },
        "market_sources": [
            "https://docs.tardis.dev/downloadable-csv-files/overview",
            "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
            "https://docs.tardis.dev/historical-data-details/poloniex"
        ],
        "fmz_execution_sources": [
            "https://www.fmz.com/syntax-guide/fun/threads/exchange.go",
            "https://www.fmz.com/syntax-guide/fun/trade/exchange.buy",
            "https://www.fmz.com/syntax-guide/fun/trade/exchange.sell"
        ],
        "archived_quote_inputs": inputs,
        "reproduction_sha256": {f:digest(ROOT / f) for f in ("screen39.py", "supplemental39.py",
                       "quote-screen.json", "supplemental-screen.json", "stage_probe39.py",
                       "probe39.cjs", "native39_job.json.gz", "native39-first.json", "native39-repeat.json",
                       "verify39.py", "verified39-native.json", Path(__file__).name)}
    }
    output = ROOT / "fmz-native-round58-39-spot-triangle.json"
    output.write_text(json.dumps(result, ensure_ascii=True,indent=2) + "\n", encoding="utf8", newline="\n")
    print(output.name, digest(output), len(routes), total_polls, float(biggest))

if __name__ == "__main__":
    main()
