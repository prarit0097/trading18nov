"""Economic hurdles at fixed historical prices, signs, quantity and admissions."""
from argparse import ArgumentParser
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import median
import gzip
import json

ROOT=Path(__file__).resolve().parent
RESULT=ROOT/"r6_cost_hurdle_results.json"
RATES=tuple(map(D,("0","2.36","4.13","5.9","8.9")))
BP=D(10000)


def read(name):
    body=(ROOT/name).read_bytes()
    return json.loads(gzip.decompress(body) if name.endswith(".gz") else body)


def near(a,b):
    assert abs(D(str(a))-D(str(b)))<D("0.0000001"),(a,b)


def convert(x):return D(str(x))


def leg(q,side,entry,exit_,evidence):
    q,entry,exit_=map(convert,(q,entry,exit_))
    assert q>0 and entry>0 and exit_>0 and side in (-1,1)
    g=side*q*(exit_-entry);turn=q*(entry+exit_)
    near(g,evidence["gross"]);near(turn*D(".00059"),evidence["fee"]);near(turn*D(".00030"),evidence["drag"])
    if "net" in evidence:near(g-turn*D(".00089"),evidence["net"])
    return g,turn


def dateset(registry,events,products):
    rows=[]
    for s,e in zip(registry,events,strict=True):
        if e["status"]!="settled":continue
        z=e["model"];parts=[]
        for coin,v in z["legs"].items():
            qty=3*D(products[coin]["contract_value"])
            parts.append(leg(qty,s["sides"][coin],v["entry"],v["exit"],v))
        assert len(parts)==4
        gross,turn=map(sum,zip(*parts));near(gross,z["gross"]);near(gross-turn*D(".00089"),z["net"])
        rows.append((s["t"],s["session"],gross,turn))
    return rows


def summarize(rows):
    vals=[(gross,turn) for _,_,gross,turn in rows]
    g=sum(x for x,_ in vals);tr=sum(y for _,y in vals)
    ratios=sorted((x*BP/y for x,y in vals),reverse=True)
    need=len(vals)//2+1
    boundary=ratios[need-1]
    # Strict positivity: a basket that exactly covers its charges is not a winner.
    assert sum(r>boundary for r in ratios)<need<=sum(r>=boundary for r in ratios)
    rate={}
    for k in RATES:
        net=[x-k*y/BP for x,y in vals]
        near(sum(net),g-tr*k/BP)
        assert len([r for r in ratios if r>k])==sum(v>0 for v in net)
        rate[str(k)]=dict(wins=sum(v>0 for v in net),net=float(sum(net)),fees_and_drag=float(tr*k/BP))
    total_be=g*BP/tr
    return dict(n=len(rows),turnover=float(tr),gross=float(g),pooled_break_even_bp=float(total_be),
                median_offer_break_even_bp=float(median(ratios)),majority_wins=need,
                majority_cost_strictly_below_bp=float(boundary),rates=rate,
                extra_break_even_bp_from_8_9=float(max(D(0),D("8.9")-total_be)),
                majority_shift_strictly_above_bp_from_8_9=float(D("8.9")-boundary))


def build():
    path="r6_session_transport_results.json.gz";data=read(path);meta=read("r6_session_transport_inputs.json.gz")["production_products"]
    demo_meta=read("r6_clock_history_inputs.json.gz")["products"]
    signals=data["signals"];rows={}
    for venue,products in (("production",meta),("demo",demo_meta)):
        for kind in ("standalone","chronological"):
            v=data["venues"][venue]["policies"]["candidate"];q=dateset(signals,v[kind],products)
            summary=v["summary"][kind];assert len(q)==summary["settled"]
            if q:
                current=summarize(q);near(current["rates"]["8.9"]["net"],summary["net"])
                assert current["rates"]["8.9"]["wins"]==summary["wins"]
            rows[venue,kind]=q
    pr=rows["production","standalone"];demo=rows["demo","standalone"]
    demo_clocks={q[0] for q in demo};pairs=[r for r in pr if r[0] in demo_clocks]
    assert len(pr)==62 and len(rows["production","chronological"])==37 and len(pairs)==len(demo)==14
    result={"production_all":summarize(pr),"production_chronological":summarize(rows["production","chronological"]),
            "production_on_matched_demo":summarize(pairs),"demo_matched":summarize(demo)}
    for session in ("london","newyork"):
        result["production_"+session]=summarize([r for r in pr if r[1]==session])
    previous=read("positioning_public_results.json")
    for month in ("july","august"):
        v=previous["blocks"][month]["production_tick_models"]["candidate"];cohort=[]
        for event in v["events"]:
            if event["status"]!="settled":continue
            e=event["outcome"];parts=[]
            for row in e["legs"]:
                near(3*D(meta[row["symbol"]]["contract_value"]),row["quantity"])
                parts.append(leg(row["quantity"],row["side"],row["entry_price"],row["exit_price"],row))
            assert len(parts)==4
            g,t=map(sum,zip(*parts));cohort.append((event["t"],None,g,t))
        r=summarize(cohort);m=v["metrics"]
        near(r["rates"]["8.9"]["net"],m["net_usd"]);assert r["rates"]["8.9"]["wins"]==m["wins"]
        result["earlier_production_"+month]=r
    return dict(sources={s:sha256((ROOT/s).read_bytes()).hexdigest() for s in (path,"r6_clock_history_inputs.json.gz","r6_session_transport_inputs.json.gz","positioning_public_results.json")},orders=0,cohorts=result)


if __name__=="__main__":
    parser=ArgumentParser();parser.add_argument("--write",action="store_true")
    args=parser.parse_args();r=build()
    if args.write: RESULT.write_bytes((json.dumps(r,indent=2,allow_nan=False)+"\n").encode())
    assert r==json.loads(RESULT.read_bytes())
    for k,v in r["cohorts"].items():
        print(k,v["n"],*[round(v[f],4) for f in ("gross","turnover","pooled_break_even_bp","median_offer_break_even_bp","majority_cost_strictly_below_bp","extra_break_even_bp_from_8_9","majority_shift_strictly_above_bp_from_8_9")],
              [(n,x["wins"],round(x["net"],3)) for n,x in v["rates"].items()])

