"""Audit the frozen cross-venue flow rule and diagnose the price-move veto."""
import csv
import gzip
import io
import sys
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from zipfile import ZipFile

from flow_learning import CACHE, ROOT, schedule
from seasonal_room import read, save
from spot_futures_flow import ARCHIVES, LOCAL, MONTHS, SPEC

OUTPUT = ROOT / "spot_futures_flow_audit.json.gz"


def original(path, market, timestamps):
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    factor = 1000 if market == "um" else 1000000
    out = {}
    with ZipFile(path) as z, z.open(z.namelist()[0]) as raw:
        for values in csv.reader(io.TextIOWrapper(raw,encoding="utf8")):
            if not values[0].isdigit():
                continue
            t = int(values[0])//factor
            if t in timestamps:
                assert t not in out and int(values[0])==t*factor and int(values[6])+1==(t+300)*factor
                out[t] = [values[i] for i in (1,4,7,10)]
    return digest, out


def month_report(month, raw):
    path = ROOT / f"spot_futures_flow_signals_{month:02}.json.gz"
    data = read(path)
    assert data["protocol"] == SPEC
    times = list(schedule(month))
    assert times == [row[0] for row in data["rows"]]
    inputs = []
    if raw:
        for idx,(venue, coin) in enumerate(ARCHIVES):
            folder = CACHE if venue=="um" else LOCAL/"spot"
            digest,bars = original(folder/f"{coin}-5m-2026-{month:02}.zip",venue,{t-600 for t in times})
            assert digest==data["sources"][idx]["sha256"]
            inputs.append(bars)
    counts = Counter()
    diagnostics = []
    first_offers = []
    vetoed_days = set()
    for t, features, side, admitted in data["rows"]:
        if raw:
            assert all(f == bars.get(t-600) for f,bars in zip(features,inputs))
        counts["scheduled"]+=1
        if not all(features) or any(D(f[2])<=0 for f in features):
            assert side is None and not admitted
            vetoed_days.add(t//86400)
            continue
        counts["complete"]+=1
        b,p,e=([D(x) for x in f] for f in features)
        shares=[x[3]/x[2] for x in (b,p,e)]
        change=b[1]/b[0]-1
        voted=0
        for direction in (1,-1):
            if (shares[0]-D(".5"))*direction<D(".05") or (shares[1]-D(".5"))*direction>-D(".05"):
                continue
            counts["disagreement"]+=1
            if (shares[2]-D(".5"))*direction<=0:
                continue
            counts["eth_agrees"]+=1
            if direction*change<=0:
                continue
            counts["price_agrees"]+=1
            diagnostics.append([t,direction,float(abs(change)*10000)])
            if direction*change>=D(".00178"):
                voted=direction
        assert voted==side
        first=bool(voted and t//86400 not in vetoed_days)
        assert first==admitted
        if first:
            first_offers.append([t,voted])
            vetoed_days.add(t//86400)
    deployed = read(ROOT / f"spot_futures_flow_result_{month:02}.json.gz")
    assert deployed["offers"]==first_offers
    for venue in deployed["venues"].values():
        assert [v["t"] for v in venue["events"]]==[t for t,_ in first_offers]
    out=dict(counts=dict(counts),first_offers=first_offers,diagnostics=diagnostics)
    if raw:
        marks = {}
        sources = {}
        stamps={s for t,_,_ in diagnostics for s in (t,t+600)}
        for coin in ("BTC","ETH","SOL","XRP"):
            name=f"{coin}USDT-5m-2026-{month:02}.zip"
            sources[name],marks[coin]=original(CACHE/name,"um",stamps)
        for row in diagnostics:
            t,side,_=row
            prices=[[marks[c][u][0] for u in (t,t+600)] for c in marks]
            row.append(prices)
        out["diagnostic_sources"]=sources
    return out


def totals(doc):
    for month,block in doc["months"].items():
        wins=0
        total=D(0)
        gross_wins=0
        stress_total=D(0)
        for t,side,move,prices in block["diagnostics"]:
            returns=[D(b)/D(a)-1 for a,b in prices]
            gross=sum(returns)*side/4
            drag=sum(D(".00089")*(2+r) for r in returns)/4
            gross_wins+=int(gross>0)
            wins+=int(gross-drag>0)
            total+=gross-drag
            stress_total+=gross-D("1.5")*drag
        n=len(block["diagnostics"])
        print(month,block["counts"],"diagnostics",n,"gross wins",gross_wins,"net wins",wins,
              "mean bp",round(total*10000/n,3) if n else None,"stress bp",round(stress_total*10000/n,3) if n else None)


if __name__=="__main__":
    raw="--raw" in sys.argv
    if raw:
        output=dict(protocol=SPEC,months={str(m):month_report(m,True) for m in MONTHS})
        save(OUTPUT,output)
    saved=read(OUTPUT)
    for m in MONTHS:
        independent=month_report(m,False)
        block=saved["months"][str(m)]
        assert independent["counts"]==block["counts"] and independent["first_offers"]==block["first_offers"]
        assert independent["diagnostics"]==[r[:3] for r in block["diagnostics"]]
    totals(saved)
