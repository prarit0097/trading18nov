"""Post-ledger fixed-direction and rolling cost-recovery diagnostic on Delta marks."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path
import random

from basket_replay import CASH, DRAG, FEE, PRODUCTS, SYMBOLS, plan
from collect import collect, utc
from round7_replay import index

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
LEDGER = PROJECT/"outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx"
PROTOCOL = ROOT/"ledger_hypothesis_protocol.md"
REG = ROOT/"ledger_hypothesis_registration.json"
TAPE = ROOT/"ledger_hypothesis_market.json.gz"
OUT = ROOT/"ledger_hypothesis_results.json"
BLOCKS = (("first","2026-11-20","2026-11-26"), ("later","2026-11-26","2026-12-03"))


def write(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8")


def filehash(path):
    raw=path.read_bytes()
    if path.suffix in {".md",".py"}:
        raw=raw.replace(b"\r\n",b"\n")
    return sha256(raw).hexdigest()


def ledger():
    from openpyxl import load_workbook
    workbook=load_workbook(LEDGER,read_only=True,data_only=True)
    values=list(workbook["Trades"].values)
    workbook.close()
    cols=values[4]
    rows=[dict(zip(cols,r)) for r in values[5:] if r[0] and r[4]=="Yes"]
    rows.sort(key=lambda r:r["Last exit fill UTC"])
    assert len(rows)==209 and len({r["Entry order ID"] for r in rows})==209
    assert rows[-1]["Last exit fill UTC"].replace(tzinfo=timezone.utc).timestamp()<utc(BLOCKS[0][1])
    groups=defaultdict(lambda:defaultdict(D))
    for i,r in enumerate(rows):
        assert r["Side"]=="long" and r["Status"]=="closed" and r["Contracts"]==r["Filled"]==r["Exited"]==3
        measures={k:D(str(r[h])) for k,h in (("gross","Gross P&L $"),("fee","Fees $"),
                                               ("funding","Funding $"),("net","Net P&L $"))}
        assert abs(measures["gross"]-measures["fee"]+measures["funding"]-measures["net"])<=D(".00000002")
        g=groups[r["Coin"]]
        for k,v in measures.items():
            g[k]+=v
        g["gross_first_104" if i<104 else "gross_last_105"]+=measures["gross"]
        g["verified_legs"]+=1
        g["net_wins"]+=int(measures["net"]>0)
    assert all(groups[s]["gross"]!=0 for s in SYMBOLS)
    return dict(training_rows=len(rows), last_exit_utc=rows[-1]["Last exit fill UTC"].isoformat()+"Z",
                groups={s:{k:float(v) for k,v in g.items()} for s,g in groups.items()},
                sides={s:1 if groups[s]["gross"]>0 else -1 for s in SYMBOLS})


def files():
    return {p.name:filehash(p) for p in (LEDGER,PROTOCOL,Path(__file__),PRODUCTS,ROOT/"basket_replay.py",
                ROOT/"collect.py",ROOT/"round7_replay.py",PROJECT/"crypto_skills/delta_plan.py")}


def register():
    info={"frozen_utc":datetime.now(timezone.utc).isoformat(),"files":files(),"blocks":BLOCKS,
          "ledger":ledger()}
    if REG.exists():
        prior=json.loads(REG.read_bytes())
        assert prior["files"]==info["files"] and prior["ledger"]==info["ledger"]
    else:
        write(REG,info)


def registration():
    reg=json.loads(REG.read_bytes())
    assert reg["files"]==files() and reg["blocks"]==[list(b) for b in BLOCKS]
    return reg


def usd(a,b,sides,units):
    gross=sum(units[s]*sides[s]*(b[s]-a[s]) for s in SYMBOLS)
    turnover=sum(units[s]*(b[s]+a[s]) for s in SYMBOLS)
    fee=turnover*FEE
    drag=turnover*DRAG
    return {k:float(v) for k,v in dict(gross=gross,fee=fee,drag=drag,net=gross-fee-drag,
                    stress=gross-D("1.5")*(fee+drag)).items()}


def classify(t,series,sides,units):
    history={s:[series[s].get(u) for u in range(t-2100,t,300)] for s in SYMBOLS}
    if any(None in rows for rows in history.values()):
        return "missing_trade_history",None,None
    if any(rows[-1]["volume"]<=0 for rows in history.values()):
        return "inactive_entry_history",None,None
    marks=[{s:series["MARK:"+s].get(u) for s in SYMBOLS} for u in range(t-2100,t,300)]
    if any(None in m.values() for m in marks):
        return "missing_mark_history",None,None
    old=[{s:D(str(m[s]["close"])) for s in SYMBOLS} for m in marks[::2]]
    paid=[usd(a,b,sides,units)["stress"] for a,b in zip(old,old[1:])]
    return ("trigger" if paid[-1]>0 and sum(x>0 for x in paid)>=2 else "flat"),history,paid


def summary(items):
    if not items:
        return dict(clocks=0,wins=0,win_rate=None,net=None,gross=None,fee=None,drag=None,stress=None)
    wins=sum(x["net"]>0 for x in items)
    return dict(clocks=len(items),wins=wins,win_rate=wins/len(items),
                **{k:sum(x[k] for x in items) for k in ("gross","fee","drag","net","stress")})


def boot(daily):
    # Resample days, then compute per-clock differences in net and win fraction.
    rng=random.Random(177013)
    samples=[]
    values=list(daily.values())
    for _ in range(4000):
        draws=rng.choices(values,k=len(values))
        n=sum(x["n"] for x in draws)
        if n:
            samples.append((sum(x["net_delta"] for x in draws)/n,sum(x["wins_delta"] for x in draws)/n))
    def interval(column):
        if not samples:
            return None
        v=sorted(z[column] for z in samples)
        return [v[int((len(v)-1)*q)] for q in (.025,.975)]
    return dict(nonempty=len(samples),mean_net_difference_usd=interval(0),win_fraction_difference=interval(1))


def evaluate(raw,first,last,sides,products):
    series=index(raw)
    units={s:3*D(products[s]["contract_value"]) for s in SYMBOLS}
    counts=Counter()
    rows=[]
    for t in range(first,last,300):
        if t%3600 not in (300,1200,2100):
            continue
        counts["scheduled"]+=1
        mode,h,paid=classify(t,series,sides,units)
        counts[mode]+=1
        if h is None:
            continue
        financed=plan(h,sides,t,products,CASH,D(0))
        if financed is None:
            counts[mode+"_plan_veto"]+=1
        endmarks=[{s:series["MARK:"+s].get(t+offset) for s in SYMBOLS} for offset in (0,600)]
        if any(None in m.values() for m in endmarks):
            counts[mode+"_missing_endpoint"]+=1
            continue
        a,b=[{s:D(str(m[s]["open"])) for s in SYMBOLS} for m in endmarks]
        rows.append(dict(t=t,mode=mode,planned=financed is not None,prior_stressed=paid,
                         candidate=usd(a,b,sides,units),long=usd(a,b,dict.fromkeys(SYMBOLS,1),units),
                         reverse=usd(a,b,{s:-v for s,v in sides.items()},units)))
    eligible=[r for r in rows if r["planned"]]
    primary=[r for r in eligible if r["mode"]=="trigger"]
    daily={datetime.fromtimestamp(t,timezone.utc).date().isoformat():dict(n=0,net=0,wins=0,wins_delta=0,net_delta=0)
           for t in range(first,last,86400)}
    for row in primary:
        d=daily[datetime.fromtimestamp(row["t"],timezone.utc).date().isoformat()]
        d["n"]+=1
        d["net"]+=row["candidate"]["net"]
        d["wins"]+=row["candidate"]["net"]>0
        d["wins_delta"]+=int(row["candidate"]["net"]>0)-int(row["long"]["net"]>0)
        d["net_delta"]+=row["candidate"]["net"]-row["long"]["net"]
    return dict(counts=counts,by_direction={k:summary([r[k] for r in primary]) for k in ("candidate","long","reverse")},
                flat_comparison=summary([r["candidate"] for r in eligible if r["mode"]=="flat"]),
                triggered_ignoring_margin=summary([r["candidate"] for r in rows if r["mode"]=="trigger"]),
                by_utc_day=daily,paired_cluster_uncertainty=boot(daily),outcomes=primary,orders=0,fills=0)


def score():
    reg=registration()
    raw=json.loads(gzip.decompress(TAPE.read_bytes()))
    products=json.loads(PRODUCTS.read_bytes())["products"]
    result={label:evaluate(raw[label],utc(start),utc(end),reg["ledger"]["sides"],products)
            for label,start,end in BLOCKS}
    write(OUT,dict(registration_sha256=filehash(REG),capture_sha256=filehash(TAPE),blocks=result,
                   execution="Public mark endpoints only",actual_orders=0,actual_fills=0,verified_profitability=False))
    for k,v in result.items():
        print(k,v["counts"],v["by_direction"]["candidate"])


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action",choices=("register","collect","score"))
    act=ap.parse_args().action
    if act=="register":
        register()
    elif act=="collect":
        registration()
        collect(TAPE,BLOCKS,(*SYMBOLS,*("MARK:"+s for s in SYMBOLS)))
    else:
        score()
