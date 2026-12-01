"""Replay issuer-published weekly call terms on dated public BTC index evidence."""
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, UTC
from decimal import Decimal as D, localcontext
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CAMPAIGN_PATH = ROOT.parent.parent/"round68"/"fixed6165"/"campaign-fcn-static.okx.com.png"
ROUND84 = ROOT.parent.parent/"round84"/"knockin6165"/"nonpine-round84-okx-knockin-6165-benchmarks.json"
ROUND84_SHA = "bdafd695c9ddf45ca9464787d3e94d438695ac9f3f2d14d2ae6531eeaee23a19"
STEM = "nonpine-round85-okx-autocallable-6166-early-call"
FIRST = date(2026,9,2)
N = 91
DATES = [FIRST+timedelta(days=i) for i in range(N)]
HORIZON = 28
TERMS = "https://www.okx.com/en-us/help/fixed-coupon-product-terms"
CAMPAIGN = "https://www.okx.com/zh-hant/campaigns/vipfcn"


@dataclass(frozen=True)
class Profile:
    name: str
    source: str
    direction: int
    strike: D
    call: D
    relative: bool
    asset: str
    face: D
    apr: D | None


def profiles():
    return [
        Profile("campaign_absolute","Issuer BTC/USDT campaign example",1,D(85500),D(99000),False,"USDT",D(100000),D(".10")),
        Profile("campaign_normalized","Issuer BTC/USDT campaign values divided by displayed 90000 spot",1,D(".95"),D("1.10"),True,"USDT",D(100000),D(".10")),
        Profile("case_C_normalized","Legal Scenario C, bullish KO-only normalized ratios",1,D(".90"),D("1.30"),True,"USDT",D(100000),None),
        Profile("case_G_absolute","Legal Scenario G, bearish KO-only absolute strikes",-1,D(99000),D(63000),False,"BTC",D(1),None),
        Profile("case_G_normalized","Legal Scenario G, bearish KO-only normalized ratios",-1,D("1.10"),D(".70"),True,"BTC",D(1),None),
    ]


def sha(path):
    with path.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(n, obj):
    (ROOT/n).write_text(json.dumps(obj,indent=2,ensure_ascii=True,default=str)+"\n",encoding="utf8")


def venue_enclosures():
    archive = ROOT/"okx-observation-inputs"
    hash_refs, all_samples, assumed_uniform = {}, {}, {}
    for d in DATES:
        p = archive/f"{d.isoformat()}.json"
        both = load(p)
        assert len(both)==2
        hs = {str(n["request_url"]).split("/")[2] for n in both}
        assert hs == {"tr.okx.com","eea.okx.com"}
        assert all("instId=BTC-USDT&bar=1m" in n["request_url"] for n in both)
        rows,z = [sorted(n["response"]["data"],key=lambda r:int(r[0])) for n in both]
        assert rows==z and len(rows)==31
        assert all(x[-1]=="1" for x in rows)
        ts0 = int(datetime(d.year,d.month,d.day,7,30,tzinfo=UTC).timestamp())*1000
        assert [int(x[0]) for x in rows]==list(range(ts0,ts0+31*60_000,60_000))
        highs = [D(r[2]) for r in rows[:-1]] + [D(rows[-1][1])]
        lows = [D(r[3]) for r in rows[:-1]] + [D(rows[-1][1])]
        assert all(a<=b for a,b in zip(lows,highs))
        expect_all = (min(lows),max(highs))
        uniform = (min(sum(lows[:-1])/30,sum(lows)/31),max(sum(highs[:-1])/30,sum(highs)/31))
        assert expect_all[0]<=uniform[0]<=uniform[1]<=expect_all[1]
        all_samples[d]=expect_all
        assumed_uniform[d]=uniform
        hash_refs[d.isoformat()]={"sha256":sha(p),"sources":[x["request_url"] for x in both]}
    return all_samples,assumed_uniform,hash_refs


def benchmark():
    assert sha(ROUND84)==ROUND84_SHA
    data=load(ROUND84)["benchmark_compliance"]["all_prices"]
    assert sorted(data)==[d.isoformat() for d in DATES]
    return {d:(D(data[d.isoformat()]["price"]),)*2 for d in DATES}


def directed(values, sign):
    return values if sign==1 else (-values[1],-values[0])


def threshold(entry, factor, relative):
    return (entry[0]*factor,entry[1]*factor) if relative else (factor,factor)


def amount(p, days):
    scale = p.face*days/365
    return {"coupon_per_APR_percentage_point":scale/100,
            "campaign_coupon_under_published_illustrative_APR":scale*p.apr if p.apr is not None else None,
            "coupon_currency":p.asset}


def run_path(p, t, index):
    entry = index[t]
    strike=threshold(entry,p.strike,p.relative)
    call=threshold(entry,p.call,p.relative)
    sign=p.direction
    centry,dstrike,dcall=(directed(vals,sign) for vals in (entry,strike,call))
    country = {
        "entry_day":str(t),"entry_fixing_bound":entry,"strike_bound":strike,"call_bound":call,
        "contractual_maturity":str(t+timedelta(days=HORIZON)),
    }
    # A directional screen for absolute-dollar illustrations. No claim this
    # was an enforced issuer eligibility filter or a binding subscription.
    if centry[1]<dstrike[0] or centry[0]>=dcall[1]:
        return {**country,"simulated_placement":"outside_directional_fixture","possible_outcomes":[]}
    placement="directional_relation_guaranteed" if (p.relative or (
        centry[0]>=dstrike[1] and centry[1]<dcall[0])) else "possibly_direction_compatible"
    observation = [(w,t+timedelta(days=w*7)) for w in range(1,5)]
    possible, clock, finished = [], [], False
    for w,d in observation:
        interval=index[d]
        lo,hi=directed(interval,sign)
        maybe, confirmed = hi>=dcall[0], lo>=dcall[1]
        clock.append({"week":w,"obs_utc":str(d)+"T08:00:00Z","price_bound":interval,
                      "possible_call":maybe,"certain_at_this_observation_if_reached":confirmed})
        if not finished and maybe:
            possible.append({"branch":f"autocall_week_{w}" if w<4 else "call_on_maturity_week_4",
                             "cashflow_principal_currency":p.asset,"cashflow_principal_units":p.face,
                             "accrual_days":w*7,**amount(p,w*7)})
        finished |= confirmed
    if not finished:
        low,high=directed(index[observation[-1][1]],sign)
        for name, allowed in (("keep_investment_asset_at_expiry", high>=dstrike[0]),
                              ("convert_at_expiry", low<dstrike[1])):
            if not allowed:
                continue
            target=p.asset
            principal=(p.face,p.face)
            if name=="convert_at_expiry":
                target="BTC" if p.asset=="USDT" else "USDT"
                principal=(p.face/strike[1],p.face/strike[0]) if p.asset=="USDT" else (
                            p.face*strike[0],p.face*strike[1])
            possible.append({"branch":name,"cashflow_principal_currency":target,"principal_units_bound":principal,
                             "accrual_days":HORIZON,**amount(p,HORIZON)})
    assert possible
    return {**country,"simulated_placement":placement,"possible_outcomes":possible,"weekly":clock}


def evaluate(p,index):
    all_paths=[run_path(p,t,index) for t in DATES[:-HORIZON]]
    summary=Counter()
    first={}
    for row in all_paths:
        count=len(row["possible_outcomes"])
        if row["simulated_placement"]=="outside_directional_fixture":
            label="outside_directional_fixture"
        elif row["simulated_placement"]=="possibly_direction_compatible":
            label="placement_uncertain"
        elif count>1:
            label="alternative_outcomes_under_index_bounds"
        else:
            label=row["possible_outcomes"][0]["branch"]
            first.setdefault(label,row)
        summary[label]+=1
    assert sum(summary.values())==63
    return {"counts":dict(summary),"first_chronological_verified_branch_fixture":first,
            "calendar_paths":all_paths}


def get_counts(up,p):
    return up[p]["counts"]


def main():
    raw,uniform,receipts=venue_enclosures()
    public_usd=benchmark()
    variant=profiles()
    all_v={p.name:evaluate(p,raw) for p in variant}
    uniform_v={p.name:evaluate(p,uniform) for p in variant}
    benchmarks={p.name:evaluate(p,public_usd) for p in variant}
    assert len(receipts)==91
    one=benchmarks["campaign_normalized"]["first_chronological_verified_branch_fixture"]
    assert one["autocall_week_3"]["entry_day"]=="2026-09-02"
    assert one["autocall_week_3"]["weekly"][2]["price_bound"][0]==D("86197.0723561736009868")
    assert one["autocall_week_3"]["possible_outcomes"][0]["accrual_days"]==21
    assert one["autocall_week_3"]["possible_outcomes"][0]["campaign_coupon_under_published_illustrative_APR"]==D(100000)*21/365*D(".10")
    assert get_counts(benchmarks,"campaign_normalized")=={
        "autocall_week_3":4,"keep_investment_asset_at_expiry":22,"autocall_week_1":3,
        "autocall_week_2":1,"convert_at_expiry":33}
    assert get_counts(benchmarks,"case_G_absolute")=={
        "keep_investment_asset_at_expiry":51,"call_on_maturity_week_4":7,"autocall_week_3":5}
    assert get_counts(benchmarks,"case_G_normalized")=={"keep_investment_asset_at_expiry":62,"convert_at_expiry":1}
    assert get_counts(benchmarks,"case_C_normalized")=={"keep_investment_asset_at_expiry":40,"convert_at_expiry":23}
    for shape in (all_v,uniform_v,benchmarks):
        abs_shape=get_counts(shape,"campaign_absolute")
        assert not any("autocall" in branch for branch in abs_shape)
    authorized=all_v["campaign_normalized"]
    assert "autocall_week_3" in authorized["counts"]
    early = authorized["first_chronological_verified_branch_fixture"]["autocall_week_3"]
    assert early["entry_day"]=="2026-09-02"
    lower_call,higher_call=early["call_bound"]
    assert all(D(x["price_bound"][1])<lower_call for x in early["weekly"][:2])
    assert early["weekly"][2]["price_bound"][0]>=higher_call
    assert early["possible_outcomes"][0]["cashflow_principal_currency"]=="USDT"

    # Keep the exact options comparator separate from the authored BTC/USDT path.
    # Coverage contains no realized, booked, or scored P&L.
    bounds_count = authorized["counts"]
    known_early = sum(bounds_count.get(f"autocall_week_{i}",0) for i in (1,2,3))
    boxed = uniform_v["campaign_normalized"]["counts"]
    coverage = [[6166,"Pending · dated KO branch calculations, accepted OTC note unverified",
                 f"Issuer BTC/USDT campaign ratio on 91 matching daily windows gives {known_early} certain early calls in 63 hypothetical four-week paths. Original 99,000 barrier never reached. Dated accepted pricing and coupon/principal credits remain required."]]
    info = {
        "id":6166,"coverage":coverage,"results":[],
        "source":{
            "campaign":CAMPAIGN,"legal_terms":TERMS,"campaign_image_sha256":sha(CAMPAIGN_PATH),
            "binding_acceptance":"https://www.okx.com/help/structured-products-subscription-terms",
            "dated_launch":"https://www.okx.com/en-us/help/okx-otc-structured-products-now-live",
            "public_settlement_method":"https://www.okx.com/en-gb/help/okx-announcement-on-the-adjustment-to-the-calculation-method-of-delivery",
            "R84_BTCUSD_option_fix_archive_sha256":ROUND84_SHA,
        },
        "scope":"Issuer samples contain actual published branches, not a signed term sheet. This analysis evaluates closed hypothetical cashflow branches on dated genuine market inputs, without trading or claiming a paid coupon.",
        "campaign_asset_pair_verified":"The earlier public campaign image explicitly shows BTC/USDT, $90,000 example spot, 10% annualized coupon, up call 99,000, strike 85,500, four weekly observations and three possible branches. Operator quote may vary. Initial 100,000 USDT is a transparent model amount based on earlier OTC announcement.",
        "sample_selection":"All consecutive four-week paths fully enclosed within the previously frozen 91-date BTC/USD public fixings series, September 2 to December 1 2026 inclusive. The same calendar is used for BTC/USDT. No post-results grouping or new entry picking. On each start use only its 08:00 fixing/enclosure as spot proxy.",
        "scope_exclusions":"ETF-linked autocallable notes with contingent coupon or separate redemption premium, listed delivery options, and the separate OKX Snowball subscriptions have distinct terms. None identified an accepted instance of this fixed-coupon OTC note.",
        "published_profiles":{p.name:{f:getattr(p,f) for f in p.__dataclass_fields__} for p in variant},
        "actual_BTC_USDT_observation_evidence":{
            "purpose":"Use actual published pair in the campaign and retain complete micro-level candle enclosures without substituting BTC/USD.",
            "n_quote_days":91,"n_candle_rows_each_host_including_endpoint":91*31,
            "endpoint":"GET /api/v5/market/history-index-candles",
            "checked_window_utc":"07:30:00 through 08:00:00",
            "days":{str(d):raw[d] for d in DATES},
            "conditional_uniform_sampling_days":{str(d):uniform[d] for d in DATES},
            "raw_two_host_capture_sha256":receipts,
            "time_weights":"Unweighted min/max ranges contain any nonnegative intra-window average. Optional second sensitivity uses regular samples per minute. It bounds either omission or inclusion of one 08:00 endpoint. Issuer cadence for individual OTC orders is not inferred.",
        },
        "conditional_autocall_comparisons":{
            "BTC_USDT_all_moment_enclosures":all_v,
            "BTC_USDT_uniform_time_assumption":{p:{"counts":v["counts"],
                 "first_examples":v["first_chronological_verified_branch_fixture"]} for p,v in uniform_v.items()},
            "listed_BTC_USD_separate_exact_point_benchmark":{p:{"counts":v["counts"],
                 "first_examples":v["first_chronological_verified_branch_fixture"]} for p,v in benchmarks.items()},
        },
        "coupon_policy":"Coupon accrued in funded asset at 7×week days over 365, payment date included when first KO occurs, then future weekly coupons stop. Week four KO is at maturity and does not shorten accrual. Outcome sets list conservative possibilities because exact index weighting is unknown and the same reference links both levels. Preflight on absolute terms is a modeled convention using directional placement. No assumed offerable APR for legal Case C or G. Campaign coupon 10% is an illustrative quote only, and pictured four-week scenario is used.",
        "details_needed":"Provide accepted, dated order type, pricing, trade date, amount, currency, strike, all KO/KI dates and barriers, final term coupon, rounding, fees and calculation source with settlement credit and interim coupon credits. An observation benchmark alone cannot make the note attributable.",
    }
    save(STEM+".json",info)
    save(STEM+"-workbook.json",{"coverage":coverage,"results":[],"source_report":STEM+".json"})
    print("Complete dates",len(receipts),"paths",63)
    for p in variant:
        print(p.name,get_counts(all_v,p.name),get_counts(uniform_v,p.name),get_counts(benchmarks,p.name))
    print("First certain BTC/USDT 21-day call",early["entry_day"],early["weekly"][2],early["possible_outcomes"][0])
    print("Report",sha(ROOT/(STEM+".json")))
    print("Workbook",sha(ROOT/(STEM+"-workbook.json")))


if __name__=="__main__":
    with localcontext() as c:
        c.prec=40
        main()
