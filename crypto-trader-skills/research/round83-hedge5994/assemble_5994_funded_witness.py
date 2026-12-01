from argparse import ArgumentParser
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path


REPORT = "nonpine-round83-hummingbot-hedge-5994-funded-witness.json"
SOURCE = "3351adad0a09f6a57a202219d3e52fe794672421"
BASE = f"https://github.com/hummingbot/hummingbot/blob/{SOURCE}/"
FEES_SOURCE = "hummingbot/connector/derivative/binance_perpetual/binance_perpetual_utils.py"
FEE_HASH = "edeccb992fa6f33ec6665760c55cde007afa512d1df3fbf6bc2ef038ce13f941"


def build(folder):
    runs = []
    for label in ("sep", "oct", "nov"):
        path = folder / f"{label}-source-settlement.json"
        observed = json.loads(path.read_bytes())
        assert observed["processed_minute_ticks"] == 1439
        assert observed["stop_reason"] == "end_of_market_day_open_seed_or_increment"
        assert observed["failed_acceptance"] is None
        assert len(observed["funding_payments"]) == 2
        expected_positions = {"sep": ("-1.501", 2), "oct": ("-1.501", 2), "nov": ("-1.500", 1)}
        end, fill_count = expected_positions[label]
        assert observed["terminal_signed_qty"] == end
        records = observed["observed_modelled_hedge_fills"]
        assert len(records) == fill_count and all(r["side"] == "SELL" for r in records)
        assert D(observed["minimum_model_margin_excess_quote"]) > 0
        assert observed["first_admitted_anchor_qty"] == "-1.500"
        observed["reference_run_sha256"] = sha256(path.read_bytes()).hexdigest()
        runs.append(observed)
    fees = (folder / FEES_SOURCE.rsplit("/", 1)[-1]).read_bytes()
    assert sha256(fees).hexdigest() == FEE_HASH
    assert b'taker_percent_fee_decimal=Decimal("0.0004")' in fees
    return {
        "coverage": [[5994, "Pending · funded hedge replay retained terminal exposure",
            "Pinned V1 hedge code replayed with the author's named starting inventory against three matched Binance futures/Binance spot/KuCoin sessions. The model admits five sell fills at causal capacity and accrues dated funding. No buy, return-to-anchor adjustment cycle or full close occurred. Published Bybit testnet configuration lacks an inventory history, cash ledger and original closing behavior."]],
        "results": [],
        "strategy_id": 5994,
        "source_revision": SOURCE,
        "starting_funded_fixture": {
            "kucoin_spot_btc": "1", "binance_spot_btc": "0.5", "binance_perpetual_btcusdt_signed_btc": "-1",
            "perpetual_entry_basis_usdt": "95", "perpetual_collateral_cash_usdt": "100000",
            "value_mode": True, "position_mode": "ONEWAY", "leverage": 25, "ratio": "1", "interval_seconds": 60,
            "price_buffer_fraction": "0.02",
            "limitations": "Original published unit-test quantities. The spot holdings, collateral and seeded futures basis are hypothetical; no author's portfolio history is asserted. The pinned revision is applied retrospectively.",
        },
        "replay": {
            "days": ["2026-09-01", "2026-10-01", "2026-11-01"],
            "arrival_latency_ms": 100, "first_clock_seconds_after_utc_date_open": 60,
            "stop": "First source-generated signed quantity return to initial post-entry anchor after at least one more fill, or 23:59 UTC if still open. No external flatten or spot transactions injected.",
            "model": "Exact source executes strategy decisions in the existing offline named-connector host. Sell and buy fills are modeled at bid and ask at order arrival, using only preceding local receipts and enough visible quantity. Cash and a conservative ask-based collateral check are modeled. No live fills or exchange account actions occur.",
            "venue_rules": "Observed lot step 0.001 BTC and price tick 0.10 USDT from the archived October 31 disclosure. The public April 14 2026 venue notice sets the 50 USDT minimum across the tested windows. Earlier exact-day exchangeInfo captures and actual account eligibility remain unavailable.",
            "funding": "Official BTCUSDT historical mark and rate at each settlement. Wallet delta is relative to the seeded -1 BTC. The midnight payment precedes the replay. The other two funding marks are applied at their reported millisecond times; all fills avoid the settlement adjacency window.",
            "fees": "Binance's disclosed 5 bps regular taker tariff is the primary modeled fee. The pinned Hummingbot estimator's 4 bps is a sensitivity. No assumed VIP or BNB reduction.",
            "not_scored": "Open-ask marks and peak-to-trough changes in sampled mark are diagnostic. They exclude the primary spot inventory and pre-seeded -1 BTC economic exposure. None gives a closed-trade observation, actual win rate or modelled full portfolio equity.",
        },
        "sources": {
            "strategy": BASE + "hummingbot/strategy/hedge/hedge.py",
            "startup": BASE + "hummingbot/strategy/hedge/start.py",
            "authored_test": BASE + "test/hummingbot/strategy/hedge/test_hedge.py",
            "authored_bybit_yaml": BASE + "test/hummingbot/strategy/hedge/test_config.yml",
            "hummingbot_manual": "https://hummingbot.org/strategies/v1-strategies/hedge/",
            "pinned_fee_estimator": BASE + FEES_SOURCE,
            "pinned_fee_estimator_sha256": FEE_HASH,
            "binance_regular_usdm_trading_fee": "https://www.binance.com/en/vip-institutional-services",
            "binance_2026_minimum_notional_notice": "https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc",
            "binance_usdm_rules": "https://www.binance.com/en-KZ/futures/trading-parameters/perpetual",
            "funding_history_schema": "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
            "market_data_schema": "https://docs.tardis.dev/downloadable-csv-files/data-types#quotes",
        },
        "scenarios": runs,
    }


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output = args.folder / REPORT
    body = (json.dumps(build(args.folder), ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if args.write:
        output.write_bytes(body)
    else:
        assert output.read_bytes() == body
    print(f"Checked primary reference runs and exact companion bytes. SHA-256 {sha256(body).hexdigest()}")
