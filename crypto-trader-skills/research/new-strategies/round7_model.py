"""Frozen state definition, cost-aware shrinkage and four-action basket policy."""
from collections import defaultdict
from math import isfinite, log
from statistics import median

SYMBOLS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
ACTIONS=dict(all_long=(1,1,1,1),all_short=(-1,-1,-1,-1),
             long_majors=(1,1,-1,-1),long_alts=(-1,-1,1,1))
STATES=tuple(format(k,"03b") for k in range(8))


def state(trades,marks):
    moves=[]
    dislocations=0
    for s in SYMBOLS:
        bars,ref=trades[s],marks[s]
        if len(bars)!=24 or len(ref)!=24 or bars[-1]["volume"]<=0:return None
        if any(a["time"]!=b["time"] for a,b in zip(bars,ref)):return None
        times=[b["time"] for b in bars]
        if times!=[b["time"] for b in trades[SYMBOLS[0]]] or any(b-a!=300 for a,b in zip(times,times[1:])):return None
        if any(not isfinite(b["close"]) or b["close"]<=0 for b in bars+ref):return None
        basis=[log(b["close"]/m["close"]) for b,m in zip(bars[-13:-1],ref[-13:-1]) if b["volume"]>0]
        if len(basis)<7:return None
        moves.append(log(ref[-1]["close"]/ref[-7]["close"]))
        dislocations+=abs(log(bars[-1]["close"]/ref[-1]["close"])-median(basis))>=.00089
    return "".join(str(int(bit)) for bit in (median(moves)>=0,sum(moves[2:])>=sum(moves[:2]),dislocations>=2))


def fit(labels):
    by_state=defaultdict(lambda:defaultdict(list))
    pooled=defaultdict(lambda:defaultdict(list))
    for row in labels:
        v=(row["win"],row["stress_bp"])
        by_state[row["state"],row["action"]][row["day"]].append(v)
        pooled[row["action"]][row["day"]].append(v)
    def daily_sums(groups):
        return tuple(sum(sum(v[i] for v in day)/len(day) for day in groups.values()) for i in (0,1))
    model={"pooled":{},"states":{}}
    for a in ACTIONS:
        days=pooled[a]
        w,ret=daily_sums(days)
        model["pooled"][a]=dict(dates=len(days),probability=w/len(days) if days else None,
                                stress_bp=ret/len(days) if days else None)
    for key in STATES:
        options={}
        for a in ACTIONS:
            days=by_state[key,a];prior=model["pooled"][a]
            n=sum(map(len,days.values()));months=len({d[:7] for d in days})
            eligible=prior["dates"]>=20 and n>=30 and len(days)>=5 and months>=2
            w,ret=daily_sums(days)
            p=(w+5*prior["probability"])/(len(days)+5) if prior["dates"] else None
            mean=(ret+5*prior["stress_bp"])/(len(days)+5) if prior["dates"] else None
            options[a]=dict(labels=n,dates=len(days),months=months,probability=p,stress_bp=mean,
                            eligible=eligible and mean>0)
        eligible=[a for a in ACTIONS if options[a]["eligible"]]
        choice=max(eligible,key=lambda a:(options[a]["probability"],options[a]["stress_bp"])) if eligible else None
        model["states"][key]=dict(action=choice,estimates=options)
    return model


def checks():
    labels=[dict(state="000",action=a,day=f"2026-{5+i//15:02}-{i%15+1:02}",
                 win=int(a=="long_majors"),stress_bp=2 if a=="long_majors" else -1)
            for i in range(30) for a in ACTIONS]
    assert fit(labels)["states"]["000"]["action"]=="long_majors"
    assert fit(labels)["states"]["111"]["action"] is None
    assert all(r["action"] is None for r in fit(labels[:20])["states"].values())
    bars={s:[dict(close=100.,time=300*i,volume=1.) for i in range(24)] for s in SYMBOLS}
    assert state(bars,bars)=="110"
    bars["XRPUSD"][-1]["volume"]=0
    assert state(bars,bars) is None


if __name__=="__main__":
    checks()
