from collections import Counter
from decimal import Decimal
from datetime import datetime,date,timedelta,UTC
from fractions import Fraction as Q
from pathlib import Path
import hashlib
import json

R="nonpine-round77-okx-btc-knockin-fixed-coupon-6165.json"
W="nonpine-round77-okx-btc-knockin-fixed-coupon-6165-workbook.json"
E="okx-btc-knockin-market-evidence-6165.json"

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def doc(p):
    return json.loads(Path(p).read_bytes())

def z(s):
    return Q(Decimal(s))

def same(a,s):
    assert abs(a-z(s))<Q(1,10**21)

def windows(a):
    if a is False:
        return
    assert isinstance(a,list)

def run():
    r,w,e=map(doc,(R,W,E))
    assert r["evidence"]=={"name":E,"sha256":sha(E)}
    assert w["source_report"]=={"path":R,"sha256":sha(R)}
    assert w["coverage"]==r["coverage"]
    assert not w["results"] and not r["results"]
    assert r["catalogue_id"]==6165 and r["product_rules_for_bounded_payoff"]["published_actual_coupon_percent"] is None
    lo,hi=map(date.fromisoformat,e["scope_utc_inclusive"])
    assert lo==date(2026,5,7) and hi==date(2026,11,30)
    scope=[(lo+timedelta(days=n)).isoformat() for n in range((hi-lo).days+1)]
    assert len(scope)==208
    fine=e["barrier_targeted_minutes"]
    assert len(fine)==r["degree_of_evidence"]["confirmed_cross_host_30m_pair_windows"]==140
    visited=set()
    branch_map={}
    r0=r["product_rules_for_bounded_payoff"]
    assert r0["knock_in"]==63000 and int(r0["strike_USD"])==81000 and r0["call"] is None
    N=100000
    tenor=28
    for s,ds in e["daily_and_targeted_half_hour_enclosures"].items():
        assert tuple(ds)==tuple(scope)
        bounds={}
        full_daily={}
        for d,v in ds.items():
            want=(z(v["daily"][0]),z(v["daily"][1]))
            full_daily[d]=want
            same_day=f"{s}:{d}"
            if same_day in fine:
                k=fine[same_day]
                a=k["minutes_low_high_or_last_open"]
                assert k["both_hosts_returned_confirmed_data"] and len(a)==31
                start=int(datetime.fromisoformat(d+"T07:30:00+00:00").timestamp()*1000)
                assert [r[0] for r in a]==[start+i*60000 for i in range(31)]
                assert a[-1][1]==a[-1][2]
                data=(min([z(row[1]) for row in a]),max([z(row[2]) for row in a]))
                assert want[0]<=data[0]<=data[1]<=want[1]
                assert data==tuple(map(z,k["bounds"]))
                visited.add(same_day)
            else:
                data=want
            assert v["uses_30m"]==(same_day in fine)
            assert data==tuple(map(z,v["product_like_window_or_daily"]))
            bounds[d]=data
        symbol=r["full_history_bounds_table"][s]
        assert symbol["number_of_date_scenarios"]==180
        cases=Counter(); ki=Counter(); norm=Counter()
        mins=[]
        maxima_lows=[]
        dfalse=0
        ambiguous=[]
        for i,start in enumerate(scope[:-tenor]):
            horizon=scope[i+1:i+1+tenor]
            expiry=horizon[-1]
            ea,eb=bounds[expiry]
            possible=[d for d in horizon if bounds[d][0]<=63000]
            sure=[d for d in horizon if bounds[d][1]<=63000]
            ki["confirmed_KI" if sure else "possibly_KI" if possible else "excludes_KI"]+=1
            branch="BTC_principal_definite" if sure and eb<81000 else "both_currency_branches_possible" if possible and ea<81000 else "stable_principal"
            cases[branch]+=1
            if branch=="both_currency_branches_possible":
                ambiguous.append(start)
            if not possible and any(full_daily[t][0]<=63000 for t in horizon):
                dfalse+=1
            a,b=bounds[start]
            assert all(bounds[t][0]>Q(7,10)*b for t in horizon)
            norm["stable_principal"]+=1
            lower=N*(ea/81000-1) if branch!="stable_principal" else 0
            upper=N*(eb/81000-1) if branch=="BTC_principal_definite" else 0
            mins.append(lower)
            maxima_lows.append(upper)
            if start==symbol["tightened_most_adverse_principal_example"]["hypothetical_order_start_utc"]:
                p=symbol["tightened_most_adverse_principal_example"]
                assert p["expiry_utc"]==expiry and p["first_certain_KI"]==sure[0] and p["first_possible_KI"]==possible[0]
                assert [ea,eb]==list(map(z,p["terminal_index_bounds"]))
                same(lower,p["principal_USDT_mark_change_pro_rata_normalized_100000_before_coupon_and_fees"][0])
                same(upper,p["principal_USDT_mark_change_pro_rata_normalized_100000_before_coupon_and_fees"][1])
                same(-upper*Q(365*100,N*28),p["required_break_even_coupon_APR_percent_before_separate_expenses"][0])
                same(-lower*Q(365*100,N*28),p["required_break_even_coupon_APR_percent_before_separate_expenses"][1])
        abs_=symbol["absolute_example"]
        assert cases==abs_["branches"] and ki==abs_["path_monitoring"]
        assert dict(norm)==symbol["entry_ratio_sensitivity"]["branches"]=={"stable_principal":180}
        assert dfalse==symbol["whole_day_intraday_low_false_KI_signals_against_official_observation_bounds"]
        assert min(mins)<0
        same(min(mins),abs_["lowest_principal_mark_change_range"])
        same(-min(mins)*Q(365*100,N*28),abs_["upper_breakeven_coupon_APR_pct_worst_scope"])
        same(-min(maxima_lows)*Q(365*100,N*28),abs_["lower_breakeven_coupon_APR_pct_worst_scope"])
        assert ambiguous==r["pair_specific_differentiator"]["uncertain_legal_calendar_issues_by_pair"][s]
        branch_map[s]=dict(cases)
    assert visited==set(fine)
    q=r["pair_specific_differentiator"]
    assert q["cutoff_comparator_UTC"]=="2026-08-16"
    assert list(map(z,q["matched_intrawindow_bounds"]["BTC-USDT"]))[0]>63000
    assert list(map(z,q["matched_intrawindow_bounds"]["BTC-USD"]))[1]<63000
    assert branch_map["BTC-USDT"]=={"stable_principal":71,"both_currency_branches_possible":12,"BTC_principal_definite":97}
    assert branch_map["BTC-USD"]=={"stable_principal":69,"both_currency_branches_possible":1,"BTC_principal_definite":110}
    print("Verified 208 days per pair, 140 matched observation windows, all 180 fixed/relative pathways per index, break-even coupon math, and no scored trade rows.")

if __name__=="__main__":
    run()
