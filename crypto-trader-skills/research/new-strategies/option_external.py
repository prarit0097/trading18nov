"""Price fixed external directions at matched USD-M perpetual minute opens."""
from argparse import ArgumentParser
from collections import Counter
import csv
from decimal import Decimal as D
from hashlib import sha256
import gzip
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

from basket_replay import CASH,PRODUCTS,SYMBOLS,plan,reserve
from option_census import CACHE

ROOT=Path(__file__).resolve().parent
SPEC="9e7cea950acd0fc7166cc61ac4bd86f4f9196aa3862066789cbc6a16104d84af"
EVIDENCE=ROOT/"option_external_evidence.json.gz"
FEES=D(".00059")
DRAG=D(".00030")


def capture(events):
    packets=[]
    for month in sorted({r["month"] for r in events}):
        wanted={r["t"]+offset for r in events if r["month"]==month for offset in (-60,0,600)}
        for s in SYMBOLS:
            sym=s+"T"; path=CACHE/f"{sym}-1m-{month}.zip"
            digest=sha256(path.read_bytes()).hexdigest()
            checksum=path.with_suffix(".CHECKSUM").read_text().strip()
            assert checksum.split()[0].lower()==digest and checksum.split()[-1].lstrip("*")==path.name
            rows={}
            with ZipFile(path) as src:
                assert src.namelist()==[path.stem+".csv"]
                with src.open(src.namelist()[0]) as csv_file:
                    for fields in csv.reader(TextIOWrapper(csv_file,encoding="utf-8-sig")):
                        if fields[0]=="open_time": continue
                        t=int(fields[0])//1000
                        if t not in wanted: continue
                        assert t not in rows and int(fields[0])==1000*t and int(fields[6])==1000*t+59999
                        assert 0<D(fields[3])<=min(D(fields[1]),D(fields[4]))<=max(D(fields[1]),D(fields[4]))<=D(fields[2])
                        assert D(fields[5])>=0
                        rows[t]=fields
            assert rows.keys()==wanted
            url=f"https://data.binance.vision/data/futures/um/monthly/klines/{sym}/1m/{path.name}"
            packets.append(dict(month=month,symbol=s,published_checksum=checksum,sha256=digest,url=url,rows=rows))
    body=json.dumps(packets,separators=(",",":"),sort_keys=True).encode()
    if EVIDENCE.exists():
        assert gzip.decompress(EVIDENCE.read_bytes())==body
    else: EVIDENCE.write_bytes(gzip.compress(body,mtime=0))


def proxy(t,sides,tape,products,entry):
    prior={}
    for s in SYMBOLS:
        prev=tape[s][t-60]
        prior[s]=[dict(close=str(prev[4]),volume=str(D(prev[5])/D(products[s]["contract_value"])))]
    if any(D(row[0]["volume"])<=0 for row in prior.values()): return {"status":"inactive_prior"}
    prepared=plan(prior,sides,t,products,CASH,D(0))
    if not prepared: return {"status":"planning_veto"}
    check=reserve(prepared[0],entry,sides,products,CASH,D(0))
    if not check: return {"status":"opening_margin_or_risk_veto"}
    return {"status":"eligible","hypothetical_margin":check["margin"],"hypothetical_combined_risk":check["planned_loss"],
            "leverage":{v["symbol"]:v["leverage"] for v in prepared[0]}}


def summarize(cases):
    return dict(n=len(cases),basket_positive={k:sum(D(r[k])>0 for r in cases) for k in ("gross","net","stress")},
                coin_direction_counts=dict(sum((Counter(r["direction"]) for r in cases),Counter())),
                amounts={k:str(sum((D(r[k]) for r in cases),D(0))) if cases else None for k in ("gross","fee","drag","net","stress")})


def study(raw,registry,products):
    events=json.loads(registry)["events"]
    tape={s:{} for s in SYMBOLS}
    for p in json.loads(gzip.decompress(raw)):
        for k,v in p["rows"].items():
            t=int(k); assert t not in tape[p["symbol"]];tape[p["symbol"]][t]=v
    rows=[]
    for event in events:
        t=event["t"]; assert event["external_end_exclusive"]==t-60 and event["external_start"]==t-1860
        assert event["side"] in (-1,1)
        a={s:D(tape[s][t][1]) for s in SYMBOLS}
        b={s:D(tape[s][t+600][1]) for s in SYMBOLS}
        record=dict(t=t,month=event["month"],side=event["side"],models={})
        for name,sign in (("candidate",event["side"]),("reverse",-event["side"]),("long",1)):
            legs={};counts=Counter();gross=turnover=D(0)
            for s in SYMBOLS:
                quantity=3*D(products[s]["contract_value"])
                move=sign*quantity*(b[s]-a[s]);mass=quantity*(a[s]+b[s])
                legs[s]=dict(gross=str(move),entry=str(a[s]),end=str(b[s]))
                counts["hit" if move>0 else "flat" if move==0 else "miss"]+=1
                gross+=move;turnover+=mass
            fee=turnover*FEES;drag=turnover*DRAG
            record["models"][name]=dict(legs=legs,gross=str(gross),fee=str(fee),drag=str(drag),
                net=str(gross-fee-drag),stress=str(gross-D("1.5")*(fee+drag)),direction=dict(counts),
                affordability=proxy(t,dict.fromkeys(SYMBOLS,sign),tape,products,a))
        rows.append(record)
    summary={}
    for k in ("candidate","reverse","long"):
        cases=[r["models"][k] for r in rows]
        eligible=[r for r in cases if r["affordability"]["status"]=="eligible"]
        summary[k]=dict(all=summarize(cases),eligible=summarize(eligible),proxy_counts=Counter(r["affordability"]["status"] for r in cases))
    return dict(spec=SPEC,registry_sha256=sha256(registry).hexdigest(),evidence_sha256=sha256(raw).hexdigest(),
                products_sha256=sha256(PRODUCTS.read_bytes()).hexdigest(),summary=summary,events=rows,orders=0)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--capture",action="store_true"); args=p.parse_args()
    assert sha256((ROOT/"option_external_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    registry=(ROOT/"option_census_signals.json").read_bytes()
    if args.capture: capture(json.loads(registry)["events"])
    report=study(EVIDENCE.read_bytes(),registry,json.loads(PRODUCTS.read_bytes())["products"])
    (ROOT/"option_external_results.json").write_text(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
    for name,value in report["summary"].items(): print(name,value)
