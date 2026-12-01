from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path

D = Decimal
ROOT = Path(__file__).resolve().parent
BASE = "nonpine-round67-okx-shark-fin-6167-6168"
OFFER = "https://t.me/enjoymyhobby/67732"
RECEIPT = "https://t.me/enjoymyhobby/68029?single"
SETTLEMENT_POST = "https://t.me/enjoymyhobby/68028"
ARCHIVED_FAQ = "https://web.archive.org/web/20240706043901id_/https://www.okx.com/help/shark-fin-faq"
DEPLOYMENT_TERMS = "https://www.okx.com/en-gb/help/okx-sharkfin-product-terms"
SCHEDULE = "https://www.globenewswire.com/news-release/2023/05/28/2677474/0/en/Flash-News-OKX-Updates-its-Shark-Fin-Structured-Product.html"
LAUNCH = "https://www.globenewswire.com/news-release/2023/02/08/2604272/0/en/OKX-Introduces-Shark-Fin-Product-to-Allow-Users-to-Earn-USDT-Regardless-of-Market-Movements.html"
CLOSURE = "https://www.okx.com/en-us/help/okx-will-discontinue-shark-fin-products-soon"
HISTORY = "https://web.archive.org/web/20250615032035id_/https://www.okx.com/earn/shark-fin/history"
INDEX_API = "https://tr.okx.com/api/v5/market/history-index-candles"
INDEX_DOCS = "https://www.okx.com/docs-v5/en/#rest-api-market-data-get-index-candlesticks-history"
ROUNDING = D("0.01")
AMOUNT = D("400")
TERM_DAYS = D("7")
OFFER_FLOOR = D("6.00")


def write_json(name, value):
    path = ROOT / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def stamp(day, clock):
    return int(datetime.fromisoformat(f"{day}T{clock}+00:00").timestamp() * 1000)


def index_bounds(day, symbol):
    path = f"index-{day}-{symbol}.json"
    raw = json.loads((ROOT / path).read_bytes())
    assert raw["code"] == "0"
    rows = sorted(raw["data"], key=lambda row: int(row[0]))
    start = stamp(day, "07:30:00")
    end = stamp(day, "08:00:00")
    assert [int(row[0]) for row in rows] == list(range(start, end + 1, 60_000))
    assert all(len(row) == 6 and row[-1] == "1" for row in rows)
    for _, o, h, l, c, _ in rows:
        assert D(l) <= min(D(o), D(c)) <= max(D(o), D(c)) <= D(h)
    interior = rows[:-1]
    end_open = D(rows[-1][1])
    lower = min([end_open, *(D(row[3]) for row in interior)])
    upper = max([end_open, *(D(row[2]) for row in interior)])
    return {
        "index": symbol,
        "date": day,
        "range UTC": "07:30:00 through the 08:00:00 bar open",
        "input_sha256": digest(path),
        "source": INDEX_API + f"?instId={symbol}&bar=1m&after={end + 60_000}&before={start - 60_000}&limit=40",
        "market_candle_count": len(interior),
        "inclusive_boundary_count": 1,
        "first_open": str(D(rows[0][1])),
        "end_boundary_open": str(end_open),
        "absolute_index_observation_low": str(lower),
        "absolute_index_observation_high": str(upper),
    }


def payoff_quote(amount, apr, tenor):
    return amount * apr * tenor / D("36500")


def trade(asset, direction, offer_max, confirmed_display, settled_amount):
    maximum, shown, receipt = map(D, (offer_max, confirmed_display, settled_amount))
    net = receipt - AMOUNT
    implied = net * D("36500") / (AMOUNT * TERM_DAYS)
    min_yield = payoff_quote(AMOUNT, OFFER_FLOOR, TERM_DAYS)
    max_yield = payoff_quote(AMOUNT, maximum, TERM_DAYS)
    assert implied.quantize(ROUNDING, rounding=ROUND_HALF_UP) == shown
    assert min_yield - D("0.00000001") <= net <= max_yield
    apr_bin_low, apr_bin_high = shown - D("0.005"), shown + D("0.005")
    assert payoff_quote(AMOUNT, apr_bin_low, TERM_DAYS) <= net < payoff_quote(AMOUNT, apr_bin_high, TERM_DAYS)
    nearest_floor_exact = abs(net - min_yield) < D("0.00000001")
    return {
        "strategy_id": 6167 if direction == "Bullish" else 6168,
        "product_id": f"{direction}-USDT-{asset}-231110-231117",
        "direction": direction,
        "asset": asset,
        "offer_apr_floor_pct": str(OFFER_FLOOR),
        "offer_apr_ceiling_pct": str(maximum),
        "confirmed_apr_display_pct": str(shown),
        "apr_implied_by_cashflow_pct": str(implied),
        "terminal_principal_usdt": str(AMOUNT),
        "gross_and_net_profit_usdt": str(net),
        "total_confirmed_settlement_usdt": str(receipt),
        "offer_yield_floor_unrounded_usdt": str(min_yield),
        "offer_yield_cap_unrounded_usdt": str(max_yield),
        "effective_holding_return_fraction": str(net / AMOUNT),
        "issuer_subscription_and_processing_fee_usdt": "0",
        "payout_verification": "Confirmed APR and settlement amount shown in the published OKX settlement table, with no separate signed funding-credit export.",
        "return_branch": "Advertised floor payout to receipt precision" if nearest_floor_exact else "Yield above advertised floor, consistent with a within-range enhanced APR under documented payoff",
    }


def workbook_row(row):
    profit = float(row["gross_and_net_profit_usdt"])
    return {
        "id": row["strategy_id"],
        "group": f"OKX Shark Fin {row['direction'].lower()} {row['asset']} observed maturity",
        "period": "2023-11-09 subscription, 2023-11-10 to 2023-11-17 accrual",
        "market": f"OKX Shark Fin {row['asset']}/USDT",
        "quote_currency": "USDT",
        "exit": "Confirmed venue UI settlement amount. Closed cashflow DD only, no pre-expiry valuation.",
        "interval": "7-day hold to 2023-11-17 maturity (one correlated BTC/ETH cohort)",
        "trades": 1,
        "unsettled": 0,
        "gross_wins": 1,
        "fee_wins": 1,
        "net_wins": 1,
        "gross": profit,
        "fees": 0,
        "after_fees": profit,
        "net": profit,
        "execution": 0,
        "funding": 0,
        "gross_dd": 0,
        "fee_dd": 0,
        "net_dd": 0,
        "net_dd_pct": 0,
        "realized_gross": profit,
        "realized_after_fees": profit,
        "realized_net": profit,
    }


trades = [
    trade("BTC", "Bullish", "13.80", "6.00", "400.46027397"),
    trade("ETH", "Bullish", "14.90", "6.00", "400.46027397"),
    trade("BTC", "Bearish", "13.80", "7.31", "400.56097253"),
    trade("ETH", "Bearish", "15.00", "14.49", "401.11184256"),
]
gross = sum(D(row["gross_and_net_profit_usdt"]) for row in trades)
assert gross == D("2.59336303")
summary = {}
for strategy_id in (6167, 6168):
    rows = [row for row in trades if row["strategy_id"] == strategy_id]
    direction_profit = sum(D(row["gross_and_net_profit_usdt"]) for row in rows)
    summary[str(strategy_id)] = {
        "trades": len(rows),
        "profitable_settlements": len(rows),
        "settlements_at_advertised_floor": sum(D(row["confirmed_apr_display_pct"]) == OFFER_FLOOR for row in rows),
        "term": "7 days",
        "USDT_principal": str(AMOUNT * len(rows)),
        "USDT_profit": str(direction_profit),
        "USDT_gross_and_net_closed_cashflow_DD": "0",
        "holding_return_fraction": str(direction_profit / (AMOUNT * len(rows))),
        "independent_maturity_cohorts": 1,
        "pre_expiry_marks_and_drawdown": None,
        "population_win_probability": None,
    }
assert summary["6167"]["USDT_profit"] == "0.92054794"
assert summary["6168"]["USDT_profit"] == "1.67281509"
coverage = [
    [6167, "Tested · dated OKX BTC/ETH bullish Shark Fin observed maturity", "Matched November 9 posted terms to two confirmed November 17 settlement amounts. Both 400 USDT bullish tickets paid the 6% APR floor and together earned 0.92054794 USDT after zero documented subscription fees. One shared maturity, historical marks and signed credit export unavailable."],
    [6168, "Tested · dated OKX BTC/ETH bearish Shark Fin observed maturity", "Matched November 9 posted terms to two confirmed November 17 settlement amounts. Both 400 USDT bearish tickets paid above the 6% APR floor and together earned 1.67281509 USDT after zero documented subscription fees. One shared maturity, historical marks and signed credit export unavailable."],
]
report = {
    "scope": "Complete public November 10–17, 2023 BTC/ETH USDT Shark Fin settlement exhibit, one observed maturity cohort. All four displayed confirmed products included.",
    "classification": "Historical offer-to-confirmed-settlement terminal replay using captured original venue product and settlement screens published contemporaneously by a third party. The screen is evidence of reported confirmed settlement. Private signed account credit authentication is unavailable.",
    "coverage": coverage,
    "sources": {
        "historical_offer": {"url": OFFER, "post_utc": "2023-11-09T12:07:52Z", "image_sha256": digest("evidence-67732.jpg")},
        "historical_receipt": {"url": RECEIPT, "context": SETTLEMENT_POST, "post_utc": "2023-11-17T11:53:37Z", "image_sha256": digest("evidence-68029.jpg")},
        "excluded_unfinished_preview": {"url": SETTLEMENT_POST, "image_sha256": digest("evidence-68028.jpg"), "reason": "Different ticket size and still labeled Settling. No confirmed receipts from this screen are included."},
        "issuer_2023_market_launch": LAUNCH,
        "issuer_2023_payout_schedule": SCHEDULE,
        "issuer_2024_payoff_examples": {"url": ARCHIVED_FAQ, "capture_sha256": digest("faq-20240706.html")},
        "issuer_later_product_terms": DEPLOYMENT_TERMS,
        "issuer_product_retirement": CLOSURE,
        "issuer_history_page_archive": {"url": HISTORY, "capture_sha256": digest("history-20250615.html"), "finding": "SSR shell has an empty product-list payload. Missing archive data does not imply no historical products."},
        "issuer_public_index_api_documentation": INDEX_DOCS,
    },
    "date_matching": {
        "subscription_window_start_established_using_issuer_thursday_schedule_utc": "2023-11-09T12:00:00Z",
        "subscription_window_end_established_using_issuer_24_hour_schedule_utc": "2023-11-10T12:00:00Z",
        "receipt_subscription_time_precision": "Displayed minute, 21:06 to 21:08 on 2023-11-09 local. UTC+9 is consistent with this Korean publication and the offer time. No order-ID timestamps are invented.",
        "term_dates_encoded_in_native_ids": ["2023-11-10", "2023-11-17"],
        "scheduled_payout_utc": "2023-11-17T08:30:00Z",
        "settlement_index_window_scope": "07:30–08:00 UTC is the later published Shark Fin calculation methodology. Historical index windows here support market context only. The 2023 term sheet, exact pair selection, settlement observations and absolute barriers are unavailable.",
    },
    "payoff_rules": {
        "formula": "profit = subscribed USDT × annual percentage rate (decimal) × 7 / 365",
        "official_fee_treatment": "Issuer documentation specifies no subscription, trading or processing fees for Shark Fin orders. Amounts are same-currency USDT. No spot execution, borrowing, funding, or separate internal fee is applied.",
        "interpolation": "Bull yield rises from low to high in range. Bear yield falls from high to low in range. Outside the applicable range the basic rate applies in either direction. The computation uses the observed settlement amount directly because the offer screenshot does not expose the 2023 exact lower/upper price barriers, low in-range APR or settlement index print.",
        "rounding": "The exact eight-decimal receipt is authoritative for this reconstruction. The two-decimal displayed rate loses precision, so assert the implied rate rounds to the displayed rate and check theoretical bounds.",
        "drawdown_definition": "Cashflow-only high-water mark after the initial subscription principal is recognized as held. Only the one simultaneous maturity event is valued and it returned every principal plus positive yields. Closed drawdown is 0. This dataset provides no pre-expiry position value or drawdown.",
    },
    "index_market_context": [index_bounds(day, pair) for day in ("2023-11-10", "2023-11-17") for pair in ("BTC-USDT", "ETH-USDT", "BTC-USD", "ETH-USD")],
    "transactions": trades,
    "strategy_totals": summary,
    "portfolio_totals": {
        "one_correlated_maturity_cohort": True,
        "closed_tickets": len(trades),
        "observed_net_positive_closed_tickets": len(trades),
        "subscribed_USDT": str(AMOUNT * len(trades)),
        "net_profit_USDT": str(gross),
        "confirmed_settlement_USDT": str(AMOUNT * len(trades) + gross),
        "net_holding_return_fraction": str(gross / (AMOUNT * len(trades))),
        "hold_opportunity_cost_and_usdt_usd_exchange_rate_adjustment": "Excluded from native USDT product P&L.",
        "pre_expiry_drawdown": None,
        "estimated_win_probability": None,
    },
    "remaining_limits": "No exact 2023 barrier term sheet, direct signed funding credit, or representative multi-period offer series. This dataset supports observed payoff result rows only and cannot estimate profitability or select a direction for future offers. The product was discontinued in July 2025.",
}
path = write_json(BASE + ".json", report)
workbook = {
    "coverage": coverage,
    "results": [workbook_row(row) for row in trades],
    "source_report": {"path": path.name, "sha256": digest(path.name)},
}
companion = write_json(BASE + "-workbook.json", workbook)
for path in (path, companion):
    print(path.name, digest(path.name))
