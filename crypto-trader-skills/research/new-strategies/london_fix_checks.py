"""Independently reconstruct dated trade decisions, reference returns and both Delta replays."""
from calendar import monthrange
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256

from flow_learning_delta_checks import market_tape, verify_portfolio
from london_fix import MONTHS, PREFIX, SPEC, RAW, ROOT, CACHE, PAIRS, read
from spot_futures_flow import LOCAL, TERMS
from spot_futures_flow_checks import original


def audit(month):
    decision = ROOT/f"{PREFIX}_signals_{month:02}.json.gz"
    market = ROOT/f"{PREFIX}_market_{month:02}.json.gz"
    data, native = read(decision), read(market)
    proxy = read(ROOT/f"{PREFIX}_proxy_{month:02}.json.gz")
    replay = read(ROOT/f"{PREFIX}_result_{month:02}.json.gz")
    digest = lambda f: sha256(f.read_bytes()).hexdigest()
    assert digest(decision) == native["signals"] == proxy["source"]
    assert replay["source"] == digest(market) and native["products"] == digest(TERMS)
    assert data["protocol"] == native["protocol"] == replay["protocol"] == SPEC
    assert replay["orders"] == 0
    n = monthrange(2026,month)[1]
    assert len(data["rows"]) == n * 2
    grid = {}
    for d in range(1,n+1):
        # In the three 2026 study months London used BST through October 24 inclusive.
        shift = int((month,d)<(10,25))
        for name,hour in (("placebo",15),("fix",16)):
            stamp = int(datetime(2026,month,d,hour-shift,5,tzinfo=timezone.utc).timestamp())
            grid[d,name] = stamp
    ts = {u for t in grid.values() for u in [*range(t-3900,t-300,300),t,t+600]}
    tapes = {}
    for i,(venue,pair) in enumerate([("spot",p) for p in PAIRS[:2]]+[("um",p) for p in PAIRS]):
        path=(LOCAL/"spot" if venue=="spot" else CACHE)/f"{pair}-5m-2026-{month:02}.zip"
        h,bars=original(path,venue,ts)
        assert data["sources"][i]["sha256"]==h
        tapes[venue,pair]=bars
    offers=[]
    stats={}
    for (day,group),row in zip(grid,data["rows"],strict=True):
        t=grid[day,group]
        assert [row["day"],row["group"],row["entry"]]==[day,group,t]
        features=[]
        for p in PAIRS[:2]:
            w=[tapes["spot",p].get(u) for u in range(t-3900,t-300,300)]
            if any(x is None or D(x[2])<=0 for x in w):
                features.append(None)
            else:
                features.append(D(w[-1][1])*12/sum(D(x[1]) for x in w)-1)
        assert [str(x) if x is not None else None for x in features]==row["displacement"]
        side=0
        if None not in features:
            side=int(all(x<=D("-.00178") for x in features))-int(all(x>=D(".00178") for x in features))
        assert side==row["side"] and row["inputs_available"]==(None not in features)
        if group=="fix" and side:offers.append((t,side))
        prices=[]
        if side:
            for p in PAIRS:
                x,y=[tapes["um",p].get(u) for u in (t,t+600)]
                if x and y and min(D(x[2]),D(y[2]))>0:prices.append([x[0],y[0]])
        assert row["prices"]==(prices if len(prices)==4 else None)
        if len(prices)==4:
            for rule,sgn in (("candidate",side),("reverse",-side),("long",1)):
                gross=sum((D(b)-D(a))/D(a)*sgn for a,b in prices)*2500
                charge=sum((D(b)+D(a))/D(a) for a,b in prices)*D("2.225")
                stats.setdefault((group,rule),[]).append((day,gross,gross-charge,gross-D("1.5")*charge))
    assert [list(x) for x in offers]==replay["offers"]
    for (group,rule),v in stats.items():
        r=proxy["groups"][group]["arms"][rule]
        assert [len(v),sum(x[2]>0 for x in v),sum(x[3]>0 for x in v)]==[r["n"],r["base_wins"],r["stress_wins"]]
        for k,expected in enumerate(r["mean_bp"],1):
            assert abs(sum(x[k] for x in v)/len(v)-D(expected))<D("1e-19")
        assert [min(v,key=lambda x:x[2])[0],max(v,key=lambda x:x[2])[0]]==r["extremes_base_days"]
    for venue,terms in read(TERMS)["products"].items():
        tape=market_tape(native["pages"],"source",venue,{t for t,_ in offers},True,RAW/"delta")
        verify_portfolio(offers,replay["venues"][venue],tape,terms)
    print(month,"verified",n,"days / two clocks,",len(offers),"fix offers,",len(native["pages"]),"Delta replies",flush=True)


if __name__=="__main__":
    for month in MONTHS:audit(month)
