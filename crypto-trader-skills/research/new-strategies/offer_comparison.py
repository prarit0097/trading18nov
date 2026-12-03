"""Compare three frozen signals with an independently risk-checked long on each offered clock."""
from collections import Counter, defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from basket_replay import CASH,SYMBOLS
from lag_response import trial
from shock_recovery import indexed

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"offer_comparison_results.json"
ZERO=D(0)
LONG=dict.fromkeys(SYMBOLS,1)
COHORTS=(("shock_recovery","shock_recovery_inputs.json.gz","shock_recovery_results.json"),
         ("btc_print","btc_print_markets.json.gz","btc_print_results.json.gz"),
         ("dollar_anchor","dollar_anchor_markets.json.gz","dollar_anchor_results.json.gz"))


def load(name):
    buf=(ROOT/name).read_bytes()
    return json.loads(gzip.decompress(buf) if name.endswith(".gz") else buf)


def net(outcome,cost):
    status=outcome["status"]
    if status in ("inactive_prior","planning_veto","entry_insufficient","reserve_veto"):
        return ZERO
    if status=="unknown_exit":
        return None
    assert status=="settled"
    value=outcome["models"]["candidate"][cost]
    assert value is not None
    return D(str(value))


def bounds(a,b,equal):
    if equal:
        assert a==b
        return 0,0
    a_values=(0,1) if a is None else (int(a>0),)
    b_values=(0,1) if b is None else (int(b>0),)
    d=[x-y for x in a_values for y in b_values]
    return min(d),max(d)


def scan(events,tape,products):
    records=[]
    for row in events:
        t,side=row["t"],row["sides"]
        assert set(side)==set(LONG) and set(side.values())<={1,-1}
        candidate=trial(t,tape,products,side,CASH,ZERO)
        long=trial(t,tape,products,LONG,CASH,ZERO)
        assert row["standalone"]["status"]==candidate["status"]
        assert all(net(row["standalone"],cost)==net(candidate,cost) for cost in ("net","stress"))
        records.append(dict(t=t,same=side==LONG,candidate=candidate,long=long))
    return records


def compare(rows,cost):
    status={side:dict(Counter(r[side]["status"] for r in rows)) for side in ("candidate","long")}
    tab=Counter(); lower=upper=0; common=D(0); exact_delta=D(0)
    known_values={"candidate":[],"long":[]}
    for row in rows:
        a,b=[net(row[k],cost) for k in ("candidate","long")]
        for key,value in (("candidate",a),("long",b)):
            if value is not None:
                known_values[key].append(value)
        lo,hi=bounds(a,b,row["same"])
        lower+=lo;upper+=hi
        if a is not None and b is not None:
            tab[("win" if a>0 else "no_win")+"_"+("win" if b>0 else "no_win")]+=1
            common+=a-b
            if exact_delta is not None:exact_delta+=a-b
        elif row["same"]:
            tab["identical_unknown"]+=1
        else:
            tab["different_unknown"]+=1;exact_delta=None
    return dict(offers=len(rows),distinct_utc_dates=len({r["t"]//86400 for r in rows}),
                states=status,identical_directions=sum(r["same"] for r in rows),paired=tab,
                delta_win_count_bounds=[lower,upper],
                delta_probability_point_bounds=[100*n/len(rows) for n in (lower,upper)] if rows else None,
                common_known_delta_usd=str(common) if any(k.startswith(("no_win","win")) for k in tab) else None,
                all_offer_delta_usd=str(exact_delta) if rows and exact_delta is not None else None,
                separate={k:dict(observed=len(v),wins=sum(x>0 for x in v),
                                    total_known_usd=str(sum(v)) if v else None) for k,v in known_values.items()})


def analyze():
    result={}
    for family,market_name,signals_name in COHORTS:
        doc=load(market_name);read=load(signals_name)
        periods=read["periods"] if family=="dollar_anchor" else read["blocks"]
        report=defaultdict(dict);both=defaultdict(list)
        for period,block in periods.items():
            inputs=doc["periods"][period];prod=defaultdict(list)
            for receipt in inputs["production"]:
                prod[receipt["symbol"]].extend(receipt["rows"])
            assert all(len(s)==len({r[0] for r in s}) for s in prod.values())
            for arena,source in (("demo",inputs["demo"]),("production",prod)):
                archived=block["scores"]["primary"][arena] if family=="dollar_anchor" else block[arena]
                rows=scan(archived["events"],indexed(source),doc[arena+"_products"])
                report[arena][period]={k:compare(rows,k) for k in ("net","stress")}
                both[arena].extend(rows)
        for arena,rows in both.items():
            assert len(rows)==len({r["t"] for r in rows})
            report[arena]["all"]={k:compare(rows,k) for k in ("net","stress")}
        result[family]=dict(periods=report,source_sha256={n:sha256((ROOT/n).read_bytes()).hexdigest()
                                                         for n in (market_name,signals_name)})
    return result


if __name__=="__main__":
    result=analyze()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    assert json.loads(OUT.read_bytes())==result
    for f,study in result.items():
        for arena,periods in study["periods"].items():
            v=periods["all"]["net"]
            print(f,arena,v["offers"],v["delta_win_count_bounds"],v["separate"],v["paired"],v["all_offer_delta_usd"])
