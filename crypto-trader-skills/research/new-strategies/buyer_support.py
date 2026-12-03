"""Join book-registered real demo baskets to causal Binance flow windows, then replay a later period."""
from collections import Counter,defaultdict
from datetime import timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from basket_replay import CASH, PRODUCTS, SYMBOLS
from crosslead_v2 import load
from crosslead_v2_capture import listed
from external_fee_effect import workbook_rows, BOOK
from lag_response import clocks, trial, KEYS

ROOT=Path(__file__).resolve().parent
INPUT=ROOT/"buyer_support_inputs.json.gz"
OUTPUT=ROOT/"buyer_support_results.json"
LIMIT=D(".00178")
SIDES=dict.fromkeys(SYMBOLS,1)


def batches():
    groups=defaultdict(list)
    for row in workbook_rows(BOOK).values():
        token=row["Batch ID"]
        prefix,nanos=token.split("-")
        assert prefix=="demo" and int(nanos)/1e9<=row["First fill UTC"].replace(tzinfo=timezone.utc).timestamp()
        groups[int(nanos)].append(row)
    return dict(sorted(groups.items()))


def classify(t,feed):
    end=t-t%60-60
    changes=[]
    buyers=[]
    for s in SYMBOLS:
        rows=[feed[s].get(k) for k in range(end-600,end,60)]
        if None in rows: return "missing",{}
        ratios=[]
        for portion in (rows[:5],rows[5:]):
            turnover=sum(D(str(r[3])) for r in portion)
            impulse=sum(D(str(r[4])) for r in portion)
            if turnover<=0:return "no_turnover",{}
            ratios.append(impulse/turnover)
        change=D(str(rows[-1][2]))/D(str(rows[5][1]))-1
        changes.append(change)
        if ratios[1]>D(".5") and ratios[1]>ratios[0] and change>0:buyers.append(s)
    room=median(changes)
    state=("breadth" if len(buyers)<3 or "BTCUSD" not in buyers else
           "cost" if room<=LIMIT else "accept")
    return state,dict(buyers=buyers,median_return=str(room))


def capture():
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    labels={"ledger":("nov11_20",[n//10**9 for n in batches()]),
            "later":("nov22_dec01",clocks("nov22_dec01"))}
    payload={}
    for label,(source,slots) in labels.items():
        raw=load(source,manifest)
        needed=sorted({k for t in slots for k in range(t-t%60-660,t-t%60-60,60)})
        feed={s:{k:raw["BIN:"+s][k] for k in needed if k in raw["BIN:"+s]} for s in SYMBOLS}
        keep=sorted({k for t in slots if label=="later" and classify(t,feed)[0]=="accept" for k in range(t-60,t+601,60)})
        delta={s:[[raw[s][k][col] for col in KEYS] for k in keep if k in raw[s]] for s in (*SYMBOLS,*("MARK:"+s for s in SYMBOLS))}
        payload[label]=dict(external={s:list(v.values()) for s,v in feed.items()},delta=delta)
    packed=gzip.compress(json.dumps(payload,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if INPUT.exists(): assert INPUT.read_bytes()==packed
    else: INPUT.write_bytes(packed)


def aggregate(events):
    p=peak=dd=D(0)
    for r in events:
        p+=r["net"];peak=max(peak,p);dd=max(dd,peak-p)
    return dict(baskets=len(events),legs=sum(r["legs"] for r in events),
                winning_baskets=sum(r["net"]>0 for r in events),winning_legs=sum(r["wins"] for r in events),
                net=str(p) if events else None,drawdown=str(dd) if events else None,
                **{k:str(sum(r[k] for r in events)) if events else None for k in ("gross","fees","funding")})


def actual(data):
    feed={s:{r[0]:r for r in rows} for s,rows in data["external"].items()}
    events=[]
    for n,(ns,legs) in enumerate(batches().items()):
        state,_=classify(ns//10**9,feed)
        row=dict(legs=len(legs),wins=sum(r["Net P&L $"]>0 for r in legs),selected=state=="accept",
                 state=state,first=n<32,four=len({r["Coin"] for r in legs})==4,
                 exit=max(r["Last exit fill UTC"] for r in legs))
        for key,field in (("net","Net P&L $"),("gross","Gross P&L $"),("fees","Fees $"),("funding","Funding $")):
            row[key]=sum(D(str(r[field])) for r in legs)
        assert abs(row["net"]-row["gross"]+row["fees"]-row["funding"])<D(".00000003")
        events.append(row)
    reports={}
    for period,group in (("all",events),("first_32",events[:32]),("last_33",events[32:]),("four_distinct",[r for r in events if r["four"]])):
        ordered=sorted(group,key=lambda e:e["exit"])
        reports[period]={k:aggregate([r for r in ordered if f(r)]) for k,f in
            (("all",lambda r:True),("accept",lambda r:r["selected"]),("skip",lambda r:not r["selected"]))}
    return dict(reports=reports,reasons=Counter(r["state"] for r in events))


def later(data):
    feed={s:{r[0]:r for r in rows} for s,rows in data["external"].items()}
    tape={s:{r[0]:dict(zip(KEYS,r)) for r in rows} for s,rows in data["delta"].items()}
    products=json.loads(PRODUCTS.read_bytes())["products"]
    counts=Counter();events=[];cash=CASH;loss=defaultdict(D);suspended=False
    for t in clocks("nov22_dec01"):
        state,features=classify(t,feed);counts[state]+=1
        if state!="accept": continue
        fixed=trial(t,tape,products,SIDES,CASH,D(0))
        account={"status":"suspended"} if suspended else trial(t,tape,products,SIDES,cash,loss[listed(t+19800)])
        if account["status"]=="unknown_exit":suspended=True
        if account["status"]=="settled":
            model=account["models"]["candidate"]
            cash+=D(str(model["net"]))
            for leg in model["legs"].values():
                loss[listed(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
        events.append(dict(t=t,features=features,standalone=fixed,account=account))
    out={}
    for group in ("standalone","account"):
        outcomes=[r[group] for r in events]
        stats={}
        for variant in ("candidate","mirror","long"):
            known=[item["models"][variant] for item in outcomes if "models" in item and item["models"][variant]["net"] is not None]
            stats[variant]=dict(priced=len(known),wins=sum(r["net"]>0 for r in known),
                **{k:sum(r[k] for r in known) if known else None for k in ("gross","fee","drag","net","stress")})
        out[group]=dict(counts=Counter(x["status"] for x in outcomes),outcomes=stats)
    return dict(counts=counts,events=events,summary=out,terminal_net=None if suspended else str(cash-CASH))


def run():
    import sys
    if "--capture" in sys.argv: capture()
    packed=INPUT.read_bytes();data=json.loads(gzip.decompress(packed))
    result=dict(market_sha256=sha256(packed).hexdigest(),workbook_sha256=sha256(BOOK.read_bytes()).hexdigest(),
                ledger=actual(data["ledger"]),later=later(data["later"]),new_orders=0)
    if "--write" in sys.argv: OUTPUT.write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    assert json.loads(OUTPUT.read_bytes())==result
    print(result["ledger"]["reasons"], result["ledger"]["reports"]["all"]["accept"])
    print(result["later"]["counts"],result["later"]["summary"])

if __name__=="__main__":run()
