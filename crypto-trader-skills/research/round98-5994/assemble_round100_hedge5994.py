from pathlib import Path
from hashlib import sha256
import json

directory = Path(__file__).resolve().parent
inputs = ("preregistration.md", "replay_hedge5994.py", "verify_round100_hedge5994.py", "source-replay.json", "independent-replay.json")
native = json.loads((directory / "source-replay.json").read_bytes())
independent = json.loads((directory / "independent-replay.json").read_bytes())
assert [r["date"] for r in native["replays"]] == [r["date"] for r in independent]
assert sum(r["verified_fills"] for r in independent) == 4
assert sum(r["verified_funding_events"] for r in independent) == 9
assert sum(r["verified_closed_adjustments"] for r in independent) == 0
assert all(r["censored"] is None and r["eligible_tick_count"] == 1439 for r in native["replays"])
assert sum(r["usable_ticks"] for r in independent) == 4221
assert abs(float(independent[1]["maximum_buy_gap_btc"]) - 0.0007951859445172252) < 1e-16
report = {
    "coverage": [[5994,
        "Pending · four additional BTC hedge fills and sub-lot unwind boundary verified",
        "Unchanged pinned startup and value-mode Hedge with the publisher BTC inventory admitted four modeled sells on three preregistered BTC sessions. The sole additional 0.001 BTC sale left July at −1.501 BTC. The largest source buy gap was 0.00079519 BTC, below one lot. An independent public quote and funding replay matched all four fills and nine funding rows. No return-to-anchor adjustment closed. Published Bybit testnet inventory and original closing behavior remain unavailable."]],
    "results": [],
    "pinned_commit": native["pinned_commit"],
    "fixed_configuration": {
        "hedge": {"connector": "binance_perpetual", "pair": "BTC-USDT", "mode": "ONEWAY",
            "initial_position_btc": "-1", "fixture_entry_usdt": "95",
            "fixture_collateral_usdt": "100000", "leverage": 25},
        "monitored_spot_balances_btc": {"kucoin": "1", "binance": ".5"},
        "value_mode": True, "hedge_ratio": "1", "hedge_interval_seconds": 60,
        "slippage_fraction": ".02", "offsets": "0", "source_min_trade_size": "0",
        "external_filter_min_notional_usdt": "50",
        "receipt_latency_us": 100000, "maximum_receipt_age_us": 5000000,
        "regular_usdt_futures_taker_fee_fraction": ".0005"
    },
    "public_sources": {
        "strategy": "https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy/hedge/hedge.py",
        "startup": "https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy/hedge/start.py",
        "fixture": "https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/test/hummingbot/strategy/hedge/test_hedge.py",
        "quotes": "https://docs.tardis.dev/downloadable-csv-files",
        "fee": "https://www.binance.com/en/vip-institutional-services",
        "funding": "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History"
    },
    "reproduction_file_sha256": {name: sha256((directory / name).read_bytes()).hexdigest() for name in inputs},
    "source_replay": native,
    "independent_replay": independent,
    "limitations": [
        "Historical exchange-stream quotes support modeled liquidity at the collector-receipt cut. Recorded quotes are not actual order receipts or guarantees of fill under live latency, queue, impact or market interruption.",
        "The October 2026 precision snapshot postdates the three replay sessions. The named regular-user fee is a model, not an account-specific dated charge. The replay assumes no change in the quoted BTC-USDT precision.",
        "Three June, July and August sessions are day-level independent runs with the identical fixture. A first admitted fill establishes an anchor and no cross-session continuity is inferred. One additional July sell accrued 0.0053408701603020159 USDT in modeled funding and incurred a 0.02892330 USDT fee, with its offsetting buy still open at the day boundary.",
        "The seeded 95 USDT entry and 100,000 USDT collateral are from the publisher tests. This replay declares a modeled margin constraint and does not report historical account margin, whole-portfolio P&L or drawdown. No closed adjustment is available for net-return or closed drawdown scoring.",
        "The published Bybit testnet YAML has different connectors and no portfolio balances. No actual deployment fill, spot inventory history, or Bybit testnet P&L was verified."
    ],
}
out = directory / "nonpine-round100-hummingbot-hedge-5994-btc-rebalance-boundary.json"
out.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)+"\n", encoding="utf-8", newline="\n")
print(sha256(out.read_bytes()).hexdigest(), out.name)

