"""Verify Luxor's published settled 2024 bitcoin hashprice cash-difference leg."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

D = Decimal
START, END = date(2024, 9, 1), date(2025, 1, 1)
DAYS = [START + timedelta(days=n) for n in range((END - START).days)]
TRADE_DATE = "2024-08-09"
PH = D(16)
FIXED = D("0.0007")
DISPLAYED_NOTIONAL = D("1.3664")
DISPLAYED_GAIN = D("0.06362368")
SATOSHI = D("0.00000001")
NAME = "luxor-settled-contract-6175-round79-evidence.json"
BASE = "https://docs.luxor.tech"
INDEX = "https://data.hashrateindex.com/hi-api/hashrateindex/hashprice?span=5Y&currency=BTC&hashunit=PHS&bucket="
COIN_METRICS = "https://raw.githubusercontent.com/coinmetrics/data/master/csv/btc.csv"
MEMPOOL = "https://mempool.space/api/v1/mining/difficulty-adjustments/3y"
HISTORY = {
    "2024-12-31": ("0.00057997", "-0.00060015", "0.00384096"),
    "2024-12-30": ("0.00058150", "-0.00059250", "0.00379200"),
    "2024-12-29": ("0.00058563", "-0.00057185", "0.00365984"),
    "2024-12-28": ("0.00058698", "-0.00056510", "0.00361664"),
    "2024-12-27": ("0.00058853", "-0.00055735", "0.00356704"),
    "2024-12-26": ("0.00058893", "-0.00055535", "0.00355424"),
    "2024-12-25": ("0.00059070", "-0.00054650", "0.00349760"),
    "2024-12-24": ("0.00059368", "-0.00053160", "0.00340224"),
    "2024-12-23": ("0.00059085", "-0.00054575", "0.00349280"),
    "2024-12-22": ("0.00059044", "-0.00054780", "0.00350592"),
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf8"), parse_float=D)


def source(root, filename, url):
    return {"url": url, "filename_in_capture": filename, "sha256": sha(root / filename)}


def encode(value):
    if isinstance(value, D):
        return str(value)
    raise TypeError(type(value).__name__)


def series(root):
    closes = {
        r["timestamp"]: D(r["price"])
        for r in load_json(root / "btc-phs-5y-1D.json")["data"]
        if str(START) <= r["timestamp"] < str(END)
    }
    checkpoints = {
        r["timestamp"]: D(r["price"])
        for r in load_json(root / "btc-phs-5y-6H.json")["data"]
        if str(START) <= r["timestamp"] < str(END)
    }
    assert sorted(closes) == [f"{d}T00:00:00Z" for d in DAYS]
    assert sorted(checkpoints) == [f"{d}T{hour}:00:00Z" for d in DAYS for hour in ("00", "06", "12", "18")]
    daily = {str(d): closes[f"{d}T00:00:00Z"] for d in DAYS}
    assert all(p == p.quantize(SATOSHI) for p in daily.values())
    s = defaultdict(list)
    for stamp, price in sorted(checkpoints.items()):
        s[stamp[:10]].append(price)
    chunks = {day: sum(prices) / 4 for day, prices in s.items()}
    assert max(abs(chunks[d] - daily[d]) for d in daily) < 3*SATOSHI
    for day, data in HISTORY.items():
        rate, long_gain, short_gain = map(D, data)
        assert daily[day] == rate
        assert D(5) * (rate - FIXED) == long_gain
        assert D(32) * (FIXED - rate) == short_gain
    return daily, chunks


def independent_chain(root, daily):
    with (root / "cm-public.csv").open(encoding="utf8", newline="") as stream:
        onchain = {
            r["time"]: (int(r["BlkCnt"]), D(r["FeeTotNtv"]))
            for r in csv.DictReader(stream)
            if str(START) <= r["time"] < str(END)
        }
    assert sorted(onchain) == list(daily)
    diffs = sorted((row[0], row[1], D(row[2])) for row in load_json(root / "network-difficulty-adjustments.json"))
    gate = date(1970, 1, 1)
    network_estimates = {}
    for day in DAYS:
        start = (day-gate).days*86400
        end = start+86400
        blocks, fees = onchain[str(day)]
        ratio = D("3.125") + fees / blocks
        timed = [(max(0, min(b, end) - max(a, start)), diff)
                 for (a, _, diff), (b, _, _) in zip(diffs, diffs[1:]) if b > start and a < end]
        assert sum(t for t, _ in timed) == 86400
        network_estimates[str(day)] = sum(ratio * D(10**15) * seconds / (diff * D(2**32)) for seconds, diff in timed)
    official = sum(PH*(FIXED-h) for h in daily.values())
    estimated = sum(PH*(FIXED-h) for h in network_estimates.values())
    assert estimated > 0 and abs(estimated-official) < D("0.0005")
    return {
        "days": len(network_estimates),
        "independent_chain_driver_approx_short_cash_pnl_btc": estimated,
        "difference_from_official_pnl_btc": estimated - official,
        "max_abs_daily_network_approx_rate_error": max(abs(network_estimates[d]-daily[d]) for d in daily),
        "avg_signed_daily_network_approx_rate_error": sum(network_estimates[d]-daily[d] for d in daily)/len(daily),
        "method": "Daily on-chain mean fees per block times official 3.125 BTC subsidy and UTC difficulty-epoch exposure using 2^32 expected hashes per unit difficulty. The independently sourced chain series does not model the issuer's 15-second capture/144-block moving-average windows exactly. Never used for booked cashflow.",
    }


def pnl_series(daily):
    pnl, peak, low, dd = (D(0),) * 4
    peak_at = "Pre-settlement zero reference"
    dd_from, dd_to, bottom_at = None, None, None
    rows = []
    monthly = defaultdict(lambda: D(0))
    for day, index in daily.items():
        delta = PH * (FIXED - index)
        pnl += delta
        if pnl >= peak:
            peak, peak_at = pnl, day
        if pnl < low:
            low, bottom_at = pnl, day
        if peak-pnl > dd:
            dd = peak-pnl
            dd_from, dd_to = peak_at, day
        monthly[day[:7]] += delta
        rows.append([day, index, delta, pnl])
    notional = PH*FIXED*len(daily)
    assert (notional, pnl) == (DISPLAYED_NOTIONAL, DISPLAYED_GAIN)
    return {
        "daily_fixing_count": len(daily),
        "gross_btc_expired_gain": pnl,
        "signed_actual_administrative_fees_btc": None,
        "verified_all_in_net_gain_btc": None,
        "fixed_contract_notional_btc": notional,
        "aggregate_index_gross_mark_of_equal_hashrate_btc": notional-pnl,
        "average_index_daily_rate_btc_per_ph": sum(daily.values()) / len(daily),
        "latest_official_index_value_btc_per_ph_day": daily[str(DAYS[-1])],
        "gross_gain_to_fixed_notional_fraction": pnl/notional,
        "gross_break_even_flat_cost_bps_of_fixed_notional": pnl/notional*10000,
        "daily_cashflow_peak_to_trough_drawdown_btc": dd,
        "daily_cashflow_dd_start_bucket_utc": dd_from,
        "daily_cashflow_dd_end_bucket_utc": dd_to,
        "daily_cashflow_drawdown_divided_by_notional_fraction": dd/notional,
        "lowest_cashflow_cumulative_btc": low,
        "lowest_cashflow_cumulative_bucket_utc": bottom_at,
        "marked_account_drawdown_fraction": None,
        "hypothetical_index_matched_mining_plus_short_btc_before_costs": notional,
        "monthly_gross_cash_settlement_btc": dict(monthly),
        "daily_cashflow_csv_columns": ["Index UTC interval start date", "BTC / PH / day", "seller cash difference BTC", "seller cumulative cash difference BTC"],
        "daily": rows,
    }


def build(root):
    daily, six = series(root)
    payload = pnl_series(daily)
    published_order_book = (root/"book.md").read_text(encoding="utf8")
    api = (root/"api-contract-details.md").read_text(encoding="utf8")
    template = '**type** ("STANDARD" | "UPFRONT")'
    assert "available for both deliverable and non-deliverable" in published_order_book
    assert template in api and "**expired_gain_loss**" in api
    return {
        "strategy_id": 6175,
        "strategy": "Luxor Non-Deliverable Bitcoin Hashrate Forward Hedge",
        "classification": "One issuer-displayed settled BTC forward cash-difference leg, exactly reconciled to documented rates and matched independent network controls. Specific standalone NDF and all-in costs unresolved.",
        "sources": {
            "issuer_contract_description": source(root,"contracts-page.md",BASE+"/platform/derivatives/getting-started/contracts.md"),
            "issuer_settled_contract_example": source(root,"specific-contract.png",BASE+"/images/specific-contract.png"),
            "issuer_contracts_list": source(root,"contracts-screen.png",BASE+"/images/contracts.png"),
            "issuer_ten_daily_confirmation_ref_rates": source(root,"position-overview.png",BASE+"/images/position-overview.png"),
            "issuer_ndf_terms": source(root,"ndf.md",BASE+"/platform/derivatives/luxor-contract-and-market-details/luxors-nondeliverable-bitcoin-hashrate-forward.md"),
            "issuer_df_terms": source(root,"df.md",BASE+"/platform/derivatives/luxor-contract-and-market-details/luxors-deliverable-bitcoin-hashrate-forward.md"),
            "issuer_order_book": source(root,"book.md",BASE+"/platform/derivatives/getting-started/order-book.md"),
            "issuer_contract_details_api_schema_only": source(root,"api-contract-details.md",BASE+"/platform/api/derivatives/get-contract-details.md"),
            "issuer_payments_api_schema_only": source(root,"api-payments.md",BASE+"/platform/api/derivatives/get-payments.md"),
            "issuer_older_launch_and_contract_structure": source(root,"luxor-forward-launch-2023.html","https://hashrateindex.com/blog/luxor-now-offers-deliverable-forward-contracts-with-upfront-and-fixed-payment-options/"),
            "issuer_daily_btc_rates": source(root,"btc-phs-5y-1D.json",INDEX+"1D"),
            "issuer_six_hour_btc_rates": source(root,"btc-phs-5y-6H.json",INDEX+"6H"),
            "independent_bitcoin_network_fee_and_block_counts": source(root,"cm-public.csv",COIN_METRICS),
            "independent_bitcoin_network_difficulty_epochs": source(root,"network-difficulty-adjustments.json",MEMPOOL),
            "dated_public_2024_different_deliverable_confirmation": "https://www.sec.gov/Archives/edgar/data/1829311/000168316824008555/bitmine_ex1013.htm",
            "issuer_fee_and_spread_scope_example": "https://hashrateindex.com/blog/luxor-hashrate-lookback-series-may-2025/",
        },
        "one_settled_case": {
            "displayed_status": "Settled",
            "published_trade_date": TRADE_DATE,
            "published_terms_start_inclusive_utc": str(START),
            "published_terms_end_inclusive_utc": str(DAYS[-1]),
            "last_utc_measurement_window_stop_exclusive": str(END),
            "published_contract_days": len(daily),
            "published_type": "STANDARD",
            "side": "Sell",
            "denomination": "BTC",
            "fixed_rate_btc_per_ph_day": FIXED,
            "daily_hashrate_ph": PH,
            "displayed_notional_btc": DISPLAYED_NOTIONAL,
            "displayed_expired_gain_loss_btc": DISPLAYED_GAIN,
            "displayed_latest_daily_btc_rate": D("0.00057997"),
            "contract_screenshot_context": "Issuer Contracts documentation labels this a settled example. It gives the term September 1 to December 31, 2024 and no disclosure of the overall account or pool ledger.",
            "list_date_precision": "The aggregate screenshot lists two matching 16 PH/s rates on August 31 start date. The detailed screenshot and exactly matched 122-day formula are authoritative for this one case. Adding August 31 gives a different P&L and treating both rows as one total would double it.",
            "confirmed_no_delivery_obligation_for_this_leg": None,
            "authenticated_wallet_cash_credit": None,
        },
        "official_cashflow": payload,
        "time_bucket_crosscheck": {
            "six_hour_buckets": 4*len(daily),
            "daily_rates_crosschecked_against_six_hour_mean_within_three_sats": len(daily),
            "daily_rates_matching_six_hour_mean_after_satoshi_rounding": sum(six[d].quantize(SATOSHI) == daily[d] for d in daily),
            "max_abs_daily_mean_diff": max(abs(six[d]-daily[d]) for d in daily),
            "six_hour_resolution_inferred_case_gain_btc": sum(PH*(FIXED-h) for h in six.values()),
            "publisher_screenshot_independent_views_exact_daily_rates_and_signed_gain_rows": len(HISTORY),
            "note": "This validates the published price path across two frequencies and a second displayed view. Exact report uses official 8-place daily fixings. Individual daily cash settlements belong to one trade.",
        },
        "independent_chain_rate_check": independent_chain(root,daily),
        "scope_boundaries": [
            "The precise digital evidence covers a cash price-difference leg. The interface API exposes STANDARD and UPFRONT only. Issuer references confirm standard pricing can occur on either deliverable or non-deliverable contracts, and older issuer documentation clearly distinguishes those payment and delivery choices. The first-party screenshot could represent a standalone NDF or the price hedge on another position structure.",
            "The historical screenshot's expired gain equals the exact sum of unadjusted differences. Actual collateral, lending costs, withdrawal, fees, any separate physical delivery, and mining operation realized returns are unknown.",
            "The monetary drawdown is based on the cumulative daily cash differences from zero. Its fraction uses notional and is not a measured equity or margin drawdown. No analytical conclusion is drawn about fee-adjusted strategy win rate or future performance.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_directory", type=Path)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    r = build(args.input_directory)
    content = json.dumps(r, ensure_ascii=False, indent=2, default=encode) + "\n"
    output = args.input_directory / NAME
    if args.build:
        output.write_text(content, encoding="utf8", newline="\n")
    else:
        assert output.read_text(encoding="utf8") == content, "Unexpected capture or report change"
    print(f"PASS 122 official UTC fixings and 10 rate and P&L crosschecks; P&L {r['official_cashflow']['gross_btc_expired_gain']} BTC; cash DD {r['official_cashflow']['daily_cashflow_peak_to_trough_drawdown_btc']} BTC")
    print(sha(output))


if __name__ == "__main__":
    main()
