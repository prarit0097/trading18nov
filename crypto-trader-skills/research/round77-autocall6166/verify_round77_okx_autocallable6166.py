from datetime import date,datetime,timedelta,UTC
from fractions import Fraction
from decimal import Decimal
from collections import Counter
from pathlib import Path
import hashlib
import json

R="nonpine-round77-okx-autocallable-6166.json"
W="nonpine-round77-okx-autocallable-6166-workbook.json"
E="okx-autocallable-6166-market-evidence.json"

def doc(p):
    return json.loads(Path(p).read_bytes())

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def ar(x):
    return Fraction(Decimal(x))

def run():
    r,w,e=map(doc,(R,W,E))
    assert r["evidence"]=={"name":E,"sha256":sha(E)}
    assert w["source_report"]=={"path":R,"sha256":sha(R)}
    assert w["coverage"]==r["coverage"] and w["coverage"][0][0]==6166
    assert not w["results"] and not r["results"]
    begin,end=map(date.fromisoformat,e["complete_launch_to_cutoff_daily_scope"])
    assert [begin.isoformat(),end.isoformat()]==["2026-05-07","2026-11-30"]
    inputs=r["indicative_campaign_product_fields_only"]
    ten=inputs["hypothetical_tenor_days"]
    asof=begin+timedelta(days=ten)
    assert ten==28 and asof.isoformat()=="2026-06-04"
    notional=ar(inputs["notional_for_stress_USDT"])
    strike=ar(inputs["exercise_or_conversion_strike_USD"])
    call=ar(inputs["KO_USD"])
    coupon=ar(inputs["annual_coupon_rate"])*ten/365
    zero=strike*(1-coupon)
    assert abs(ar(inputs["conditional_marked_USDT_break_even_BTC_price_before_fees"])-zero)<Fraction(1,10**22)
    assert abs(ar(inputs["conditional_gross_coupon_USDT"])-notional*coupon)<Fraction(1,10**22)
    assert call==99000 and strike==85500 and notional==100000
    checked=set()
    assert len(e["threshold_windows"])==32
    for sym,v in e["daily_witnesses"].items():
        d=v["full_launch_dates_low_high"]
        assert list(d)==[(begin+timedelta(days=i)).isoformat() for i in range(208)]
        h=max(ar(v[1]) for v in d.values())
        summary=r["launch_period_market_envelope_findings"][sym]
        assert h==ar(summary["highest_observed_index"])
        assert h<ar(inputs["starting_reference_USD_example"])<call
        branch_counts=Counter()
        mark_sign=Counter()
        for k,p0 in d.items():
            kd=date.fromisoformat(k)
            if kd<asof:
                continue
            lim,kup=map(ar,p0)
            if any(lim<=z<=kup for z in (zero,strike)):
                key=f"{sym}:{k}"
                checked.add(key)
                y=e["threshold_windows"][key]
                k1=int(datetime.fromisoformat(k+"T07:30:00+00:00").timestamp()*1000)
                dat=y["minutes"]
                assert len(dat)==31 and len(set(y["first_party_archive"]))==2
                assert [int(t[0]) for t in dat]==list(range(k1,k1+31*60000,60000))
                assert all(t[-1]=="1" for t in dat)
                xmin=min([ar(v[3]) for v in dat[:-1]]+[ar(dat[-1][1])])
                xmax=max([ar(v[2]) for v in dat[:-1]]+[ar(dat[-1][1])])
                assert lim<=xmin<=xmax<=kup
                assert xmin==ar(y["low_bound"]) and xmax==ar(y["high_bound"])
            else:
                xmin,xmax=lim,kup
            if xmin>=strike:
                b="cash_at_expiry"
            elif xmax<strike:
                b="BTC_delivery"
            else:
                b="unresolved_against_strike"
            branch_counts[b]+=1
            low=notional*(min(xmin/strike,1)+coupon-1)
            high=notional*(min(xmax/strike,1)+coupon-1)
            mark_sign["above_zero" if low>0 else "below_zero" if high<0 else "spans_zero"]+=1
        assert summary["possible_28d_maturity_dates"]==sum(branch_counts.values())==180
        assert branch_counts==summary["maturity_branch_bounds"]=={"BTC_delivery":176,"cash_at_expiry":3,"unresolved_against_strike":1}
        assert mark_sign==summary["marked_before_external_fees_sign_bounds"]=={"below_zero":174,"above_zero":6}
    assert checked==set(e["threshold_windows"])
    x=e["separate_listed_options_exercise"]
    z=r["independent_same_clock_price_comparator"]
    assert x==z and x["matched_rows"]==62 and x["date_utc"]=="2026-10-06"
    assert x["named_instrument_class"]=="listed BTC-USD options only"
    p=ar(x["official_btc_usd_option_exercise_index"])
    assert p<strike
    assert {i["type"] for i in x["sampled_contracts_at_strike"]}=={"exercised","expired_otm"}
    assert all(ar(i["px"])==p for i in x["sampled_contracts_at_strike"])
    print("Verified 208 days per OKX index, 32 dual-host 31-point observations, 180 conditional maturity paths each, the separate option-exercise reference, and Pending workbook status.")

if __name__=="__main__":
    run()
