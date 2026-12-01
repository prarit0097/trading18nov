from datetime import date, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
BASENAME = "nonpine-round68-okx-fixed-coupon-6165-6166"
INDEX_API = "https://tr.okx.com/api/v5/market/history-index-candles"
TERMS = "https://www.okx.com/en-us/help/fixed-coupon-product-terms"
SOURCE_CAMPAIGN = "https://www.okx.com/zh-hant/campaigns/vipfcn"
SOURCE_CAMPAIGN_IMAGE = "https://static.okx.com/cdn/oksupport/common/Group_1410079743__6_.b665f4ccab3acf.png"
COMPARISON_IMAGE = "https://static.okx.com/cdn/oksupport/common/%E6%88%AA%E5%9C%96%202026-05-12%20%E4%B8%8A%E5%8D%8811.f3586305c88651.32"
START = date(2026, 5, 19)
MATURITY = START + timedelta(days=28)
CAPITAL = D("100000")
APR = D("0.10")
OBSERVATIONS = [START + timedelta(days=i) for i in range(29)]
WEEKLY_KO = [START + timedelta(days=i) for i in (7, 14, 21, 28)]
COUPON_28D = CAPITAL * APR * 28 / 365
COUPON_28D_PER_RATE_PCT = CAPITAL * D(".01") * 28 / 365


def load(path):
    return json.loads((ROOT / path).read_bytes())


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def bounds(day):
    archive = f"archive/btc-usdt-{day}.json"
    raw = load(archive)
    assert raw["code"] == "0"
    rows = sorted(raw["data"], key=lambda row: int(row[0]))
    end = int(datetime.fromisoformat(f"{day}T08:00:00+00:00").timestamp() * 1000)
    assert len(rows) == 31 and all(row[-1] == "1" for row in rows)
    assert [int(row[0]) for row in rows] == list(range(end - 30 * 60_000, end + 1, 60_000))
    for _, op, hi, lo, close, _ in rows:
        assert D(lo) <= min(D(op), D(close)) <= max(D(op), D(close)) <= D(hi)
    end_boundary = D(rows[-1][1])
    lo = min([end_boundary, *(D(row[3]) for row in rows[:-1])])
    hi = max([end_boundary, *(D(row[2]) for row in rows[:-1])])
    return {
        "utc_date": str(day),
        "index": "BTC-USDT",
        "range": [str(lo), str(hi)],
        "confirmed_candles_excluding_boundary": 30,
        "source": INDEX_API + f"?instId=BTC-USDT&bar=1m&after={end + 60_000}&before={end - 31 * 60_000}&limit=40",
        "response_sha256": digest(archive),
    }


index = {day: bounds(day) for day in OBSERVATIONS}

def at(day):
    return tuple(map(D, index[day]["range"]))


def quant_range(values, pct):
    return tuple(value * D(pct) for value in values)


def convert(strike_bounds):
    low, high = at(MATURITY)
    strike_low, strike_high = strike_bounds
    return (
        (CAPITAL / strike_high, CAPITAL / strike_low),
        (CAPITAL * low / strike_high, CAPITAL * high / strike_low),
    )


def decimal_strings(value):
    if isinstance(value, D):
        return str(value)
    if isinstance(value, (tuple, list)):
        return [decimal_strings(v) for v in value]
    if isinstance(value, dict):
        return {k: decimal_strings(v) for k, v in value.items()}
    return value


def kiwi(barrier):
    low, high = barrier
    possible = [str(day) for day in OBSERVATIONS[1:] if at(day)[0] <= high]
    certain = [str(day) for day in OBSERVATIONS[1:] if at(day)[1] <= low]
    return {
        "first_possible_observation_date": possible[0] if possible else None,
        "first_certain_observation_date": certain[0] if certain else None,
    }


def fc_autocall(strike, ko):
    assert max(at(day)[1] for day in WEEKLY_KO) < ko[0]
    assert at(MATURITY)[1] < strike[0]
    amount, principal_mark = convert(strike)
    return {
        "strike": strike,
        "knock_out_threshold": ko,
        "weekly_knock_out": False,
        "terminal_branch": "BTC principal delivery and 4 fixed coupons in subscription currency",
        "modeled_btc_delivery": amount,
        "interval_usdt_mark_of_btc_principal": principal_mark,
        "usdt_coupons": COUPON_28D,
        "gross_usdt_marked_terminal_profit_interval": tuple(m + COUPON_28D - CAPITAL for m in principal_mark),
        "fee_and_net_result": None,
    }


def fc_ki_diagnostic(strike, barrier, ko=None):
    path = kiwi(barrier)
    if ko is not None:
        assert max(at(day)[1] for day in WEEKLY_KO) < ko[0]
    if path["first_certain_observation_date"]:
        assert at(MATURITY)[1] < strike[0]
        amount, mark = convert(strike)
        settlement = {"modeled_btc_delivery": amount, "terminal_settlement_currency": "BTC", "terminal_usdt_principal_mark": mark}
    else:
        assert path["first_possible_observation_date"] is None
        settlement = {"retained_USDT": CAPITAL, "terminal_settlement_currency": "USDT", "terminal_usdt_principal_mark": (CAPITAL, CAPITAL)}
    return {
        "strike": strike,
        "knock_in_threshold": barrier,
        "knock_out_threshold": ko,
        "weekly_knock_out": False if ko is not None else None,
        **path,
        **settlement,
        "coupon_payment_count": 4,
        "coupon_usdt_per_percentage_point_annual_rate": COUPON_28D_PER_RATE_PCT,
        "coupon_rate": None,
        "gross_usdt_marked_principal_profit_before_coupon": tuple(x - CAPITAL for x in settlement["terminal_usdt_principal_mark"]),
        "observed_realized_profit_and_drawdown": None,
    }


daily = load("daily-BTC-USDT.json")
assert len(daily["data"]) == 195 and all(row[-1] == "1" for row in daily["data"])
highest = max(D(row[2]) for row in daily["data"])
assert highest == D("87397.5") < D("90000")
assert at(START) == (D("77130.9"), D("77280.7"))
assert at(MATURITY) == (D("66304.1"), D("66427.9"))
original_ki = fc_ki_diagnostic((D("81000"),) * 2, (D("63000"),) * 2)
assert original_ki["first_possible_observation_date"] == "2026-06-05"
assert original_ki["first_certain_observation_date"] == "2026-06-06"
slot = at(START)
coverage = [
    [6165, "Pending · published OKX knock-in terms and official index sensitivity, dated order missing", "OKX defines exact BTC example barriers and observation convention. The bounded market diagnostic checks all 28 daily windows, but coupon, accepted trade date, fees and actual settlement are still unavailable. Absolute and market-normalized illustration branches differ."],
    [6166, "Pending · published OKX weekly autocallable BTC illustration replayed, dated order missing", "OKX campaign specifies 10% APR, four weekly observations, 85,500 strike and 99,000 call. Official market replay settles the illustration but the campaign is explicitly illustrative, issued amounts and fees are unavailable, and its 90,000 reference does not match observed BTC index highs in the retrieved period."],
]
report = {
    "coverage": coverage,
    "results": [],
    "actual_trade_evidence": "No public accepted order or credited settlement was recovered. No case is counted as a tested settlement or assigned workbook P&L, wins, returns or drawdown.",
    "sources": {
        "legal_product_terms": TERMS,
        "legal_australian_conversion_examples": "https://www.okx.com/en-au/help/fixed-coupon-product-terms-au",
        "official_launch_2026_05_07": "https://www.okx.com/en-us/help/okx-otc-structured-products-now-live",
        "venue_vip_otc_faq": "https://www.okx.com/en-gb/help/okx-otc-structured-products-faq",
        "legal_master_terms": "https://www.okx.com/help/structured-products-subscription-terms",
        "venue_vip_fcn_campaign": SOURCE_CAMPAIGN,
        "campaign_fcn_illustration_official_asset": {"url": SOURCE_CAMPAIGN_IMAGE, "sha256": digest("campaign-fcn-static.okx.com.png"), "server_last_modified_utc": "2026-05-18T08:27:00Z", "status": "The metadata date belongs to the current original static image, so the exact campaign page publication timestamp and first tradable subscription remain unverified."},
        "campaign_comparison_assumptions_asset": {"url": COMPARISON_IMAGE, "sha256": digest("campaign-returns-static.png"), "server_last_modified_utc": "2026-05-12T03:37:57Z", "substance": "A separate graphic on the same campaign uses an illustrative 100,000 USDT starting amount and 10% estimated coupon. Referral incentives and card rebates are irrelevant to FCN contract cashflows."},
        "venue_index_api": "https://www.okx.com/docs-v5/en/#rest-api-market-data-get-index-candlesticks-history",
    },
    "archive_checks": {
        "archive_name": "Internet Archive exact public route / source asset capture index",
        "result": "No 200 snapshots returned for the queried campaign routes, the current legal terms path or the exact content-addressed FCN image under either host.",
        "locally_hashed_CDX_results": {p.name:digest(p.name) for p in sorted(ROOT.glob("*-cdx.json"))},
    },
    "diagnostic_scope": {
        "hypothetical_reference_window": str(START),
        "selection": "First complete stated standard observation window after the FCN image Last-Modified timestamp. The pre-specified anchor is for a reproducible market-data stress test and does not establish actual contract dates.",
        "assumed_maturity_date": str(MATURITY),
        "index_observation_window_utc": "07:30 through 08:00 on each assumed schedule date",
        "weekly_KO_coupon_dates": list(map(str, WEEKLY_KO)),
        "daily_KI_slots": [str(day) for day in OBSERVATIONS[1:]],
        "index_bound": "Minimum observed candle low and maximum observed high of all 30 whole minutes plus the exact 08:00 boundary candle open. Any average of observations inside this interval remains within the reported range. No equal-rate sampling assumption.",
        "global_daily_index_from_2026_05_19_through_2026_11_29": {"confirmed_days": len(daily["data"]), "highest_BTC_USDT_index_high": str(highest), "source_response_sha256": digest("daily-BTC-USDT.json")},
        "hypothetical_principal_usdt": str(CAPITAL),
    },
    "index_context": list(index.values()),
    "illustrative_payoff_only": {
        "6165": {
            "published_reference_price": "90000",
            "published_example": "Scenario B bullish strike 90% of reference, daily downside KI 70% of reference, four weeks, weekly coupons. The 100,000 USDT normalized amount is borrowed from Scenario A / campaign comparison and is not a binding Scenario B amount.",
            "absolute_published_barriers": original_ki,
            "normalized_to_observed_reference_bounds": fc_ki_diagnostic(quant_range(slot, ".90"), quant_range(slot, ".70")),
        },
        "6166": {
            "published_reference_price": "90000",
            "published_coupon_rate_fraction": str(APR),
            "published_campaign_example": "Four calendar weeks, weekly coupons and calls, 95% maturity strike, 110% call. The publisher example describes a KO-only payoff. The legal Scenario D KI+KO model is reported separately because it lacks a published coupon.",
            "absolute_campaign_specification": fc_autocall((D("85500"),) * 2, (D("99000"),) * 2),
            "normalized_campaign_ratio_sensitivity": fc_autocall(quant_range(slot, ".95"), quant_range(slot, "1.10")),
            "absolute_legal_KI_plus_KO_scenario_D": fc_ki_diagnostic((D("81000"),) * 2, (D("63000"),) * 2, (D("117000"),) * 2),
            "normalized_legal_KI_plus_KO_scenario_D": fc_ki_diagnostic(quant_range(slot, ".90"), quant_range(slot, ".70"), quant_range(slot, "1.30")),
        },
    },
    "valuation_limits": "Terminal conversion is valued within the exact source window bounds. No executed spot sale, tax, secondary market price, pre-expiry drawdown or actual assessed fee can be inferred. Venue terms and campaign differ in strike equality wording. All illustrated terminal comparisons are strictly below strike, so the boundary difference cannot alter these outputs.",
}
report = decimal_strings(report)
path = ROOT / (BASENAME + ".json")
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
companion = ROOT / (BASENAME + "-workbook.json")
companion.write_text(json.dumps({"coverage": coverage, "results": [], "source_report": {"path": path.name, "sha256": digest(path.name)}}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for p in (path, companion):
    print(p.name, digest(p.name))
for key, obj in report["illustrative_payoff_only"]["6166"].items():
    if isinstance(obj, dict) and "gross_usdt_marked_terminal_profit_interval" in obj:
        print(key, obj["gross_usdt_marked_terminal_profit_interval"])
