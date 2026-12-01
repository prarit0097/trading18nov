"""Reproduce Round 78 evidence from local copies of declared public Bybit files."""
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
GUIDE = "https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Dual-Asset"
GUIDE_INDEXES = {
    3: "web_preview",
    5: "web_confirm",
    6: "web_success",
    7: "active_estimated_aggregate",
    8: "active_holdings",
    9: "history_and_mnt_control",
    12: "same_date_adjacent_offer_preview",
    15: "app_success",
    16: "active_app_estimate",
    17: "active_app_ticket",
}
PDF = "https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf"
REPORT = "bybit-buy-low-6162-round78-evidence.json"


def epoch(iso):
    return int(datetime.fromisoformat(iso).timestamp()) * 1000


def hashfile(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def readjson(path):
    return json.loads(path.read_text(encoding="utf-8"))


def candles(root, key, host):
    j = readjson(root / f"{key}-{host}.json")
    assert j["retCode"] == 0
    return {int(row[0]): row[1:] for row in j["result"]["list"]}


def trades(root, name, start, end):
    result = defaultdict(list)
    previous = None
    with gzip.open(root / name, "rt", encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            stamp = int(row["timestamp"])
            if start <= stamp < end:
                ident = stamp, int(row["id"])
                assert previous is None or previous < ident
                previous = ident
                result[(stamp // 60_000) * 60_000].append(
                    (D(row["price"]), D(row["volume"]), row["id"])
                )
    return dict(result)


def trade_statistics(bars):
    bars = tuple(bars)
    prices = [price for bar in bars for price, _, _ in bar]
    volumes = [volume for bar in bars for _, volume, _ in bar]
    ids = [trade_id for bar in bars for _, _, trade_id in bar]
    assert len(prices) == len(set(ids))
    quote = sum(price * volume for price, volume in zip(prices, volumes))
    return {
        "print_count": len(prices),
        "low": str(min(prices)),
        "high": str(max(prices)),
        "base_volume": str(sum(volumes)),
        "quote_volume": str(quote),
        "raw_print_mean_diagnostic": str(sum(prices) / len(prices)),
        "raw_vwap_diagnostic": str(quote / sum(volumes)),
    }


def reconciliation(root, start, end):
    archive = trades(root, "spot-20260710.csv.gz", start - 60_000, end + 60_000)
    official = candles(root, "settle", "api.bybit.com")
    assert official == candles(root, "settle", "api.bybitglobal.com")
    assert not candles(root, "settle", "api-testnet.bybit.com")
    assert list(archive) == sorted(official) == list(range(start - 60_000, end + 60_000, 60_000))
    target = D(61000)
    previous = None
    opens_from_previous_close = 0
    highs_from_previous_close = 0
    for stamp in range(start - 60_000, end + 60_000, 60_000):
        bar = archive[stamp]
        prices = [p for p, _, _ in bar]
        official_open, high, low, close, base, quote = map(D, official[stamp])
        assert official_open == prices[0] or previous == official_open
        assert high == max([official_open, *prices])
        assert low == min([official_open, *prices])
        assert close == prices[-1]
        assert base == sum(v for _, v, _ in bar)
        assert quote == sum(p * v for p, v, _ in bar)
        if start <= stamp < end:
            opens_from_previous_close += official_open != prices[0]
            highs_from_previous_close += high != max(prices)
        previous = close
    settlement = trade_statistics(archive[k] for k in range(start, end, 60_000))
    shown_clock_alternative = trade_statistics(
        archive[k] for k in range(start - 60_000, end - 60_000, 60_000)
    )
    for stats in (settlement, shown_clock_alternative):
        assert D(stats["low"]) > target, stats
    market_candle_low = min(D(official[k][2]) for k in range(start, end, 60_000))
    market_candle_high = max(D(official[k][1]) for k in range(start, end, 60_000))
    assert market_candle_low == D(settlement["low"])
    assert market_candle_high == D(settlement["high"])
    return {
        "window_utc": ["2026-07-10T07:30:00Z", "2026-07-10T08:00:00Z"],
        "closed_minute_candles": 30,
        "boundary_minutes_checked": 2,
        "candle_opens_inherit_preceding_close_instead_of_first_raw_print": opens_from_previous_close,
        "candle_high_extends_to_inherited_open": highs_from_previous_close,
        "spot": settlement,
        "alternative_if_window_ended_07_59_instead": shown_clock_alternative,
        "minimum_margin_above_strike_usdt": str(market_candle_low - target),
        "averaging_note": "The documented production spot venue and window exclude conversion regardless of positive in-window weighting. Arithmetic and volume-weighted values describe the print archive only. Exact Bybit settlement sampling and booked reference are unpublished.",
        "testnet_coverage_note": "The public venue testnet spot Kline request returned success with an empty list for this historical window. This does not identify the screenshot account environment.",
    }


def entry_witness(root):
    t1 = epoch("2026-07-09T02:40:00+00:00")
    t2 = epoch("2026-07-09T03:15:00+00:00")
    rows = trades(root, "spot-20260709.csv.gz", t1 - 60_000, t2 + 60_000)
    results = []
    for name, stamp, order in [
        ("entry1", t1, "2026-07-09T02:40:55Z"),
        ("entry2", t2, "2026-07-09T03:15:34Z"),
    ]:
        live = candles(root, name, "api.bybit.com")
        assert live == candles(root, name, "api.bybitglobal.com")
        assert not candles(root, name, "api-testnet.bybit.com")
        on_screen = (D("61898.07"), t1 - 60_000) if name == "entry1" else (D("61835.39"), t2 - 120_000)
        display, printed_minute = on_screen
        context = trade_statistics([rows[printed_minute]])
        assert D(context["low"]) <= display <= D(context["high"]), (name, context, display)
        actual = trade_statistics([rows[stamp]])
        official_open, high, low, close, volume, turnover = map(D, live[stamp])
        assert official_open in (rows[stamp][0][0], rows[stamp - 60_000][-1][0])
        assert low == min(D(actual["low"]), official_open)
        assert high == max(D(actual["high"]), official_open)
        assert close == rows[stamp][-1][0]
        assert volume == D(actual["base_volume"])
        assert turnover == D(actual["quote_volume"])
        results.append(
            {"holdings_display_time_utc": order,
             "published_preview_index_usdt": str(display),
             "preview_minute_tape": context,
             "holding_minute_tape": actual}
        )
    return results


def payout_evidence():
    tickets = []
    for opened, history, apr in [
        ("2026-07-09T02:40:55Z", "2026-07-09T02:40:54Z", D("107.71")),
        ("2026-07-09T03:15:34Z", "2026-07-09T03:15:33Z", D("119.25")),
    ]:
        principal, duration, target = D(100), D(1), D(61000)
        gain = principal * apr / D(100) * duration / D(365)
        sensitivity = principal * D("0.01") / D(100) * duration / D(365)
        tickets.append({
            "holdings_subscription_time_utc": opened,
            "history_subscription_time_utc": history,
            "displayed_holding_state": "Active",
            "effective_holdings_apr_pct": str(apr),
            "term_days": int(duration),
            "principal_usdt": str(principal),
            "strike_usdt": str(target),
            "maturity_displayed_to_minute_utc": "2026-07-10T07:59:00Z",
            "scheduled_payout_ui_to_minute_utc": "2026-07-10T08:29:00Z",
            "modeled_payout_coin": "USDT",
            "modeled_pre_separate_fee_payoff": str(principal + gain),
            "modeled_gross_usdt": str(gain),
            "modeled_usdt_no_separate_product_fee_scenario": str(gain),
            "apr_display_precision_sensitivity_usdt": [str(gain - sensitivity), str(gain + sensitivity)],
            "booked_payout_usdt": None,
            "booked_cost_usdt": None,
        })
    modeled = sum(D(x["modeled_gross_usdt"]) for x in tickets)
    principal = sum(D(x["principal_usdt"]) for x in tickets)
    draft_coupon = D(200) * D("1.8032") / D(365)
    draft_total = D(200) + draft_coupon
    assert draft_coupon.quantize(D("0.0001")) == D("0.9881")
    assert draft_total.quantize(D("0.0001")) == D("200.9881")
    assert int((draft_total / D(61500)) * D(10**8)) == 326809
    assert (draft_coupon / D(61500)).quantize(D("0.00000001")) == D("0.00001607")
    assert int((draft_coupon / D(61500)) * D(10**8)) == 1606
    assert (principal + modeled).quantize(D("0.01")) == D("200.62")
    return {
        "tickets": tickets,
        "coupon_convention": "ACT/365 simple interest over the displayed one-day duration. Elapsed wall time to expiry exceeds 24 hours and is not used. Stay-USDT branch returns principal plus coupon.",
        "adjacent_offer_contemporaneous_check": {
            "draft_time_utc_to_minute": "2026-07-09T02:39:00Z",
            "status": "A different $61,500 target shown as a preview. Excluded from ticket counts.",
            "displayed_principal_usdt": "200",
            "displayed_apr_pct": "180.32",
            "displayed_stay_usdt_total": "200.9881",
            "displayed_stay_usdt_yield": "0.9881",
            "recomputed_usdt_coupon": str(draft_coupon),
            "displayed_convert_btc_total": "0.00326809",
            "displayed_convert_btc_yield": "0.00001606",
            "check": "The totals match the model to 4 USDT or 8 BTC decimals. The BTC total and its interest are consistent with truncation to eight places. This checks day-count and excludes a separate fee from the calculator to shown precision only.",
        },
        "same_expiry_model": {
            "principal_usdt": str(principal),
            "formula_payout_usdt": str(principal + modeled),
            "gross_usdt": str(modeled),
            "no_separate_product_fee_case_usdt": str(modeled),
            "break_even_unobserved_all_in_cost_bp": str(modeled / principal * D(10000)),
            "modeled_closed_cashflow_drawdown_ratio": "0",
            "intraterm_marked_drawdown_ratio": None,
            "positive_formula_ticket_count": len(tickets),
            "independent_maturities": 1,
            "platform_credited_amount_usdt": None,
            "booked_fee_usdt": None,
        },
    }


def build(root):
    asset_urls = readjson(root / "help2026-assets.json")["other_urls"]
    assert len(asset_urls) == 17
    assert all(url.startswith("https://testnet.bybit.com/common-static/") for url in asset_urls)
    sha_images = {
        name: {"url": asset_urls[i - 1], "sha256": hashfile(root / f"guide-{i:02}.png")}
        for i, name in GUIDE_INDEXES.items()
    }
    legal = readjson(root / "category-www.bybit.com.json")
    global_legal = readjson(root / "category-www.bybitglobal.com.json")
    assert legal["result"] == global_legal["result"]
    doc = next(i for i in legal["result"]["item"] if i["name"] == "Dual-Asset-Terms-and-Conditions")
    assert PDF == "https://www.bybit.com" + doc["docLink"]
    assert doc["updateTime"] == "1784713278"
    mnt = trades(root, "MNT-20260304.csv.gz", epoch("2026-03-04T07:30:00+00:00"), epoch("2026-03-04T08:00:00+00:00"))
    mnt_market = trade_statistics(mnt.values())
    assert D(mnt_market["low"]) < D("0.6813") < D(mnt_market["high"])
    assert not candles(root, "control-MNT", "api-testnet.bybit.com")
    return {
        "strategy_id": 6162,
        "strategy": "Bybit Dual Asset Buy Low",
        "classification": "Publisher-authored active BTC order terms plus official historical production spot replay, with an explicitly modeled zero-separate-fee payoff.",
        "market_scope": "Two 100 USDT BTCUSDT subscriptions, both dated July 9 2026, one shared maturity on July 10. Cash outcome and statistical scope are conditional on the pictured terms and documented venue methodology.",
        "sources": {
            "publisher_guide": {"url": GUIDE, "updated": "2026-09-17T10:02:23", "sha256": hashfile(root / "help2026.html")},
            "publisher_asset_bytes": sha_images,
            "issuer_faq": "https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset",
            "issuer_introduction": "https://www.bybit.com/en/help-center/article/Introduction-to-Dual-Asset",
            "issuer_earn_reward_terms": "https://www.bybit.com/en/help-center/article/Differences-Between-Each-Reward-Type",
            "issuer_dual_asset_legal_terms": {
                "url": PDF, "effective_date": "2026-07-22", "sha256": hashfile(root / "current-dual-terms.pdf"),
                "clause_1_6": "Terms apply retroactively to previously held or settled products while preserving outcomes including fees disclosed under the earlier contemporaneous product terms.",
                "clause_7": "Bybit states no current separate subscription or redemption charge, and permits change with disclosure on the product page.",
                "fee_scope": "Current policy and the prior week's same-expiry estimate support the explicitly zero-deduction scenario. An earlier ticket-specific deduction or exceptional adjustment is unobserved.",
            },
            "issuer_kline_api": "https://bybit-exchange.github.io/docs/v5/market/kline",
            "issuer_spot_entry_archive": {"url": "https://public.bybit.com/spot/BTCUSDT/BTCUSDT_2026-07-09.csv.gz", "sha256": hashfile(root / "spot-20260709.csv.gz")},
            "issuer_spot_expiry_archive": {"url": "https://public.bybit.com/spot/BTCUSDT/BTCUSDT_2026-07-10.csv.gz", "sha256": hashfile(root / "spot-20260710.csv.gz")},
            "issuer_spot_out_of_sample_mnt_control_archive": {"url": "https://public.bybit.com/spot/MNTUSDT/MNTUSDT_2026-03-04.csv.gz", "sha256": hashfile(root / "MNT-20260304.csv.gz")},
            "kline_inputs": {p.name: hashfile(p) for p in sorted(root.glob("*-api*.json"))},
        },
        "expiry": reconciliation(root, epoch("2026-07-10T07:30:00+00:00"), epoch("2026-07-10T08:00:00+00:00")),
        "entry_production_spot_corroboration": entry_witness(root),
        "settled_mnt_order_history_control": {
            "screen_order_timestamp_utc": "2026-03-03T08:23:17Z",
            "screen_settlement_price": "0.6813",
            "displayed_duration": "< 1 Day",
            "candidate_production_market_window_utc": ["2026-03-04T07:30:00Z", "2026-03-04T08:00:00Z"],
            "candidate_spot_archive": mnt_market,
            "limit": "Another asset in the same screenshot includes the numeric settlement. Its visible entry time and displayed duration do not identify the exact settlement observation or credited amount, so this is a consistency check and excluded from BTC score.",
        },
        "payoff": payout_evidence(),
        "inference_limits": [
            "The current guide hosts images on testnet.bybit.com. The UI also exposes a separate Demo Trading control and shows the source of the BTC principal as Unified Trading Account. Neither establishes the account environment. Nearby production spot prices match dated displays. Source records do not resolve environment.",
            "The current guide shows one BTC preview at 116.96% APR, a subsequent web success estimate at 119.13%, then 119.25% in active holdings. The second ticket similarly uses 107.71% active holdings, as one may properly choose when reconstructing the displayed exposure. Actual stored precision and booked APR are unavailable.",
            "Neither BTC screenshot shows a completed credit. Formula USDT intake is a scenario and exact actual fees, rounding and payout remain unknown. Presence of a credited MNT row cannot authenticate either BTC entry.",
            "This is one correlated expiry, with no ETH maturity, prospectively defined ticket selection rule, or pre-expiry value series. Results do not estimate expected win probability or deployable wallet performance.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="Directory holding the original public files and report")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    actual = build(args.inputs)
    path = args.inputs / REPORT
    if args.build:
        path.write_text(json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    else:
        assert actual == readjson(path), "Recomputed source evidence differs from the sealed report"
    model = actual["payoff"]["same_expiry_model"]
    print(f"R78 #6162 PASS {actual['expiry']['spot']['print_count']} prints and 30 candles; modeled USDT gross={model['gross_usdt']}; booked payout and fees unknown")
    print(hashfile(path))


if __name__ == "__main__":
    main()
