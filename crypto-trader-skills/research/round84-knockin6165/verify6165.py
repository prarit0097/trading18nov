"""Verify benchmark and bound evidence without scoring a private structured contract."""
import json
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D, localcontext
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT / "input-evidence6165.json"
STEM = "nonpine-round84-okx-knockin-6165-benchmarks"
HOSTS = ["openapi.okx.com", "us.okx.com", "tr.okx.com"]
DERIVATIVE_PATH = "/api/v5/public/delivery-exercise-history"
TODAY_QUERY = "instType=OPTION&instFamily=BTC-USD&after=1796112060000&limit=100"
KI, STRIKE, A = D(63000), D(81000), D(100_000)
N = 28


def digest(path):
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(name, obj):
    (ROOT/name).write_text(json.dumps(obj,indent=2,default=str,ensure_ascii=True)+"\n",encoding="utf8")


def iso_date(ts):
    return datetime.fromtimestamp(int(ts)/1000,UTC).date().isoformat()


def lower_upper_sum(rows):
    lows, highs = [D(r[1]) for r in rows], [D(r[2]) for r in rows]
    assert len(rows)==31 and all(lo<=hi for lo,hi in zip(lows,highs))
    stamps = [int(r[0]) for r in rows]
    start = datetime.fromtimestamp(stamps[0]/1000,UTC)
    assert (start.hour,start.minute,start.second)==(7,30,0)
    assert stamps == list(range(stamps[0],stamps[0]+31*60_000,60_000))
    assert lows[-1]==highs[-1]
    nlo, nhi = sum(lows[:-1])/30, sum(highs[:-1])/30
    # Bracket both a half-open uniform sampling scheme and one with the endpoint.
    wlo = min(nlo,sum(lows)/31)
    whi = max(nhi,sum(highs)/31)
    return (wlo,whi), (nlo,nhi)


def benchmark():
    payloads, md = [], {}
    for host in HOSTS:
        path = ROOT / f"dated-option-history-{host}.json"
        data = read(path)
        assert data["code"] == "0" and len(data["data"]) == 91
        md[host]={"sha256":digest(path),"url":f"https://{host}{DERIVATIVE_PATH}?{TODAY_QUERY}"}
        payloads.append(data["data"])
    assert all(p == payloads[0] for p in payloads)
    quotes = {}
    kinds = Counter()
    option_count = 0
    for item in payloads[0]:
        t = int(item["ts"])
        iso = iso_date(t)
        dt = datetime.fromtimestamp(t/1000,UTC)
        assert (dt.hour,dt.minute,dt.second,dt.microsecond)==(8,0,0,0)
        tag = dt.strftime("%y%m%d")
        assert len({r["insId"] for r in item["details"]})==len(item["details"])
        assert all(r["insId"].startswith(f"BTC-USD-{tag}-") for r in item["details"])
        values = {D(r["px"]) for r in item["details"]}
        assert len(values)==1 and iso not in quotes
        kinds.update(r["type"] for r in item["details"])
        option_count += len(item["details"])
        quotes[iso] = {"price":values.pop(),"n_option_contracts":len(item["details"]), "ts":t}
    first,last = date(2026,9,2),date(2026,12,1)
    assert sorted(quotes)==[(first+timedelta(days=i)).isoformat() for i in range((last-first).days+1)]
    assert kinds == {"exercised":3161,"expired_otm":3161} and option_count==6322
    return quotes,md,kinds


def classify(dates, strike, ki):
    values = list(dates)
    result = {}
    for i,entry in enumerate(values[:-N]):
        times = values[i+1:i+N+1]
        lows = [t for t in times if dates[t][0] <= ki]
        highs = [t for t in times if dates[t][1] <= ki]
        o = times[-1]
        a,b = dates[o]
        branch = "cash"
        if lows and a < strike:
            branch = "deliver_BTC" if highs and b < strike else "ambiguous"
        result[entry] = {
            "expiry":o,
            "possible":lows[0] if lows else None,
            "certain":highs[0] if highs else None,
            "branch":branch,
         }
    assert len(result)==180
    return result


def totals(report):
    return dict(Counter(item["branch"] for item in report.values()))


def economics(maturity):
    btc = A/STRIKE
    value = maturity*btc
    pnl_before_coupon = value-A
    gain_per_apr_point = A/100*N/365
    return {"settlement_BTC_proxy":btc,"exercise_index_for_valuation_proxy":maturity,
            "BTC_principal_value_USDT_proxy":value,"principal_value_change_USDT_proxy":pnl_before_coupon,
            "break_even_coupon_APR_pct_excluding_fees_proxy":-pnl_before_coupon/gain_per_apr_point,
            "fixed_coupon_USDT_per_APR_percentage_point":gain_per_apr_point}


def main():
    original = read(BASE)
    overall_refined = original["barrier_targeted_minutes"]
    assert len(overall_refined)==140
    source = original["daily_and_targeted_half_hour_enclosures"]
    quotes, md, kinds = benchmark()
    results, overlaps = {}, []
    for pair in source:
        loose, tighter, public_fix_sensitivity, affected = {}, {}, {}, []
        for day,p in sorted(source[pair].items()):
            old = tuple(map(D,p["product_like_window_or_daily"]))
            loose[day] = old
            w = overall_refined.get(f"{pair}:{day}")
            chosen = old
            if w:
                assert p["uses_30m"] and w["both_hosts_returned_confirmed_data"]
                assert list(old)==list(map(D,w["bounds"]))
                chosen, half_open = lower_upper_sum(w["minutes_low_high_or_last_open"])
                assert old[0]<=chosen[0]<=chosen[1]<=old[1]
                if old[0] <= KI < old[1]:
                    affected.append({"UTC_date":day,"widest_possible_bound":old,
                                     "uniform_sampling_conditional_bound":chosen})
                if pair=="BTC-USD" and day in quotes:
                    public = quotes[day]["price"]
                    assert half_open[0]<=public<=half_open[1]
                    overlaps.append({"date":day,"public_derivative_index":public,"bounds":half_open})
            tighter[day] = chosen
            public_fix_sensitivity[day] = chosen
            if pair=="BTC-USD" and day in quotes:
                px = quotes[day]["price"]
                assert chosen[0] <= px <= chosen[1]
                public_fix_sensitivity[day] = (px,px)
        widest,uniform,proxy = (classify(data,STRIKE,KI) for data in (loose,tighter,public_fix_sensitivity))
        unresolved = {}
        for entry, result in uniform.items():
            if result["branch"]!="ambiguous":
                continue
            end = result["expiry"]
            unresolved[entry] = {"expiry":end,"remaining_ambiguous_barrier_dates":
                sorted(d for d,(lo,hi) in tighter.items() if entry<d<=end and lo<=KI<hi),
                "conditional_expiry_interval":tighter[end]}
        results[pair] = {
            "permissive_R77": totals(widest), "uniform_sampling_assumption":totals(uniform),
            "public_option_index_used_as_price_sensitivity":totals(proxy) if pair=="BTC-USD" else None,
            "resolved_start_dates_under_uniform_assumption": {
                day:{"R77":widest[day],"conditional_uniform":r}
                for day, r in uniform.items() if r["branch"] != widest[day]["branch"]},
            "remaining_unresolved_start_dates":unresolved,"narrowed_straddling_observation_windows":affected,
            "2026_11_21_expiry": {
                "R77":loose["2026-11-21"],"conditional_uniform":tighter["2026-11-21"],
                "option_benchmark":quotes["2026-11-21"]["price"] if pair=="BTC-USD" else None,
                "illustrative_principal_bounds_after_fixed_strike":list(map(economics,tighter["2026-11-21"])),
            },
        }
    assert len(overlaps)==34
    assert results["BTC-USDT"]["uniform_sampling_assumption"] == {"cash":71,"deliver_BTC":98,"ambiguous":11}
    assert results["BTC-USD"]["uniform_sampling_assumption"] == {"cash":69,"deliver_BTC":111}
    assert all(v["remaining_ambiguous_barrier_dates"]==["2026-08-14"] for v in results["BTC-USDT"]["remaining_unresolved_start_dates"].values())
    px = quotes["2026-11-21"]["price"]
    assert px == D("58004.2681271767217166")
    assert quotes["2026-11-21"]["n_option_contracts"] == 62
    assert quotes["2026-11-20"]["price"] == D("61677.0862709764613132") <= KI
    assert quotes["2026-11-21"]["price"] < STRIKE
    coverage = [[6165,"Pending · corroborated OKX BTC/USD option fixing, accepted FCN unverified",
                 "Ninety-one public BTC/USD 08:00 UTC option fixings agree across three OKX domains and 34 overlap the FCN observation windows. The example’s adverse maturity fixing can be corroborated as a benchmark, but actual note acceptance, underlying, coupon and settled balances are still required."]]
    report = {
        "id":6165,"coverage":coverage,"results":[],
        "scope":"Additional calculation evidence for OKX catalogue note. The listed BTC/USD option index is a public benchmark and a conditional comparable observation. No note order or settled account receipt was recovered.",
        "sources":{
            "underlying_FCN_terms":"https://www.okx.com/en-us/help/fixed-coupon-product-terms",
            "structured_subscription_master_order_acceptance":"https://www.okx.com/help/structured-products-subscription-terms",
            "AU_binding_terms":"https://www.okx.com/en-au/help/fixed-coupon-product-terms-au",
            "listed_delivery_method_change":"https://www.okx.com/en-gb/help/okx-announcement-on-the-adjustment-to-the-calculation-method-of-delivery",
            "listed_delivery_rules":"https://www.okx.com/en-gb/help/iv-introduction-to-delivery-exercise-rules-6-20-2022",
            "earlier_OKX_index_receipt_sha256":digest(BASE),
            "public_benchmark_return_sources":md,
        },
        "benchmark_compliance":{
            "observation_UTC":"07:30 to 08:00; UTC+8 15:30 to 16:00",
            "listed_method":"OKX listed delivery/exercise methodology moved to 200ms grid in same half-hour on March 18, 2026. The public option quotes exactly match across domains, including exercise and OTM-expiry records. An accepted fixed-coupon contract can override index source and convention and its calculation agent handles fallbacks.",
            "price_series_between_inclusive":["2026-09-02","2026-12-01"],
            "n_option_contracts":sum(kinds.values()),"contract_result_counts":kinds,"n_fixed_price_days":len(quotes),
            "confirmed_previous_1min_window_overlap":overlaps,
            "all_prices":quotes,
            "history_BTC_USDT_attempts":{
                "dates_checked":["2026-08-14","2026-11-21"],"public_FUTURES_family":"BTC-USDT",
                "openapi_aug14_sha256":digest(ROOT/"delivery-openapi.okx.com-FUTURES-BTC-USDT-aug14.json"),
                "openapi_latest_no_filter_sha256":digest(ROOT/"delivery-openapi.okx.com-FUTURES-BTC-USDT-recent.json"),
                "us_latest_no_filter_sha256":digest(ROOT/"delivery-us.okx.com-FUTURES-BTC-USDT-recent.json"),
                "reply":"The requests returned status 200 and code 0 with an empty array. Unable to infer any OTC activity or non-issuance from it."
            }
        },
        "conditional_refinement_all_180_note_dates":results,
        "conditional_refinement_assumptions":{
            "weighting":"Treat an uninterrupted 30-minute observation as regularly spaced, with a whole-number count per minute. Optional 08:00 endpoint as one extra equally weighted sample is bracketed. If actual cadence, index, or disruption logic differs, use issuer's accepted terms. Non-window dates retain whole-day extrema.",
            "strike_USDT_or_USD_proxy":STRIKE,"knock_in_level_USDT_or_USD_proxy":KI,
            "calendar_tenor_days":N,"valuation_notional_USDT_proxy":A,
        },
        "worst_illustrative_USD_maturity_benchmark":{
            "assumed_trade_date":"2026-10-24","intermediate_public_KI_reference_2026_11_20":quotes["2026-11-20"],
            "public_maturity_option_2026_11_21":quotes["2026-11-21"],"proxy_cash_equivalence":economics(px),
            "scope":"Assumes cited sample strike and barrier, agreement of accepted FCN with the public listed fixing, and no disruption. USDT face is modeled at unit value for the BTC/USD reference. This is a principal conversion stress, without a coupon, commission or account credit.",
        },
        "alternate_issuer_diagnostics":{
            "GenTwo_SHA256_Issuer_SPC":{
                "source":"https://gentwo.com/product-spotlights/product-spotlight-barrier-reverse-convertible-on-btc/",
                "facts":"Single BTC/USD fixed coupon held to maturity using Deribit 08:00 benchmark. European maturity-only barrier and cash settlement. Dated numeric strike, coupon, and confirmation not public in the example.",
            },
            "Helveteq_CH1343290081":{
                "fact_sheet":"https://helveteq.com/wp-content/uploads/2024/05/factsheet_mbrc3.pdf",
                "KID":"https://helveteq.com/wp-content/uploads/2024/05/KID_CH1343290081.pdf",
                "facts":"Dated 2024 BTC/ETH worst-of, 70% American barrier, USD cash and 15% advertised fixed coupon by maturity. Different underlying set and payout regime. No actual payment record or legally binding final terms established here.",
            },
        },
        "needed_to_close":"A dated accepted single-BTC fixed-coupon confirmation with actual issuer, pricing, investment and settlement currencies, KI barrier, strike, reference and clock, coupon amount/pay dates, then the linked calculation/credit for coupons, principal and any fees. Public benchmark data and illustrations cannot authenticate an order.",
    }
    for host in ("openapi.okx.com","us.okx.com"):
        assert read(ROOT/f"delivery-{host}-FUTURES-BTC-USDT-recent.json")=={"code":"0","data":[],"msg":""}
    assert read(ROOT/"delivery-openapi.okx.com-FUTURES-BTC-USDT-aug14.json")=={"code":"0","data":[],"msg":""}
    save(STEM+".json",report)
    save(STEM+"-workbook.json",{"coverage":coverage,"results":[],"source_report":STEM+".json"})
    print("Verified",len(quotes),"common fixings,",len(overlaps),"minute interval cross-checks",sum(kinds.values()),"contract rows.")
    print("Expiry proxy",economics(px))
    print("Report",digest(ROOT/(STEM+".json")))
    print("Companion",digest(ROOT/(STEM+"-workbook.json")))


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec=40
        main()
