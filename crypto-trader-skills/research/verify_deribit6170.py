from __future__ import annotations

import bisect
import csv
import gzip
import hashlib
import json
import math
import sys
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

EVIDENCE = Path("deribit-6170-overlap-evidence.json")
REPORT = Path("nonpine-round60-deribit-dvol-hedge-6170.json")
DVOL = "BTCDVOL_USDC-28OCT26"
LINEAR = ("BTC_USDC-30OCT26-84000-C", "BTC_USDC-30OCT26-84000-P")
INVERSE = ("BTC-30OCT26-84000-C", "BTC-30OCT26-84000-P")
SOURCE = "https://insights.deribit.com/industry/demystifying-dvol-futures/"
SUPPLEMENT = "https://insights.deribit.com/industry/decoding-option-flows-q2-2023/"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quote_ok(book, minimum):
    ks = ("bid_price", "ask_price", "bid_amount", "ask_amount")
    if not all(book[k] for k in ks):
        return False
    bid, ask, bid_amount, ask_amount = (Decimal(book[k]) for k in ks)
    return Decimal(0) < bid <= ask and min(bid_amount, ask_amount) >= minimum


def local_t(book):
    return int(book["local_timestamp"])


def snapshot_ok(item, symbols, amount):
    fut = item["future_quote"]
    t = local_t(fut)
    assert fut["symbol"] == DVOL and quote_ok(fut, Decimal("0.1"))
    assert int(fut["timestamp"]) <= t
    for witness, sym in zip(item["option_bbo"], symbols, strict=True):
        q = witness["quote"]
        assert q["symbol"] == sym and quote_ok(q, amount)
        delta = t - local_t(q)
        assert int(q["timestamp"]) <= local_t(q) and 0 <= delta <= 60_000_000
        assert witness["age_seconds"] == delta / 1e6


def check_prints(e):
    inverse = linear = available = 0
    known = {
        x["date"]: x["delivery_price"]
        for x in e["official_dvol_deliveries"]["result"]["data"]
    }
    for x in e["original_ten_windows"]:
        rec = x["previous_observed_dvol"]
        name = rec["instrument"]
        t = rec["entry_ms"]
        date = datetime.fromtimestamp(rec["expiry_ms"] / 1000, UTC).date().isoformat()
        assert known[date] == rec["delivery"]
        m = x["dvol_instrument"]["result"]
        assert (
            m["instrument_name"] == name
            and m["expiration_timestamp"] == rec["expiry_ms"]
        )
        assert m["contract_size"] == 0.1 and m["price_index"] == "btcdvol_usdc"
        for key in ("dvol_time", "inverse_options", "linear_options"):
            q = x[key]
            rows = q["result"]["trades"]
            assert (
                q["params"]["start_timestamp"] == t - 60000
                and q["params"]["end_timestamp"] == t + 60000
            )
            assert not q["result"]["has_more"]
            assert all(t - 60000 <= r["timestamp"] <= t + 60000 for r in rows)
            assert len({r["trade_id"] for r in rows}) == len(rows)
        [match] = [
            z
            for z in x["dvol_time"]["result"]["trades"]
            if z["trade_id"] == rec["entry_trade_id"]
        ]
        assert (
            match["timestamp"] == t
            and match["instrument_name"] == name
            and match["price"] == rec["entry"]
        )
        n = sum(
            z["instrument_name"].startswith("BTC-")
            for z in x["inverse_options"]["result"]["trades"]
        )
        k = sum(
            z["instrument_name"].startswith("BTC_USDC-")
            for z in x["linear_options"]["result"]["trades"]
        )
        available += bool(n or k)
        inverse += n
        linear += k
    return {
        "windows_with_btc_option_prints": available,
        "btc_inverse_option_prints": inverse,
        "btc_linear_option_prints": linear,
    }


def size_at_one_cutoff(e):
    line = e["quotes"]["BTC_USDC"]["witnesses"][0]
    q = line["future_quote"]
    t = local_t(q)
    expiry = e["products"][LINEAR[0]]["result"]["expiration_timestamp"]
    T = (expiry * 1000 - t) / (365 * 86400 * 1e6)
    vegas = []
    for greeks, leg in zip(e["linear_greeks"], line["option_bbo"], strict=True):
        assert greeks["symbol"] == leg["quote"]["symbol"]
        assert 0 <= t - local_t(greeks) < 3_000_000
        assert all(
            greeks[k] == leg["quote"][k]
            for k in ("bid_price", "bid_amount", "ask_price", "ask_amount")
        )
        F, K, sigma = (
            float(greeks["underlying_price"]),
            float(greeks["strike_price"]),
            float(greeks["mark_iv"]) / 100,
        )
        d1 = (math.log(F / K) + sigma * sigma * T / 2) / (sigma * math.sqrt(T))
        modeled = (
            F * math.exp(-d1 * d1 / 2) * math.sqrt(T) / (100 * math.sqrt(2 * math.pi))
        )
        assert abs(modeled - float(greeks["vega"])) < 0.1
        vegas.append(Decimal(greeks["vega"]))
    amt = Decimal("0.01")
    vega = -amt * sum(vegas)
    hedge = (-vega / Decimal("0.1")).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    ) * Decimal("0.1")
    displayed_depth = Decimal(q["ask_amount"])
    assert hedge <= displayed_depth
    option_roundtrip = amt * sum(
        Decimal(x["quote"]["ask_price"]) - Decimal(x["quote"]["bid_price"])
        for x in line["option_bbo"]
    )
    future_roundtrip = hedge * (Decimal(q["ask_price"]) - Decimal(q["bid_price"]))
    return {
        "observation_utc": line["decision_utc"],
        "actual_exchange_quoted_option_mark_vega_per_btc_usdc_per_point": [
            str(i) for i in vegas
        ],
        "modeled_option_amount_btc": str(amt),
        "modeled_short_straddle_usdc_per_point": str(vega),
        "modeled_long_btc_dvol_amount": str(hedge),
        "modeled_long_btc_dvol_contracts": int(hedge / Decimal("0.1")),
        "modeled_initial_mismatch_usdc_per_one_matched_vol_point": str(vega + hedge),
        "displayed_future_ask_amount": str(displayed_depth),
        "indicative_full_bid_ask_distance_usdc_at_same_cutoff_before_fees": str(
            option_roundtrip + future_roundtrip
        ),
        "scope": "Sizing diagnostic only. One point in the option mark volatility and one point in the DVOL futures contract are treated as equal for this illustration. Actual cross-instrument beta, slippage, margin, and portfolio returns are unmeasured.",
    }


def check_products(e):
    spec = e["products"]
    assert spec[DVOL]["result"]["expiration_timestamp"] == 1793174400000
    assert spec[DVOL]["result"]["settlement_currency"] == "USDC"
    for symbols, currency, ix in (
        (LINEAR, "USDC", "btc_usdc"),
        (INVERSE, "BTC", "btc_usd"),
    ):
        for i, symbol in enumerate(symbols):
            m = spec[symbol]["result"]
            assert (
                m["kind"] == "option"
                and m["settlement_currency"] == currency
                and m["price_index"] == ix
            )
            assert m["expiration_timestamp"] == 1793347200000 and m["strike"] == 84000
            assert m["option_type"] == ("call", "put")[i]
    for key, date, price in (
        ("official_dvol_deliveries", "2026-10-28", 37.297),
        ("official_btc_usdc_delivery", "2026-10-30", 78119.02),
        ("official_btc_usd_delivery", "2026-10-30", 78119.01),
    ):
        records = e[key]["result"]["data"]
        [row] = [data for data in records if data["date"] == date]
        assert row["delivery_price"] == price


def verify_full_raw(e):
    bank = {}
    for sym, info in e["quote_archives"].items():
        f = Path(f"oct-raw-{sym}.csv.gz")
        assert sha(f) == info["sha256"]
        with gzip.open(f, "rt", encoding="utf-8", newline="") as inp:
            all_rows = list(csv.DictReader(inp))
        clocks = [local_t(r) for r in all_rows]
        assert sorted(clocks) == clocks and len(all_rows) == info["rows"]
        bank[sym] = all_rows, clocks
    future, times = bank[DVOL]
    for k, syms, minimum in (
        ("BTC_USDC", LINEAR, Decimal("0.1")),
        ("BTC", INVERSE, Decimal("0.1")),
    ):
        observed = 0
        for q, t in zip(future, times):
            if not quote_ok(q, Decimal("0.1")):
                continue
            for s in syms:
                rows, clocks = bank[s]
                i = bisect.bisect_right(clocks, t) - 1
                if (
                    i < 0
                    or not quote_ok(rows[i], minimum)
                    or t - clocks[i] > 60_000_000
                ):
                    break
            else:
                observed += 1
        assert observed == e["quotes"][k]["matched_count"]
        for ticket in e["quotes"][k]["witnesses"]:
            assert ticket["future_quote"] == future[ticket["future_row"]]
            for option, s in zip(ticket["option_bbo"], syms):
                a, at = bank[s]
                i = bisect.bisect_right(at, local_t(ticket["future_quote"])) - 1
                assert option["quote"] == a[i] and option["latest_row_index"] == i


def build():
    snapshots = read("tardis-oct1-synchronized.json")
    raw_plans = read("authoritative-products-6170.json")
    p = {
        "schema": "Historical observed option and futures views with provisional Vega sizing",
        "sources": [
            SOURCE,
            SUPPLEMENT,
            "https://support.deribit.com/hc/en-us/articles/31424954825373-DVOL-Futures",
            "https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options",
            "https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options",
            "https://docs.tardis.dev/historical-data-details/deribit",
        ],
        "original_ten_windows": [
            read(f) for f in sorted(Path(".").glob("*-overlap.json"))
        ],
        "official_dvol_deliveries": read("delivery-btcdvol_usdc-1.json"),
        "official_btc_usdc_delivery": read("delivery-btc_usdc-1.json"),
        "official_btc_usd_delivery": read("delivery-btc_usd-1.json"),
        "archive_funding_query_record": next(
            x[-1] for x in raw_plans if x[0] == "get_funding_rate_history"
        ),
        "products": {
            x[1]["instrument_name"]: x[-1]
            for x in raw_plans
            if x[0] == "get_instrument"
        },
        "quote_archives": snapshots["captures"],
        "quotes": {},
        "linear_greeks": [
            read(f"greeks-options_chain-{sym}.json")["sample"][0] for sym in LINEAR
        ],
        "linear_greeks_exports": [
            read(f"greeks-options_chain-{sym}.json")["source"] for sym in LINEAR
        ],
        "direct_same_instrument_archive_window": read(
            "oct1-five-instrument-prints.json"
        ),
    }
    for side in ("BTC_USDC", "BTC"):
        w = snapshots[side]["witnesses"]
        daytime = next(x for x in w if x["decision_utc"][11:13] >= "08")
        p["quotes"][side] = {
            "matched_count": len(w),
            "witnesses": [w[0], daytime, w[-1]],
        }
    p["print_overlap"] = check_prints(p)
    p["initial_sizing_diagnostic"] = size_at_one_cutoff(p)
    write(EVIDENCE, p)
    coverage = "Synchronized paid-free dated BTC call, put and BTC DVOL displayed quotes now verified for October 1, 2026, alongside exchange archival trades, Greeks and official October deliveries. A separate Deribit-published article specifies approximately 30-DTE ATM straddle and opposite DVOL sized 1:1 by dollar Vega. The prospective direction trigger, volatility-beta treatment, delta/vega roll and rebalance policy, margin, and joint exit convention remain unspecified. The quote and sizing evidence establish feasibility of a snapshot, with no qualified portfolio result."
    write(
        REPORT,
        {
            "schema": "Observed contemporaneous derivative market evidence, no qualified portfolio result",
            "coverage": [
                [
                    6170,
                    "Pending · synchronized options and DVOL quotes, complete trading policy unresolved",
                    coverage,
                ]
            ],
            "results": [],
            "catalogue_source": SOURCE,
            "supplementary_authored_initial_sizing": SUPPLEMENT,
            "direct_archive_window_summary": p["print_overlap"],
            "quote_snapshot_counts": {
                "linear_usdc": p["quotes"]["BTC_USDC"]["matched_count"],
                "inverse_btc": p["quotes"]["BTC"]["matched_count"],
            },
            "quote_scope": "October 1, 2026 first-of-month sample. Fixed 84,000 strike with the latest preceding call and put books at each DVOL quote update. Both option books are noncrossed, meet minimum displayed depths of 0.1 underlying-equivalent BTC in this audit, and are at most 60 seconds old. The counts are eligible observations of a fixed symbol study and are neither completed joint trades nor independent return samples. Quote and option-chain clocks use vendor capture arrival timestamps.",
            "futures_contract": {
                "instrument": DVOL,
                "expiry_utc": "2026-10-28T08:00:00Z",
                "official_delivery": 37.297,
                "funding": "Dated contract without periodic funding, using daily 08:00 UTC settlement and cash delivery. Archive funding query for this expired instrument denied because it is not open. Official product specification is the funding authority.",
                "expiry_index_twap_window": "07:00–08:00 UTC",
                "contract_size_btc_dvol": 0.1,
            },
            "options_contracts": {
                "symbols": list(LINEAR + INVERSE),
                "expiry_utc": "2026-10-30T08:00:00Z",
                "official_linear_delivery_index": 78119.02,
                "official_inverse_delivery_index": 78119.01,
                "expiry_index_twap_window": "07:30–08:00 UTC",
                "linear_premium_and_settlement_currency": "USDC per Deribit product specifications",
                "inverse_premium_and_settlement_currency": "BTC",
            },
            "modeled_initial_sizing_only": p["initial_sizing_diagnostic"],
            "evidence": {
                "file": EVIDENCE.name,
                "sha256": sha(EVIDENCE),
                "verifier": "verify_deribit6170.py",
            },
        },
    )


def verify(full=False):
    e, r = read(EVIDENCE), read(REPORT)
    assert (
        sha(EVIDENCE) == r["evidence"]["sha256"]
        and r["results"] == []
        and r["coverage"][0][0] == 6170
    )
    assert (
        len(e["original_ten_windows"]) == 10 and check_prints(e) == e["print_overlap"]
    )
    assert e["print_overlap"] == r["direct_archive_window_summary"]
    for side, options in (("BTC_USDC", LINEAR), ("BTC", INVERSE)):
        for i in e["quotes"][side]["witnesses"]:
            snapshot_ok(i, options, Decimal("0.1"))
    assert size_at_one_cutoff(e) == r["modeled_initial_sizing_only"]
    check_products(e)
    if full:
        verify_full_raw(e)
    print(
        "Verified ten archival windows, same-cutoff option/futures evidence, binding delivery dates and initial Vega sizing. No joint portfolio result."
    )


if __name__ == "__main__":
    if "--build" in sys.argv:
        build()
    verify(full="--full-raw" in sys.argv)
