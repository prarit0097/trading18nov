"""Audit offer-level bounds and calculate conditional win fractions among admitted baskets."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from itertools import product
import gzip
import json

from basket_replay import plan,reserve
from btc_print_check_replay import leg,match
from btc_print_checks import classify
from dollar_anchor import get_signals
from shock_recovery import classify as shock, indexed

ROOT=Path(__file__).resolve().parent
S=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
VETO={"inactive_prior","planning_veto","entry_insufficient","reserve_veto"}
FILES={"btc_print":("btc_print_markets.json.gz","btc_print_results.json.gz"),
    "dollar_anchor":("dollar_anchor_markets.json.gz","dollar_anchor_results.json.gz"),
    "shock_recovery":("shock_recovery_inputs.json.gz","shock_recovery_results.json")}


def read(name):
    payload=(ROOT/name).read_bytes()
    return json.loads(gzip.decompress(payload) if name.endswith(".gz") else payload)


def clock_signs(family,block,pack):
    if family=="dollar_anchor":return get_signals(read("dollar_anchor_inputs.json.gz"))[block][1]["primary"]
    if family=="btc_print":
        from lag_response import clocks
        f=read("btc_print_flow.json.gz")
        table={r[0]:r for day in f["days"] for r in day["minutes"]}
        return [(t,dict.fromkeys(S,s)) for t in clocks(block) if (s:=classify(t,table)[1])]
    signals=[];table=indexed(pack["demo"])
    for t in pack["schedule"]:
        why,side=shock(t,table)
        if why=="candidate":signals.append((t,side))
    return signals


def score(t,sides,table,tape,meta):
    past={s:[table[s].get(t-60)] for s in S}
    if any(not a[0] or a[0]["volume"]<=0 for a in past.values()):return "inactive_prior",{}
    permissions=plan(past,sides,t,meta,D("136.80"),D(0))
    if permissions is None:return "planning_veto",{}
    if any(t not in tape[s] or tape[s][t][5]<3 for s in S):return "entry_insufficient",{}
    prices={s:D(str(tape[s][t][1])) for s in S}
    if reserve(permissions[0],prices,sides,meta,D("136.80"),D(0)) is None:return "reserve_veto",{}
    legs={}
    for s in S:
        status,result=leg(tape,meta[s],s,t,sides[s])
        legs[s]={"status":status,"side":sides[s]}
        if result:
            legs[s]["net"]=result["net"]
            legs[s]["stress"]=result["gross"]-1.5*(result["fee"]+result["drag"])
    return "settled" if all(p["status"]=="modeled" for p in legs.values()) else "unknown_exit",legs


def val(policy,cost):
    status,legs=policy
    if status=="unknown_exit":return None
    if status in VETO:return 0.
    return sum(r[cost] for r in legs.values())


def pct_bounds(values,denominator):
    return [100*x/denominator for x in values] if denominator else None


def audit(rows,pub,cost):
    lower=upper=shared_low=shared_high=shared_pairs=0
    joint=Counter();individual=defaultdict(list);status=defaultdict(Counter)
    unknown_delta=unknown_shared=False;common=all_delta=shared_delta=0.
    matched_admissions=0
    for t,same,a,b in rows:
        x,y=val(a,cost),val(b,cost)
        for name,policy,v in (("candidate",a,x),("long",b,y)):
            status[name][policy[0]]+=1
            if v is not None:individual[name].append(v)
        if a[0] not in VETO and b[0] not in VETO:matched_admissions+=1
        if x is None or y is None:
            joint["identical_unknown" if same else "different_unknown"]+=1
        else:
            joint[("win" if x>0 else "no_win")+"_"+("win" if y>0 else "no_win")]+=1
        if x is not None and y is not None:
            lo=hi=int(x>0)-int(y>0);common+=x-y;all_delta+=x-y
        elif same:lo=hi=0
        else:
            ps=[(int(p>0),) if p is not None else (0,1) for p in (x,y)]
            opts=[z-w for z,w in product(*ps)]
            lo,hi=min(opts),max(opts);unknown_delta=True
        lower+=lo;upper+=hi
        dlo,dhi=lo,hi
        if x is not None and y is not None:shared_delta+=x-y
        elif not same:
            am={s for s,r in a[1].items() if r["status"]!="modeled"};bm={s for s,r in b[1].items() if r["status"]!="modeled"}
            if am and am==bm and all(a[1][s]==b[1][s] for s in am):
                # Same contract, side, quantity, time and model. Different strategies carry the identical unknown leg.
                other=sum(a[1][s][cost]-b[1][s][cost] for s in S if s not in am)
                shared_pairs+=1;shared_delta+=other
                dlo,dhi=min(0,(other>0)-(other<0)),max(0,(other>0)-(other<0))
            else:unknown_shared=True
        shared_low+=dlo;shared_high+=dhi
    assert pub["offers"]==len(rows) and pub["distinct_utc_dates"]==len({t//86400 for t,*_ in rows})
    assert pub["identical_directions"]==sum(same for _,same,_,_ in rows)
    assert pub["paired"]==dict(joint) and pub["delta_win_count_bounds"]==[lower,upper]
    assert pub["delta_probability_point_bounds"]==pct_bounds([lower,upper],len(rows))
    assert pub["states"]=={k:dict(status[k]) for k in ("candidate","long")}
    comparable=sum(v for k,v in joint.items() if not k.endswith("unknown"))
    for field,value in (("all_offer_delta_usd",all_delta if rows and not unknown_delta else None),("common_known_delta_usd",common if comparable else None)):
        reported=pub[field]
        match(None if reported is None else float(reported),value)
    admissions={}
    for k in ("candidate","long"):
        known=individual[k];n=pub["separate"][k];wins=sum(v>0 for v in known)
        assert (n["observed"],n["wins"])==(len(known),wins)
        match(None if n["total_known_usd"] is None else float(n["total_known_usd"]),sum(known) if known else None)
        count=status[k]["settled"]+status[k]["unknown_exit"]
        admissions[k]=dict(accepted=count,measurable=status[k]["settled"],wins=wins,unknown=status[k]["unknown_exit"],
                           percent_win_bounds=pct_bounds((wins,wins+status[k]["unknown_exit"]),count))
    return dict(offers=len(rows),jointly_accepted=matched_admissions,accepted=admissions,common_missing_legs_pairs=shared_pairs,
                common_missing_leg_delta_win_bounds=[shared_low,shared_high],
                common_missing_leg_all_offer_delta_usd=(None if not rows or unknown_shared else shared_delta))


def main():
    official=read("offer_comparison_results.json");results={}
    for family,(m,r) in FILES.items():
        pack=read(m);archive=read(r)
        assert official[family]["source_sha256"]=={n:sha256((ROOT/n).read_bytes()).hexdigest() for n in (m,r)}
        periods=archive["periods"] if family=="dollar_anchor" else archive["blocks"]
        results[family]={}
        for v in ("demo","production"):
            allrows=[];records={}
            for b,original in periods.items():
                inputs=pack["periods"][b];rows=defaultdict(list);raw=[]
                if v=="demo":rows.update(inputs["demo"])
                else:
                    for receipt in inputs["production"]:rows[receipt["symbol"]].extend(receipt["rows"])
                tape={s:{r[0]:r for r in rs} for s,rs in rows.items()};table=indexed(rows)
                pub=(original["scores"]["primary"][v] if family=="dollar_anchor" else original[v])["events"]
                scheduled=clock_signs(family,b,inputs)
                assert scheduled==[(e["t"],e["sides"]) for e in pub]
                for e,(t,side) in zip(pub,scheduled):
                    a=score(t,side,table,tape,pack[v+"_products"])
                    long=dict.fromkeys(S,1);control=score(t,long,table,tape,pack[v+"_products"])
                    assert a[0]==e["standalone"]["status"]
                    if a[0]=="settled":
                        for cost in ("net","stress"):match(val(a,cost),e["standalone"]["models"]["candidate"][cost])
                    raw.append((t,long==side,a,control))
                records[b]=raw;allrows+=raw
            records["all"]=allrows
            results[family][v]={b:{cost:audit(observations,official[family]["periods"][v][b][cost],cost)
                                  for cost in ("net","stress")} for b,observations in records.items()}
    (ROOT/"offer_comparison_checks_results.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
    for family,q in results.items():
        for venue,blocks in q.items():print(family,venue,blocks["all"]["net"])


if __name__=="__main__":main()
