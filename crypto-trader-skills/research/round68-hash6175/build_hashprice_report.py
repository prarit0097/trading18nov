from datetime import date, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
BASENAME = "nonpine-round68-luxor-hashprice-6175"
CHART = "https://data.hashrateindex.com/bitcoin-compute-data/bitcoin-hashprice-index"
BASE = "https://data.hashrateindex.com/hi-api/hashrateindex/hashprice?span=5Y&currency=USD&hashunit=PHS&bucket="
JANC = "https://hashrateindex.com/blog/january-luxor-hashrate-derivatives-recap/"
POSITION = "https://hashrateindex.com/blog/luxors-position-manager/"
MAY = "https://hashrateindex.com/blog/hashrate-index-roundup-june-4-2023/"
RAW_MAY = "https://web.archive.org/web/20240229154516/https://blog.derivatives.luxor.tech/content/files/2023/05/Weekly-Hashrate-Market-Update--01-May-23-.pdf"
ZERO = D(0)


def digest(name):
    return sha256((ROOT / name).read_bytes()).hexdigest()


def dataset(bucket):
    name = f"usd-phs-5y-{bucket}.json"
    payload = json.loads((ROOT / name).read_bytes(), parse_float=D)
    rows = payload["data"]
    assert len({rec["timestamp"] for rec in rows}) == len(rows)
    assert all(D(rec["price"]) > 0 for rec in rows)
    return rows


def agg(month):
    first = date.fromisoformat(month + "-01")
    after = next_month[month]
    dates = [first + timedelta(days=i) for i in range((after - first).days)]
    utc_ends = {str(day) + "T00:00:00Z" for day in dates}
    rows = sorted((rec for rec in daily if rec["timestamp"] in utc_ends), key=lambda row: row["timestamp"])
    assert len(rows) == len(dates)
    values = [rec["price"] for rec in rows]
    for rec in rows:
        day = rec["timestamp"][:10]
        obs = sorted(by_six_hour[day], key=lambda row: row["timestamp"])
        assert [o["timestamp"][11:13] for o in obs] == ["00", "06", "12", "18"]
        hourly_mean = sum(o["price"] for o in obs) / 4
        rec["difference_vs_unweighted_6h_chart_means"] = rec["price"] - hourly_mean
        assert abs(rec["difference_vs_unweighted_6h_chart_means"]) < D(".01")
    return rows, sum(values) / len(rows)


def projection(spec):
    month, execution_date, unit, source_quote, evidence_type = spec
    observed_days, avg = windows[month]
    sell = ZERO
    buy = ZERO
    peak_buy = ZERO
    peak_sell = ZERO
    dd_buy = ZERO
    dd_sell = ZERO
    trail = []
    for rec in observed_days:
        price = rec["price"]
        buy_delta = price - unit
        sell_delta = -buy_delta
        buy += buy_delta
        sell += sell_delta
        peak_buy = max(buy, peak_buy)
        peak_sell = max(sell, peak_sell)
        dd_buy = max(dd_buy, peak_buy - buy)
        dd_sell = max(dd_sell, peak_sell - sell)
        trail.append([rec["timestamp"], price, buy_delta, buy, sell_delta, sell])
        assert abs(price + sell_delta - unit) < D("0.000000000000001")
    assert abs(buy - (avg - unit) * len(observed_days)) < D("0.000000000000001")
    assert -sell == buy
    printed_buyer = (display_fixing[month] - unit) * len(observed_days)
    max_error = (D(".005") * len(observed_days))
    assert abs(printed_buyer - buy) <= max_error
    return {
        "evidence_type": evidence_type,
        "contract_start_inclusive_utc": month + "-01",
        "contract_end_exclusive_utc": str(next_month[month]),
        "execution_date_utc": execution_date,
        "issuer_quote_source": source_quote,
        "calendar_days": len(observed_days),
        "normalized_daily_hashrate_ph_per_s": 1,
        "executed_unit_rate_usd_per_ph_per_s_day": unit,
        "issuer_month_mean_display_usd_per_ph_per_s_day": display_fixing[month],
        "reconstructed_chart_daily_mean_usd_per_ph_per_s_day": avg,
        "buyer_chart_reconstructed_gross_normalized_usd": buy,
        "seller_chart_reconstructed_gross_normalized_usd": sell,
        "gross_buyer_using_display_precision_usd": printed_buyer,
        "gross_seller_using_display_precision_usd": -printed_buyer,
        "gross_buyer_interval_from_fixing_rounding_only_usd": [printed_buyer - max_error, printed_buyer + max_error],
        "index_matched_mining_gross_cash_equivalent_before_costs_normalized_usd": buy + unit * len(observed_days),
        "index_matched_mining_plus_short_ndf_before_costs_normalized_usd": unit * len(observed_days),
        "hypothetical_buyer_accrual_path_dd_from_zero_normalized_usd": dd_buy,
        "hypothetical_seller_accrual_path_dd_from_zero_normalized_usd": dd_sell,
        "actual_trade_size_ph_per_s": None,
        "actual_collateral_margin_tax_or_fees": None,
        "actual_credited_cashflow": None,
        "actual_position_mark_drawdown": None,
        "trail_columns": ["UTC bucket start", "index daily average", "buyer accrual delta", "buyer cumulative accrual", "seller accrual delta", "seller cumulative accrual"],
        "trail": trail,
    }


def convert(x):
    if isinstance(x, D):
        return str(x)
    if isinstance(x, list):
        return [convert(v) for v in x]
    if isinstance(x, dict):
        return {k: convert(v) for k, v in x.items()}
    return x


daily = dataset("1D")
six = dataset("6H")
next_month = {"2023-01":date(2023,2,1),"2023-04":date(2023,5,1),"2023-05":date(2023,6,1)}
by_six_hour = {}
for row in six:
    by_six_hour.setdefault(row["timestamp"][:10], []).append(row)
windows = {month: agg(month) for month in next_month}
display_fixing = {"2023-01":D("70.69"),"2023-04":D("77.87"),"2023-05":D("82.23")}
for month, (rows, avg) in windows.items():
    assert avg.quantize(D(".01"), rounding=ROUND_HALF_UP) == display_fixing[month]
cases = [
    ("2023-01", "2022-12-27", D("62"), JANC, "Venue-reported executed January 2023 USD NDF cohort with independently reconstructed observed maturity fixing"),
    ("2023-01", "2022-12-30", D("63"), JANC, "Venue-reported executed January 2023 USD NDF cohort with independently reconstructed observed maturity fixing"),
    ("2023-05", None, D("78"), RAW_MAY, "Venue-reported May last execution before May 1 and matching market-index benchmark. Direct named May contract fixing is unavailable."),
]
coverage = [[6175, "Pending · Luxor January trade cohorts and daily fixing reconstructed, allocation and fees missing", "Public Luxor daily USD index recreates 70.69 January and 77.87 April venue fixings and May's 82.23 benchmark at printed precision. Gross January results at the 62 and 63 execution rates are independently reproducible per 1 PH/s, with actual trade size, collateral, fees and credited settlement unverified."]]
report = {
    "coverage": coverage,
    "results": [],
    "classification": "Evidence update. Two published actual execution prices sharing one January maturity. Full public chart benchmarks, normalized one-PH/s gross per-unit estimates, and no account outcome assigned.",
    "sources": {
        "venue_january_auction_and_original_monthly_terms": JANC,
        "original_position_manager": POSITION,
        "mid_2023_structure_change": "https://hashrateindex.com/blog/luxor-now-offers-6-month-forward-contracts-bullet-monthlies-daily-settlement-and-dynamic-margin/",
        "modern_official_product": "https://docs.luxor.tech/platform/derivatives/luxor-contract-and-market-details/luxors-nondeliverable-bitcoin-hashrate-forward",
        "may_last_execution_archive": RAW_MAY,
        "may_index_issuer_report": MAY,
        "public_hashprice_chart": CHART,
        "csv_export_change_log": "https://docs.luxor.tech/hashrateindex/changelog#2024-09-13",
        "public_chart_data": {
            "daily_url": BASE+"1D", "daily_response_sha256": digest("usd-phs-5y-1D.json"),
            "six_hour_url": BASE+"6H", "six_hour_response_sha256": digest("usd-phs-5y-6H.json"),
            "chart_js_source_url": "https://data.hashrateindex.com/_next/static/chunks/7426-e09fcc21a0f3b861.js",
            "chart_js_source_sha256": digest("7426-e09fcc21a0f3b861.js"),
            "retrieval_window_utc": "2026-12-01",
            "note": "These are the public chart aggregation endpoints in normal anonymous use. Account positions and raw desk settlement ticks are separate data sources.",
        },
        "named_first_btc_ndf": "https://luxor.tech/news/corporate-news/article/luxor-and-digital-power-optimization-execute-first-btc-denominated-hashprice-ndf",
        "current_public_trade_notifications": "https://docs.luxor.tech/platform/derivatives/getting-started/order-book#trade-notifications",
        "public_swap_data": "https://www.cmegroup.com/ftp/sdr/commodities/2022/12/",
    },
    "daily_index_reconstruction": {
        m: {
            "calendar_days": len(rows),
            "calendar_mean_usd_per_ph_per_s_day": avg,
            "issuer_display_price": display_fixing[m],
            "maximum_absolute_daily_vs_unweighted_6h_bucket_mean_difference_usd": max(abs(row["difference_vs_unweighted_6h_chart_means"]) for row in rows),
            "daily_checks": [[row["timestamp"], row["price"], row["difference_vs_unweighted_6h_chart_means"]] for row in rows],
            "source_label": "reported contract fixing" if m in ("2023-01", "2023-04") else "reported calendar hashprice average",
        } for m,(rows,avg) in windows.items()
    },
    "normalized_scopes": [projection(spec) for spec in cases],
    "interpretation": {
        "pricing_precision": "Contemporaneous published final fixing is authoritative at cents. Chart aggregation offers sub-cent precision and reproduces the printed venue rates. Unrounded exact account fixing is unavailable. The alternative chart bucket means are within one cent and are not used for settlement.",
        "cashflow_timing": "Original January contract paid the net NDF difference once at maturity. Daily index paths accrued economic differences arithmetically. No sign or size of intermediate payouts or collateral is inferred.",
        "drawdown": "The hypothetical accrual-path number omits forward value for unexpired days and uses one normalized PH/s. It is not contract cash drawdown, venue mark-to-market drawdown, miner strategy drawdown or ROI.",
        "hashing_hedge": "One PH/s of perfectly index-tracking production plus a one-PH/s short locks the printed contract rate before power, financing, pool, operating and basis costs. These calculations have no actual miner production series.",
        "missing_proof": "No original sized contract confirmation, private fee/collateral ledger or cleared cashflow recovered. A current margin rate, modern midpoint or an issuer context example cannot supply a 2023 fee, size or collateral record.",
        "public_source_probes": "The vendor's linked public Telegram is a community entry page with no publicly visible post archive. Legacy Position Manager article still provides contract-field definitions with old embedded images unrecovered. CME official directory indexes both dates but direct archive retrieval was unavailable here. DTCC legacy daily path returned 403. These limitations do not establish absence in other repositories.",
        "independence": "The two January prices share one underlying fixing and April lacks an independent signed contract-level settlement amount. No strategy win rate is estimated.",
    },
}
p = ROOT/(BASENAME+".json")
p.write_text(json.dumps(convert(report), ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
w = ROOT/(BASENAME+"-workbook.json")
w.write_text(json.dumps({"coverage":coverage,"results":[],"source_report":{"path":p.name,"sha256":digest(p.name)}},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
for path in (p,w):
    print(path.name,digest(path.name))
for sc in report["normalized_scopes"]:
    print(sc["contract_start_inclusive_utc"],sc["executed_unit_rate_usd_per_ph_per_s_day"],sc["buyer_chart_reconstructed_gross_normalized_usd"],sc["seller_chart_reconstructed_gross_normalized_usd"])
