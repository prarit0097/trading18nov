"""Reconstruct buyer support, basket attribution and quote coverage independently."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
from xml.etree import ElementTree
from zipfile import ZipFile

from alt_public_verify import expected_leg, near

ROOT=Path(__file__).resolve().parent
BOOK=ROOT.parents[1]/"outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx"
JOURNAL=ROOT.parents[1]/"runs/trade1/entries.json"
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
QTY=dict(zip(SYMS,(D(".003"),D(".03"),D(3),D(3))))
QTY["DOGEUSD"]=D(300)
FIELDS=dict(gross="Gross P&L $",fees="Fees $",funding="Funding $",net="Net P&L $")


def dec(x):
    return D(str(x))


def signal(ts, tape):
    floor=int(ts)//60*60
    ps=[];votes=[]
    for s in SYMS:
        bytime=tape[s]
        one=[bytime.get(floor-60*m) for m in range(11,1,-1)]
        if None in one:return "missing",None,None
        for bucket in (one[:5],one[5:]):
            if sum(dec(q[3]) for q in bucket)<=0:return "no_turnover",None,None
        def share(b):
            return sum(dec(q[4]) for q in b)/sum(dec(q[3]) for q in b)
        r=dec(one[-1][2])/dec(one[5][1])-1
        if r>0 and share(one[5:])>D(".5") and share(one[5:])>share(one[:5]):votes.append(s)
        ps.append(r)
    middle=sum(sorted(ps)[1:3])/2
    state="breadth" if len(votes)<3 or SYMS[0] not in votes else "cost" if middle<=D(".00178") else "accept"
    return state,votes,middle


def sheets():
    with ZipFile(BOOK) as book:
        root=ElementTree.fromstring(book.read("xl/worksheets/sheet2.xml"))
        sheet={}
        for row in root.findall(".//{*}row"):
            sheet[int(row.get("r"))]={''.join(ch for ch in c.get("r") if ch.isalpha()):''.join(c.itertext()) for c in row}
    headers=sheet[5]
    return [{headers[k]:v for k,v in data.items() if k in headers} for i,data in sheet.items() if i>5 and data.get("E")=="Yes"]


def trade_stats(group):
    group=sorted(group,key=lambda r:r["exit"])
    legs=[q for r in group for q in r["legs"]]
    total={k:sum(dec(q[v]) for q in legs) for k,v in FIELDS.items()}
    equity=peak=dd=D(0)
    for e in group:
        equity+=e["net"];peak=max(peak,equity);dd=max(dd,peak-equity)
    return dict(total,baskets=len(group),legs=len(legs),winning_baskets=sum(r["net"]>0 for r in group),
                winning_legs=sum(dec(q["Net P&L $"])>0 for q in legs),drawdown=dd)


def ledger(source,expected,journal=None):
    groups=defaultdict(list)
    trades=sheets()
    assert len(trades)==len({r['Entry order ID'] for r in trades})==209
    for q in trades:groups[int(q["Batch ID"].split('-')[1])].append(q)
    rows=[];mins=defaultdict(list);private_orders=None
    if journal is not None:
        private_orders={str(i["order"]["id"]):i for i in json.loads(journal.read_bytes()) if i.get("order")}
    excel_epoch=dec(25569)
    for ns,legs in sorted(groups.items()):
        t=dec(ns)/D(10**9)
        known_end=int(t)//60*60-60
        mins["last_bar_close_before_batch_seconds"].append(t-known_end)
        state,votes,room=signal(t,source)
        for r in legs:
            fill=(dec(r["First fill UTC"])-excel_epoch)*86400
            assert fill>t>known_end
            mins["batch_before_first_fill_seconds"].append(fill-t)
            if private_orders is not None:
                intent=private_orders[r["Entry order ID"]]
                assert intent["batch_id"]==r["Batch ID"]
                stamp=dec(datetime.fromisoformat(intent["order"]["created_at"]).timestamp())
                assert stamp>known_end and stamp>=t
                mins["batch_before_exchange_order_seconds"].append(stamp-t)
                mins["last_bar_close_before_exchange_order_seconds"].append(stamp-known_end)
        rows.append(dict(state=state,legs=legs,exit=max(dec(r['Last exit fill UTC']) for r in legs),
                         composition=tuple(sorted(r["Coin"] for r in legs)),net=sum(dec(r["Net P&L $"]) for r in legs)))
    subsets=dict(all=rows,first_32=rows[:32],last_33=rows[32:],
                 four_distinct=[r for r in rows if len(set(r["composition"]))==4],
                 four_named=[r for r in rows if set(r["composition"])==set(SYMS) and len(r["legs"])==4])
    assert Counter(r["state"] for r in rows)==expected["reasons"]
    output={}
    for group,arr in subsets.items():
        g={}
        for label,sub in (("all",arr),("accept",[r for r in arr if r["state"]=="accept"]),("skip",[r for r in arr if r["state"]!="accept"])):
            rep=trade_stats(sub)
            if group in expected["reports"]:
                compare=expected["reports"][group][label]
                for k,v in rep.items():
                    if compare[k] is None:assert not sub
                    else:near(v,compare[k])
            g[label]=rep
        output[group]=g
    same=Counter();weighted=D(0);selected=D(0)
    for r in (e for e in rows if e["state"]=="accept"):
        peers=[p for p in rows if p["state"]!="accept" and p["composition"]==r["composition"]]
        if not peers:same["without_peer"]+=1;continue
        same["with_peer"]+=1;weighted+=sum(p["net"] for p in peers)/len(peers);selected+=r["net"]
    affected=[r for r in subsets["four_distinct"] if r not in subsets["four_named"]]
    return dict(stats=output,composition_counts=Counter("+".join(e["composition"]) for e in affected),
                causal_timing={k:{'n':len(v),'min':min(v),'median':median(v),'max':max(v)} for k,v in mins.items()},
                same_composition_comparison=dict(same,selected_net=selected,matched_declined_net=weighted))


def coverage(tape,observations,later,expected,market,products):
    assert [r["t"] for r in observations]==list(range_slots())
    cold={r["t"]:r for r in later["events"]};totals=defaultdict(list);subsets=defaultdict(list);reason=Counter()
    sample=[];count_legs=0;suspended=False;account_counts=Counter()
    for r in observations:
        t=r["t"];state,votes,room=signal(t,tape)
        assert state==r["why"] and votes==r["features"]["buyers"];near(room,r["features"]["median_return"])
        reason[state]+=1
        assert (t in cold)==(state=="accept")
        status=cold[t]["standalone"]["status"] if t in cold else "declined"
        if t in cold:
            trial=cold[t]["standalone"]
            account=cold[t]["account"]
            # Both accounting views had identical eligibility before the first unresolved exit.
            assert account["status"]==("suspended" if suspended else status)
            account_counts[account["status"]]+=1
            if not suspended and status=="settled":
                near(account["models"]["candidate"]["net"],trial["models"]["candidate"]["net"])
            if account["status"]=="unknown_exit":suspended=True
            if any(market[s].get(t-60,[0]*6)[5]<=0 for s in SYMS):assert status=="inactive_prior"
            elif any(market[s].get(t,[0]*6)[5]<3 for s in SYMS):assert status=="entry_insufficient"
            else:
                for variant,side in (("candidate",1),("long",1),("mirror",-1)):
                    g=f=x=D(0);complete=True;model=trial["models"][variant]
                    for s in SYMS:
                        cal=expected_leg(t,market,products,s,side);q=model.get("legs",{}).get(s)
                        count_legs+=1
                        if cal is None:complete=False;continue
                        if q and "gross" in q:
                            assert q["reason"]==cal["reason"] and q["exit_evidence_clock"]==cal["end"]
                            for k in ("gross","fee","drag"):near(cal[k],q[k])
                        g+=cal["gross"];f+=cal["fee"];x+=cal["drag"]
                    if complete:near(g-f-x,model["net"]);near(g-D("1.5")*(f+x),model["stress"])
                    else:assert model["net"] is None
                    if variant=="candidate":assert status==("settled" if complete else "unknown_exit")
        for venue,prices in r["prices"].items():
            if set(prices)!=set(SYMS):continue
            increments=[];fees=[]
            for s in SYMS:
                a,b=map(dec,prices[s])
                increments.append((b-a)*QTY[s]);fees.append((b+a)*QTY[s]*D(".00089"))
            gross=sum(increments);cost=sum(fees);group="accepted" if t in cold else "declined"
            for label in ("all",str(t//60%60)):
                totals[f"{venue}/{group}/{label}"].append((t,gross,cost))
            if t in cold:
                subsets[f"{venue}/{status}"].append(gross-cost)
                if venue=="delta_mark" and status=="settled":
                    sample.append((t,gross-cost,dec(cold[t]["standalone"]["models"]["candidate"]["net"])))
    assert reason==later["counts"]
    assert account_counts==later["summary"]["account"]["counts"]
    assert suspended and later["terminal_net"] is None
    for label,entries in totals.items():
        k=expected[label]; assert len(entries)==k["clocks"] and sum(g>c for _,g,c in entries)==k["wins"]
        gs=sum(g for _,g,c in entries);cs=sum(c for _,g,c in entries)
        near(gs,k["gross"]);near(gs-cs,k["net"]);near(gs-D("1.5")*cs,k["stress"])
        days=defaultdict(D)
        for t,g,c in entries:days[datetime.fromtimestamp(t,timezone.utc).date().isoformat()]+=g-c
        assert set(days)==set(k["days"])
        for day,v in days.items():near(v,k["days"][day])
    return dict(classifications=reason,recomputed_exit_or_missing=count_legs,markout_by_observation={
        k:dict(n=len(v),wins=sum(x>0 for x in v),net=sum(v)) for k,v in subsets.items()},
        paired_priced_sample=sample)


def range_slots():
    start=int(datetime(2026,11,22,tzinfo=timezone.utc).timestamp())
    return (t for t in range(start,start+10*86400,300) if t%3600 in (300,1200,2100))


def read(p):
    return json.loads((ROOT/p).read_bytes())


def run():
    results=read("buyer_support_results.json");expected=read("buyer_support_coverage_results.json")
    for name,h in (("buyer_support_inputs.json.gz",results["market_sha256"]),("buyer_support_coverage_inputs.json.gz",expected["input_sha256"])):
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==h
    assert hashlib.sha256(BOOK.read_bytes()).hexdigest()==results["workbook_sha256"]
    data=json.loads(gzip.decompress((ROOT/"buyer_support_inputs.json.gz").read_bytes()))
    rows=json.loads(gzip.decompress((ROOT/"buyer_support_coverage_inputs.json.gz").read_bytes()))
    def index(x):return {s:{r[0]:r for r in records} for s,records in x.items()}
    source=read("rotation_five_receipts.json")["current_products"]
    audit=dict(actual=ledger(index(data["ledger"]["external"]),results["ledger"],JOURNAL if JOURNAL.exists() else None),
               later=coverage(index(data["later"]["external"]),rows,results["later"],expected["groups"],index(data["later"]["delta"]),source))
    outfile=ROOT/"buyer_support_checks_results.json"
    printable=json.loads(json.dumps(audit,default=str))
    if "--write" in __import__('sys').argv:outfile.write_text(json.dumps(printable,separators=(",",":"))+"\n",encoding="utf8")
    saved=json.loads(outfile.read_bytes())
    if not JOURNAL.exists():
        for field in ("batch_before_exchange_order_seconds","last_bar_close_before_exchange_order_seconds"):
            saved["actual"]["causal_timing"].pop(field,None)
    assert printable==saved
    print(json.dumps({k:audit["actual"][k] for k in ("causal_timing","same_composition_comparison","composition_counts")},default=str))
    print(json.dumps(audit["later"],default=str))


if __name__=="__main__":
    run()
