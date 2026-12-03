"""Verify first daily burst selections and all Delta portfolio controls from public sources."""
from collections import Counter
from decimal import Decimal as D
import sys

from burst_absorption import CACHE, MONTHS, PAIRS, PREFIX, ROOT, SPEC, start
from flow_learning import hashfile
from flow_learning_delta_checks import market_tape, verify_portfolio
from seasonal_room import read
from spot_futures_flow_checks import original


def signal(rows):
    if None in rows or any(D(r[2])<=0 for r in rows):
        return None
    old = sum(D(x[2]) for x in rows[:-3])
    recent = sum(D(x[2]) for x in rows[-3:])
    fraction = sum(D(x[3]) for x in rows[-3:])/recent
    a,b,v,buy = map(D,rows[-1])
    if recent/old<D(".5"):
        return 0
    sign=(fraction>=D(".55"))-(fraction<=D(".45"))
    return sign if sign*(buy/v-D(".5"))>0 and sign*(b-a)<0 else 0


def validate(month,raw):
    signals_path=ROOT/f"{PREFIX}_signals_{month:02}.json.gz"
    data=read(signals_path)
    grid=[t for t in range(start(month),start(month+1),300) if t%3600 not in (0,3000,3300)]
    assert data["protocol"]==SPEC and [r[0] for r in data["decisions"]]==grid
    bars={}
    if raw:
        hashes={r["url"].split("/")[-1]:r["sha256"] for r in data["receipts"]}
        for i,pair in enumerate(PAIRS):
            bars[pair]={}
            for mo in ([month-1,month] if i<2 else [month]):
                name=f"{pair}-5m-2026-{mo:02}.zip"
                sha,series=original(CACHE/name,"um",set(range(start(month)-86400,start(month+1),300)))
                assert sha==hashes[name]
                bars[pair].update(series)
    picked,previous=[],set()
    blocked=set()
    for t,a,b,entered in data["decisions"]:
        if raw:
            states=[signal([bars[s].get(x) for x in range(t-4800,t-300,300)]) for s in PAIRS[:2]]
            assert states==[a,b]
        day=t//86400
        if a is None or b is None:
            blocked.add(day)
        proposed=-a if a and a==b and day not in blocked|previous else 0
        assert proposed==entered
        if proposed:
            picked.append((t,proposed));previous.add(day)
    assert [tuple(x) for x in data["offers"]]==picked
    assert [(r["t"],r["side"]) for r in data["labels"]]==picked
    proxy={}
    for rule in ("candidate","reverse","long"):
        net=[]
        for label in data["labels"]:
            t=label["t"]
            if raw:
                prices=[[bars[s][u][0] for u in (t,t+600)] for s in PAIRS
                        if all(u in bars[s] and D(bars[s][u][2])>0 for u in (t,t+600))]
                assert label["prices"]==(prices if len(prices)==4 else None)
            if label["prices"]:
                side={"candidate":label["side"],"reverse":-label["side"],"long":1}[rule]
                moves=[D(b)/D(a)-1 for a,b in label["prices"]]
                net.append(sum(side*r-D(".00089")*(2+r) for r in moves)*2500)
        proxy[rule]=dict(priced=len(net),wins=sum(x>0 for x in net),mean_net_bp=float(sum(net)/len(net)) if net else None)
    dest=ROOT/f"{PREFIX}_market_{month:02}.json.gz"
    market=read(dest);res=read(ROOT/f"{PREFIX}_result_{month:02}.json.gz")
    assert market["signals"]==hashfile(signals_path) and res["source"]==hashfile(dest)
    terms_path=ROOT/"jump_roster_delta.json.gz"
    assert market["products"]==hashfile(terms_path)
    assert res["protocol"]==market["protocol"]==SPEC and res["orders"]==0
    terms=read(terms_path)["products"]
    for venue,report in res["venues"].items():
        tape=market_tape(market["pages"],"source",venue,{t for t,_ in picked},raw,CACHE.parent/"burst-absorption"/"delta")
        verify_portfolio(picked,report,tape,terms[venue])
    print(month,len(grid),len(picked),len(market["pages"]),"source responses",proxy)


if __name__=="__main__":
    for m in MONTHS:
        validate(m,"--raw" in sys.argv)
