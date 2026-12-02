"""Independently reconcile the frozen ETH Sell High offer against saved candle responses."""
from argparse import ArgumentParser
from datetime import UTC, datetime
from decimal import Decimal as D, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json


MINUTE_MS = 60_000
HOSTS = ("api.bybit.com", "api.bybitglobal.com")
REFERENCE_HASH = "b7f5c68612cc607accae6bb8b379269a73859f61cde72c98eee81b85ff8eb6de"
KLINE = "https://bybit-exchange.github.io/docs/v5/market/kline"
FAQ = "https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset"
TERMS = "https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf"


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


def decimal_text(number):
    with localcontext() as context:
        context.prec = 36
        return str(D(number.numerator) / D(number.denominator))


def branch(low, high, strike):
    if low >= strike:
        return "USDT"
    if high < strike:
        return "ETH"
    return None


def read_capture(path, start, end):
    raw = path.read_bytes()
    response = json.loads(raw)
    assert response["retCode"] == 0 and int(response["time"]) >= end
    result = response["result"]
    assert result["symbol"] == "ETHUSDT" and result["category"] == "spot"
    rows = {}
    for candle in result["list"]:
        stamp, open_, high, low, close, volume, turnover = candle
        stamp = int(stamp)
        assert stamp not in rows
        row = tuple(map(Fraction, [open_, high, low, close, volume, turnover]))
        open_, high, low, close, volume, turnover = row
        assert 0 < low <= min(open_, close) <= max(open_, close) <= high
        assert volume > 0 and turnover > 0
        # Verify the quote/base interpretation within one cent before using it diagnostically.
        assert low - Fraction(1, 100) <= turnover / volume <= high + Fraction(1, 100)
        rows[stamp] = row
    assert set(rows) == set(range(start, end, MINUTE_MS))
    return rows, {
        "file": path.name, "sha256": sha256(raw).hexdigest(), "candles": len(rows),
        "issuer_response_clock_utc": iso(int(response["time"])),
    }


def window(rows, start, end, strike):
    values = [rows[t] for t in range(start, end, MINUTE_MS)]
    low = min(c[2] for c in values)
    high = max(c[1] for c in values)
    volume = sum((c[4] for c in values), Fraction(0))
    quote = sum((c[5] for c in values), Fraction(0))
    selected = branch(low, high, strike)
    return {
        "start_utc": iso(start),
        "exclusive_end_utc": iso(end),
        "complete_minutes": len(values),
        "lowest_traded_price_usdt_per_eth": decimal_text(low),
        "highest_traded_price_usdt_per_eth": decimal_text(high),
        "branch_from_entire_range": selected,
        "spot_volume_eth": decimal_text(volume),
        "spot_turnover_usdt": decimal_text(quote),
        "turnover_over_volume_diagnostic_only": decimal_text(quote / volume),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--captures", required=True, type=Path)
    args = parser.parse_args()
    frozen = args.reference.read_bytes()
    assert sha256(frozen).hexdigest() == REFERENCE_HASH
    reference = json.loads(frozen)
    product, quote = reference["product"], reference["frozen_quote"]
    assert (product["productId"], product["baseCoin"], product["quoteCoin"], product["duration"]) == (
        "164529", "ETH", "USDT", "8h"
    )
    strike = Fraction(quote["strike_usdt_per_eth"])
    principal = Fraction(product["minPurchaseBaseAmount"])
    rate = Fraction(quote["apy_e8"], 100_000_000)
    assert (strike, principal, rate) == (Fraction(1700), Fraction(9, 1000), Fraction("9.15384631"))
    assert all(principal <= Fraction(item["maximum_size_eth"]) for item in quote["per_host"].values())
    maturity = int(product["settlementTime"])
    receives = int(product["expectReceiveAt"])
    end = (maturity // MINUTE_MS + 1) * MINUTE_MS
    cut = end - 30 * MINUTE_MS
    exact_start = maturity - 30 * MINUTE_MS
    wide = (exact_start // MINUTE_MS) * MINUTE_MS
    assert iso(maturity).startswith("2026-12-02T07:59:59")
    assert iso(exact_start).startswith("2026-12-02T07:29:59")
    assert iso(end).startswith("2026-12-02T08:00:00")
    assert iso(receives).startswith("2026-12-02T08:19:59")
    assert (end-cut, end-wide) == (30*MINUTE_MS, 31*MINUTE_MS)
    series, receipts = {}, {}
    for host in HOSTS:
        series[host], receipts[host] = read_capture(
            args.captures / f"december-fixing-{host}.json", wide, end
        )
    assert series[HOSTS[0]] == series[HOSTS[1]]
    interval = series[HOSTS[0]]
    bounds = {name: window(interval, start, end, strike)
              for name, start in (("nominal_30_minutes", cut), ("product_clock_enclosing_31_minutes", wide))}
    choice = bounds["product_clock_enclosing_31_minutes"]["branch_from_entire_range"]
    assert choice is None or bounds["nominal_30_minutes"]["branch_from_entire_range"] == choice
    assert branch(Fraction(1699), Fraction(1700), strike) is None
    assert branch(strike, strike, strike) == "USDT"
    assert branch(Fraction(1698), Fraction("1699.99"), strike) == "ETH"
    term_years = Fraction(8, 24 * 365)
    interest = principal * rate * term_years
    eth, usdt = principal + interest, (principal + interest) * strike
    known = reference["conditional_gross_only"]
    assert abs(Fraction(known["below_strike_eth"]) - eth) < Fraction(1, 10**26)
    assert abs(Fraction(known["at_or_above_strike_usdt"]) - usdt) < Fraction(1, 10**23)
    possible_credits = {"ETH": eth, "USDT": usdt}
    report = {
        "id": 6163,
        "product_id": product["productId"],
        "reference_sha256": REFERENCE_HASH,
        "capture_receipts": receipts,
        "complete_numeric_rows_identical_across_hosts": True,
        "nominal_settlement_utc": iso(end),
        "exact_product_settlement_utc": iso(maturity),
        "exact_product_fixing_start_utc": iso(exact_start),
        "catalog_expected_credit_utc": iso(receives),
        "windows": bounds,
        "modeled_payout_currency": choice,
        "payout_at_frozen_offer_before_rounding": decimal_text(possible_credits[choice]) if choice else None,
        "conditional_inputs": {
            "principal_eth": decimal_text(principal),
            "strike_usdt_per_eth": decimal_text(strike),
            "apy_e8": quote["apy_e8"],
            "annual_rate_fraction": decimal_text(rate),
            "simple_time_fraction_of_365_day_year": str(term_years),
            "separate_standard_subscription_fee": "0",
            "separate_standard_redemption_fee": "0",
            "gross_interest_eth": decimal_text(interest),
            "gross_interest_at_strike_usdt": decimal_text(interest*strike),
            "below_strike_credit_eth": decimal_text(eth),
            "at_or_above_strike_credit_usdt": decimal_text(usdt),
        },
        "scope": "An extrema result can determine the currency under the published spot-average convention; the true accepted quote, venue fixing value or weighting, disclosed order-level fee, settlement rounding and attributed funding credit remain unverified. Turnover divided by volume measures a spot-trade VWAP for the candle interval and is diagnostic only. The 31-minute interval is an envelope of the exact product interval, not the exact product VWAP.",
        "results": [],
        "references": {"market_schema": KLINE, "settlement_and_proration": FAQ, "fee_terms": TERMS},
    }
    path = Path(__file__).resolve().with_name("round112-6163-independent-maturity.json")
    payload = json.dumps(report, indent=2, ensure_ascii=False).encode() + b"\n"
    path.write_bytes(payload)
    print(path.name, sha256(payload).hexdigest())
    print(json.dumps({"windows": bounds, "currency": choice, "conditional": report["payout_at_frozen_offer_before_rounding"]}))


if __name__ == "__main__":
    main()
