"""Independently rebuild pattern, daily labels, risk-model accounting and chronology."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
import json
from math import isclose
from statistics import mean

from calendar_impulse import evaluate,tape
from calendar_impulse_verify import verify_state
from renewal_pattern import INPUT,RESULT,PERIODS,S,DAY,grid,digest


def equal(a,b):
    if a is None or b is None:assert a is b
    else:assert isclose(float(a),float(b),abs_tol=1e-8,rel_tol=1e-10),(a,b)


def candle_states(rows):
    groups=defaultdict(list)
    for r in rows:groups[r[0]//1800*1800].append(r)
    bars={}
    for start,cells in groups.items():
        cells.sort()
        if [r[0] for r in cells]!=list(range(start,start+1800,300)) or min(r[5] for r in cells)<=0:continue
        bars[start]=(max(D(str(r[2])) for r in cells), min(D(str(r[3])) for r in cells), D(str(cells[-1][4])))
    def score(t):
        values=[bars.get(t-300-j*1800) for j in range(20,0,-1)]
        if None in values:return "missing_feature",None
        closes=[v[2] for v in values]
        average=sum(closes)/20;draw=closes[-1]-average
        var=sum((q-average)**2 for q in closes)/20
        ksum=D(0)
        for a in (16,17,18):
            window=values[a-12:a+2]
            assert len(window)==14
            lo=min(b[1] for b in window);hi=max(b[0] for b in window)
            if hi==lo:return "flat_stochastic",None
            ksum+=100*(window[-1][2]-lo)/(hi-lo)
        if draw<0 and draw*draw>4*var and ksum<60:return "pattern",1
        if draw>0 and ksum>240:return "pattern",-1
        return "no_pattern",None
    return score


def price(r,t,side,meta):
    pnl=cost=D(0)
    for s in S:
        a,b=(r[s].get(i) for i in (t,t+600))
        if a is None or b is None or a[5]<3 or b[5]<3:return None
        quantity=3*D(meta[s]["contract_value"])
        x,y=D(str(a[1])),D(str(b[1]))
        pnl+=quantity*(y-x)*side
        cost+=quantity*(x+y)*D(".00089")
    return pnl-cost


def portfolio_checks(offers,record,venue,meta,saved,counters):
    series={s:{r[0]:r for r in rows} for s,rows in record[venue]["series"].items()}
    for name in (*S,*("MARK:"+s for s in S)):series.setdefault(name,{})
    replay=evaluate(offers,tape(record[venue]["series"]),meta)
    events=replay.pop("events")
    assert replay=={k:v for k,v in saved.items() if k!="account_controls"}
    cash=D("136.8");daily=defaultdict(D);halt=False;net_by_side=defaultdict(list)
    for e in events:
        t=e["t"];side=e["direction"];day=(t+19800)//DAY
        for arm,sign in (("candidate",side),("reverse",-side),("long",1)):
            x=verify_state(t,e["standalone"][arm],sign,series,meta,D("136.80"),D(0),counters)
            if x is not None:net_by_side[arm].append(x[0])
        if halt:
            assert e["account"]["status"]=="suspended"
            continue
        y=verify_state(t,e["account"],side,series,meta,cash,daily[day],counters)
        if e["account"]["status"]=="unknown_exit":halt=True
        if y is not None:
            cash+=y[0]
            for z,loss in y[1]:daily[(z+19800)//DAY]+=loss
    equal(None if halt else cash-D("136.8"),saved["account"]["terminal_net"])
    for arm,stats in saved["standalone"].items():
        xs=net_by_side[arm]
        assert stats["n"]==len(xs) and stats["wins"]==sum(x>0 for x in xs)
        equal(sum(xs) if xs else None,stats["net"])
    counters["portfolio_paths"]+=1
    for arm,sequence in (("long",[(t,1) for t,_ in offers]),("reverse",[(t,-s) for t,s in offers])):
        report=evaluate(sequence,tape(record[venue]["series"]),meta)
        control=saved["account_controls"][arm]
        assert report["account"]==control
        cash=D("136.8");daily=defaultdict(D);halt=False
        for e in report["events"]:
            t=e["t"];state=e["account"];day=(t+19800)//DAY
            if halt:
                assert state["status"]=="suspended"
                continue
            y=verify_state(t,state,e["direction"],series,meta,cash,daily[day],counters)
            halt=state["status"]=="unknown_exit"
            if y is not None:
                cash+=y[0]
                for z,loss in y[1]:daily[(z+19800)//DAY]+=loss
        equal(None if halt else cash-D("136.8"),control["terminal_net"])
        counters["chronological_control_paths"]+=1


def check():
    src=json.loads(gzip.decompress(INPUT.read_bytes()));out=json.loads(gzip.decompress(RESULT.read_bytes()))
    assert out["input_sha256"]==digest(INPUT.read_bytes())
    history=defaultdict(list);counts=Counter()
    for key in PERIODS:
        book=src["blocks"][key];saved=out["blocks"][key];read=candle_states(book["binance"])
        raw={s:{r[0]:r for r in book["production"]["series"][s]} for s in S}
        data=[(t,*read(t)) for t in grid(key)]
        seen=[];retained=[];all_values=[];selected_values=[]
        for item in saved["daily"]:
            day=item["day"]
            today=[(t,r,s) for t,r,s in data if day<=t<day+DAY]
            assert len(today)==48 and dict(Counter(r for _,r,_ in today))==item["states"]
            counts["clocks"]+=len(today)
            for side in (1,-1):
                date_scores=[mean(vals) for (prior,sign),vals in history.items() if sign==side and prior<day and vals]
                wins=sum(v>0 for v in date_scores);n=len(date_scores)
                known=item["admission"][str(side)]
                assert (known["observed"],known["wins"])==(n,wins)
                keep=(wins>=2 and wins>n-wins and bool(n) and mean(date_scores)>0)
                assert keep==known["keep"]
                equal(mean(date_scores) if n else None,known["day_mean"])
                for t,_,sign in today:
                    if sign!=side:continue
                    value=price(raw,t,sign,src["products"]["production"])
                    seen.append((t,side));all_values.append(value)
                    if keep:retained.append((t,side));selected_values.append(value)
                    if value is not None:history[(day,side)].append(value)
        for section,points in (("all",all_values),("retained",selected_values)):
            ok=[v for v in points if v is not None];r=saved["endpoints"][section]
            assert (r["observed"],r["wins"],r["missing"])==(len(ok),sum(v>0 for v in ok),len(points)-len(ok))
            equal(sum(ok) if ok else None,r["net"])
        assert len(seen)==saved["pattern_calls"] and len(retained)==saved["retained"]
        if key!="sep25":
            for venue in ("production","demo"):
                for name,offers in (("unfiltered",seen),("renewed",retained)):
                    portfolio_checks(sorted(offers),book,venue,src["products"][venue],saved["venues"][venue][name],counts)
    print(dict(counts))


if __name__=="__main__":check()

