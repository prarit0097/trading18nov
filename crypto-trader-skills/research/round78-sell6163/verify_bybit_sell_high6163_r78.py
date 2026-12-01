"""Reproduce Bybit Sell High terminal reconstruction from captured public evidence."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

D = Decimal
DAYS = ("2026-02-27", "2026-02-28", "2026-03-01", "2026-03-02", "2026-03-03", "2026-03-04")
SOURCE_REPORT = "bybit-sell-high-6163-round78-evidence.json"


def stamp(timestamp):
    return int(datetime.fromisoformat(timestamp).timestamp() * 1000)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def decimalize(value):
    if isinstance(value, dict):
        return {key: decimalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [decimalize(item) for item in value]
    return str(value) if isinstance(value, D) else value


def load_prints(file, start, end):
    buckets = defaultdict(list)
    previous = None
    with gzip.open(file, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            when = int(row["timestamp"])
            if start <= when < end:
                key = when, int(row["id"])
                assert previous is None or previous < key
                previous = key
                buckets[(when // 60_000) * 60_000].append((D(row["price"]), D(row["volume"]), row["id"], when))
    return buckets


def summarize(buckets):
    trades = [trade for rows in buckets for trade in rows]
    ps = [p for p, _, _, _ in trades]
    vol = sum(v for _, v, _, _ in trades)
    turnover = sum(p * v for p, v, _, _ in trades)
    assert len(trades) == len({identifier for _, _, identifier, _ in trades})
    return {
        "trade_count": len(trades),
        "low": min(ps),
        "high": max(ps),
        "print_mean": sum(ps) / len(trades),
        "print_vwap": turnover / vol,
        "base_volume": vol,
        "quote_volume": turnover,
    }


def one_window(root, day):
    infile = root / f"MNTUSDT_{day}.csv.gz"
    candlefile = root / f"mnt-candles-{day}.json"
    begin = stamp(f"{day}T07:30:00+00:00")
    end = stamp(f"{day}T08:00:00+00:00")
    bars = load_prints(infile, begin - 120_000, end + 60_000)
    response = read_json(candlefile)
    assert response["retCode"] == 0
    assert response["result"]["symbol"] == "MNTUSDT"
    klines = {int(row[0]): tuple(map(D, row[1:])) for row in response["result"]["list"]}
    times = list(range(begin - 60_000, end + 60_000, 60_000))
    assert sorted(klines) == list(bars)[1:] == times
    previous_close = bars[begin - 120_000][-1][0]
    mismatched_first_trade = 0
    close_batch_ties = 0
    for minute in times:
        observed = bars[minute]
        op, hi, lo, cl, vol, quote = klines[minute]
        prices = [p for p, _, _, _ in observed]
        assert op == prices[0] or previous_close == op
        assert hi == max([op, *prices]) and lo == min([op, *prices])
        assert cl in [price for price, _, _, ts in observed if ts == observed[-1][-1]]
        close_batch_ties += int(cl != prices[-1])
        assert vol == sum(v for _, v, _, _ in observed)
        assert quote == sum(p * v for p, v, _, _ in observed)
        mismatched_first_trade += int(op != prices[0])
        previous_close = cl
    stats = summarize(bars[t] for t in range(begin, end, 60_000))
    return {
        "day": day,
        "spot_archive_url": f"https://public.bybit.com/spot/MNTUSDT/{infile.name}",
        "spot_archive_sha256": digest(infile),
        "market_api_url": f"https://api.bybit.com/v5/market/kline?category=spot&symbol=MNTUSDT&interval=1&start={begin-60_000}&end={end+59_999}&limit=100",
        "captured_response_sha256": digest(candlefile),
        "oracle_window_utc": [f"{day}T07:30:00Z", f"{day}T08:00:00Z"],
        "closed_klines": 30,
        "boundary_minutes_checked": 2,
        "candle_open_different_from_first_print_and_equal_to_previous_close": mismatched_first_trade,
        "candle_close_matches_a_different_trade_at_the_final_print_millisecond": close_batch_ties,
        "raw_spot": stats,
    }


def opening_minute(root, day, time):
    minute = stamp(f"{day}T{time}:00+00:00")
    stats = summarize(load_prints(root / f"MNTUSDT_{day}.csv.gz", minute, minute + 60_000).values())
    return {"minute_utc": f"{day}T{time}:00Z", **stats}


def matching_maturity(windows, displayed, after_day):
    choices = [x["day"] for x in windows if x["day"] > after_day and x["raw_spot"]["low"] <= displayed <= x["raw_spot"]["high"]]
    assert len(choices) == 1, choices
    return choices[0]


def march_case(root, windows):
    base, strike, apr, settlement = D("898.662940"), D("0.6500"), D("0.4023"), D("0.6669")
    as_reported_next = D("584.3455")
    assert matching_maturity(windows, settlement, "2026-03-02") == "2026-03-03"
    window = next(x for x in windows if x["day"] == "2026-03-03")
    assert window["raw_spot"]["print_mean"].quantize(D("0.0001")) == settlement
    assert window["raw_spot"]["low"] > strike
    gross_conversion = base * strike
    one_day_coupon = gross_conversion * apr / D(365)
    eight_hour_coupon = one_day_coupon / 3
    modeled_terminal = gross_conversion + eight_hour_coupon
    sensitivity = gross_conversion * D("0.0001") / D(365) / 3
    assert modeled_terminal.quantize(D("0.0001")) == as_reported_next
    assert (gross_conversion + one_day_coupon).quantize(D("0.0001")) != as_reported_next
    min_display, max_display = as_reported_next - D("0.00005"), as_reported_next + D("0.00005")
    lower_duration_hours = 24 * D(365) * (min_display / gross_conversion - 1) / (apr + D("0.00005"))
    upper_duration_hours = 24 * D(365) * (max_display / gross_conversion - 1) / (apr - D("0.00005"))
    assert lower_duration_hours < 8 < upper_duration_hours
    mark_hold = base * settlement
    opening = opening_minute(root, "2026-03-02", "12:10")
    mark0_min, mark0_max = base * opening["low"], base * opening["high"]
    return {
        "order_display_time_utc": "2026-03-02T12:10:58Z",
        "settlement_day_market_crosscheck": "2026-03-03",
        "expected_reference_close_utc": "2026-03-03T08:00:00Z",
        "displayed_principal_mnt": base,
        "displayed_target_usdt_per_mnt": strike,
        "displayed_apr_pct": apr * 100,
        "displayed_duration": "<1 Day",
        "displayed_settlement_price": settlement,
        "displayed_destination": "Funding",
        "conversion_branch": "USDT",
        "observed_next_subscription": {
            "time_utc": "2026-03-03T08:23:17Z",
            "direction": "Buy Low",
            "principal_usdt": as_reported_next,
            "strike_usdt_per_mnt": D("0.6400"),
            "apr_pct": D("77.11"),
            "settlement_price_usdt_per_mnt": D("0.6813"),
        },
        "conditional_cashflow": {
            "strike_conversion_principal_usdt": gross_conversion,
            "eight_hour_simple_coupon_usdt": eight_hour_coupon,
            "eight_hour_maturity_usdt": modeled_terminal,
            "eight_hour_maturity_with_apr_rounding_sensitivity_usdt": [modeled_terminal - sensitivity, modeled_terminal + sensitivity],
            "one_day_maturity_usdt": gross_conversion + one_day_coupon,
            "next_principal_minus_modeled_eight_hour_maturity_usdt": as_reported_next - modeled_terminal,
            "hours_implied_if_next_principal_equals_the_entire_previous_payout": [lower_duration_hours, upper_duration_hours],
            "held_mnt_marked_at_published_settlement_usdt": mark_hold,
            "gain_vs_holding_usdt": modeled_terminal - mark_hold,
            "return_vs_holding_fraction": modeled_terminal / mark_hold - 1,
            "one_day_upper_maturity_edge_vs_holding_usdt": gross_conversion + one_day_coupon - mark_hold,
            "opening_venue_trade_minute": opening,
            "modeled_terminal_gain_over_opening_spot_inventory_mark_usdt_range": [modeled_terminal - mark0_max, modeled_terminal - mark0_min],
            "booked_usdt_proceeds": None,
            "booked_separate_fee_usdt": None,
        },
        "causal_scope": "Timing and amount are consistent with an eight-hour Sell High result redeployed in the next Buy Low row. A direct funding ledger, authenticated account environment and cash source or linkage to that following subscription are unavailable.",
    }


def february_case(root, windows):
    base, strike, settlement = D("896.473410"), D("0.6600"), D("0.6186")
    assert matching_maturity(windows, settlement, "2026-02-27") == "2026-02-28"
    window = next(x for x in windows if x["day"] == "2026-02-28")
    assert window["raw_spot"]["high"] < strike
    opening = opening_minute(root, "2026-02-27", "08:20")
    return {
        "order_display_time_utc": "2026-02-27T08:20:15Z",
        "settlement_day_market_crosscheck": "2026-02-28",
        "expected_reference_close_utc": "2026-02-28T08:00:00Z",
        "displayed_principal_mnt": base,
        "displayed_target_usdt_per_mnt": strike,
        "displayed_duration": "<1 Day",
        "displayed_settlement_price": settlement,
        "displayed_destination": "Funding",
        "vip_only_marker": True,
        "conversion_branch": "MNT",
        "full_apr_pct": None,
        "mark_of_subscribed_principal_at_published_settlement_usdt": base * settlement,
        "opening_venue_trade_minute": opening,
        "change_in_principal_mark_without_coupon_usdt_bounds": [base * (settlement - opening["high"]), base * (settlement - opening["low"])],
        "booked_mnt_proceeds": None,
        "scope_limit": "APR is cropped. Independent prints verify the nearby reference branch, but neither the exact official price sampling nor any payout amount is derived.",
    }


def older_btc_case(btc):
    raw = btc / "spot-BTC-20231215.csv.gz"
    with gzip.open(raw, "rt", newline="", encoding="utf-8") as stream:
        rows = csv.DictReader(stream)
        start = stamp("2023-12-15T07:30:00+00:00")
        end = stamp("2023-12-15T08:00:00+00:00")
        prices = []
        for row in rows:
            if start <= int(row["timestamp"]) < end:
                prices.append(D(row["price"]))
    assert len(prices) == 1942 and min(prices) == D("42616.15")
    assert max(prices) == D("42702.99")
    base, strike, apr = D("0.00015000"), D(42500), D("0.8919")
    payout = base * strike * (1 + apr * D(3) / D(365))
    hold = [base * min(prices), base * max(prices)]
    return {
        "displayed_order_utc_to_minute": "2023-12-11T08:41:00Z",
        "displayed_settlement_utc_to_minute": "2023-12-15T07:59:00Z",
        "order_principal_btc": base,
        "order_apr_pct": apr * 100,
        "order_strike_usdt": strike,
        "order_term_days": 3,
        "published_initial_estimate_btc": D("0.00015109"),
        "auto_reinvest": False,
        "settlement_asset_in_venue_market_model": "USDT",
        "raw_production_spot_window_trade_count": len(prices),
        "raw_spot_window_low_high": [min(prices), max(prices)],
        "source_url": "https://public.bybit.com/spot/BTCUSDT/BTCUSDT_2023-12-15.csv.gz",
        "source_sha256": digest(raw),
        "formula_after_conversion_gross_usdt": payout,
        "hold_inventory_mark_usdt_range": hold,
        "modeled_edge_vs_holding_usdt_before_unverified_costs_range": [payout - hold[1], payout - hold[0]],
        "published_payout": None,
    }


def build(root, buy, btc):
    previous = read_json(buy / "bybit-buy-low-6162-round78-evidence.json")
    guide = previous["sources"]["publisher_guide"]
    public_images = previous["sources"]["publisher_asset_bytes"]
    for source_key, filename in [("history_and_mnt_control", "guide-09.png"), ("active_app_ticket", "guide-17.png")]:
        assert digest(buy / filename) == public_images[source_key]["sha256"]
    assert digest(buy / "help2026.html") == guide["sha256"]
    assert digest(buy / "current-dual-terms.pdf") == previous["sources"]["issuer_dual_asset_legal_terms"]["sha256"]
    windows = [one_window(root, day) for day in DAYS]
    archived = read_json(root / "wayback-seek-market-terms.json")
    faq_path = root / "archive-Dual-Asset-Mining-FAQ-20260304.html"
    faq_identifier = next(r["source"] for r in archived if r and r.get("filename") == faq_path.name)
    intro_path = root / "archive-Introduction-to-Dual-Asset-20260304.html"
    intro_identifier = next(r["source"] for r in archived if r and r.get("filename") == intro_path.name)
    return decimalize({
        "strategy_id": 6163,
        "strategy": "Bybit Dual Asset Sell High",
        "status": "Pending",
        "scope": "Observed two historical MNT settlement-price records and their inferred settlement branch, one linked-amount witness and conditional terminal economics. Prior dated BTC active-order diagnostic kept separate. No scored BTC or ETH settlement.",
        "sources": {
            "issuer_current_guide": guide,
            "issuer_desktop_mnt_history_asset": public_images["history_and_mnt_control"],
            "issuer_app_full_march_rate_asset": public_images["active_app_ticket"],
            "issuer_current_terms": previous["sources"]["issuer_dual_asset_legal_terms"],
            "issuer_current_earn_product": "https://www.bybit.com/en/earn/dual-asset-mining/",
            "issuer_fee_and_apr_terms_scope": "July 22 2026 terms disclose no current separate subscription or redemption fee, with the pre-effective outcomes preserved. Earlier booked fees remain unobserved. The payout matching exercise uses the eight-hour, stated-rate, zero-deduction case.",
            "archived_faq": {"url": faq_identifier, "report_date": "2026-04-10", "sha256": digest(faq_path), "finding": "Describes 07:30ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Å“08:00 UTC Bybit spot reference. Does not document a March-specific MNT accrual duration."},
            "archived_intro": {"url": intro_identifier, "report_date": "2024-09-24", "sha256": digest(intro_path)},
            "prior_btc_active_order_image": {"url": "https://www.bybithelp.com/en-US/servlet/rtaImage?eid=ka0J1000000L8k6&feoid=00N5g00000dTTNB&refid=0EM5g00000666Lc", "sha256": digest(btc / "guide-0EM5g00000666Lc.jpg")},
        },
        "production_mnt_settlement_candidacy": windows,
        "dated_2026_mnt_sell_high_conversion_case": march_case(root, windows),
        "dated_2026_mnt_sell_high_nonconversion_case": february_case(root, windows),
        "earlier_exact_btc_variant_existing_round66": older_btc_case(btc),
        "other_reviewed_source_leads": [
            {"url": "https://www.bybit.kz/en-KAZ/learn/bybit-earn/what-is-bybit-dual-asset-mining", "result": "Localized older page shows the already catalogued three-day BTC Sell High active row with timestamps redacted and no settlement."},
            {"url": "https://www.youtube.com/watch?v=fSLQi0MyVUc&t=1110s", "result": "Public walkthrough storyboard shows a quote/earnings draft during the Sell High example. The available public frames do not provide a reliably legible settlement receipt."},
            {"url": "https://www.youtube.com/watch?v=puxq5gFo8ro", "result": "Public tutorial explains spot scenarios and shows quote rows. No attributable completed Sell High receipt was recovered from the sampled storyboard."},
            {"url": "https://www.reddit.com/r/Bybit/comments/pw6n83", "result": "An older generation of the product is described with a different ETH reference and 10:00 UTC clock. A textual user amount without a complete expiring order cannot calibrate the modern Sell High model."},
        ],
        "limitations": [
            "The terminal branch is inferred from the issuer-published settlement prices and documented strike mechanics. The production spot ranges are independent checks, and the exact exchange oracle's sampling is unpublished.",
            "The current support artwork comes from a testnet public media host. Matching dated production spot quotes and later same-currency subscription are useful corroboration, and the account environment and private cash ledger remain unverified.",
            "MNT settlement observations provide distinct dates and both economic branches. They do not close the requested BTC or ETH settled evidence gap.",
            "The implied duration corroborates current 8/24 documentation under the specific matching hypothesis. The statement of next principal alone cannot establish precise realized payout, costs or reinvestment linkage.",
            "There are no closed verified strategy-trade metrics, no capital-path drawdown and no probability estimate in this report.",
        ],
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_directory", type=Path)
    parser.add_argument("--buy-input", type=Path)
    parser.add_argument("--older-btc-input", type=Path)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    root = args.input_directory.resolve()
    buy = args.buy_input or root.parent / "buy6162"
    btc = args.older_btc_input or root.parents[1] / "round66" / "dual6162"
    result = build(root, buy, btc)
    file = root / SOURCE_REPORT
    if args.build:
        file.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    else:
        assert result == read_json(file), "Previously sealed results differ"
    c = result["dated_2026_mnt_sell_high_conversion_case"]["conditional_cashflow"]
    print(f"R78 #6163 PASS {len(result['production_mnt_settlement_candidacy'])} windows; modeled MNT proceeds {c['eight_hour_maturity_usdt']}; BTC/ETH credit remains pending")
    print(digest(file))


if __name__ == "__main__":
    main()
