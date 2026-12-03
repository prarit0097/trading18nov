"""Read-only independent verification of fill, wallet, workbook, and order preflight evidence."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from contextlib import closing
from statistics import median
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]
ACCOUNT=PROJECT/"runs/trade1"
BOOK=PROJECT/"outputs/01a1df70-6789-76b0-9431-f0c905a7987a/trade1.xlsx"
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)
RESULT=ROOT/"fill_reference_checks_results.json"
FIELDS=("spot_move","basis_change","entry_vs_mark","exit_vs_mark","mark_move","fees","funding","gross","net","mark_net","spot_net")
FOUR={"BTCUSD","ETHUSD","SOLUSD","XRPUSD"}


def num(x):
    return Decimal(str(x))


def micros(value):
    dt=datetime.fromisoformat(value) if isinstance(value,str) else value
    duration=dt.replace(tzinfo=timezone.utc)-EPOCH if dt.tzinfo is None else dt-EPOCH
    return (duration.days*86400+duration.seconds)*1000000+duration.microseconds


def workbook():
    book=load_workbook(BOOK,read_only=True,data_only=True)
    try:
        table=book["Trades"].values
        header=next(row for row in table if row and row[0]=="Coin")
        result={}
        for row in table:
            r=dict(zip(header,row))
            if r.get("Verified")=="Yes":
                key=str(r["Entry order ID"])
                assert key not in result
                result[key]=r
        return result
    finally:
        book.close()


def load_legs():
    account=json.loads((ACCOUNT/"ledger.json").read_bytes())
    assert account["environment"]=="india_testnet"
    raw=account["raw"]
    receipts={str(v["order"]["id"]):v for v in json.loads((ACCOUNT/"entries.json").read_bytes()) if v.get("order")}
    exit_obs=json.loads((ACCOUNT/"time-exits.json").read_bytes())
    assert all(not {"bid","ask","best_bid","best_ask"}.intersection(attempt) for r in exit_obs.values() for attempt in r["attempts"])
    fills={str(v["order_id"]):v for v in raw["fills"]}
    assert len(fills)==len(raw["fills"])==418
    payments={p["meta_data"]["fill_uuid"]:p for p in raw["transactions"] if p["transaction_type"]=="commission"}
    amounts=Counter()
    counts=Counter()
    cashflows=Counter()
    for p in raw["transactions"]:
        assert p["asset_symbol"]=="USD"
        typ=p["transaction_type"]
        amounts[typ]+=num(p["amount"])
        counts[typ]+=1
        if typ=="cashflow":
            m=p["meta_data"]
            cashflows[m["product_symbol"],num(m["entry_price"]),num(m["exit_price"]),num(m["position_size"]),num(p["amount"])]+=1
    assert len(payments)==counts["commission"]==418
    table=workbook()
    legs=[]
    for tr in account["trades"]:
        assert tr["campaign_verified"] and tr["status"]=="closed" and tr["position"]=="long"
        ident=str(tr["order_id"])
        excel=table.pop(ident)
        assert len(tr["exit_order_ids"])==1
        a,b=(fills.pop(k) for k in (ident,str(tr["exit_order_ids"][0])))
        assert {a["id"],b["id"]}==set(tr["fill_ids"])
        sj=receipts[ident]
        assert a["product_symbol"]==b["product_symbol"]==tr["symbol"]==excel["Coin"]==sj["plan"]["symbol"]
        assert tr["batch_id"]==excel["Batch ID"]==sj["batch_id"]
        assert a["side"]=="buy" and b["side"]=="sell" and a["role"]==b["role"]=="taker"
        assert all(num(x)==3 for x in (a["size"],b["size"],excel["Contracts"],excel["Filled"],excel["Exited"]))
        q=num(a["size"])*num(tr["contract_value"])
        p0,p1=[num(f["price"]) for f in (a,b)]
        assert p0==num(excel["Entry $"]) and p1==num(excel["Exit $"])
        gross=(p1-p0)*q
        if gross:
            key=tr["symbol"],p0,p1,num(a["size"]),gross
            assert cashflows[key]>0
            cashflows[key]-=1
        wallets=[payments.pop(f["id"]) for f in (a,b)]
        for f,w in zip((a,b),wallets):
            assert num(f["commission"])==-num(w["amount"]) and w["meta_data"]["product_symbol"]==tr["symbol"]
        fee=-sum(num(p["amount"]) for p in wallets)
        fund=num(tr["funding"])
        net=gross-fee+fund
        begin,end=[micros(f["created_at"]) for f in (a,b)]
        assert begin==micros(tr["first_fill_at"]) and end==micros(tr["closed_at"])
        assert abs(micros(excel["First fill UTC"])-begin)<1000 and abs(micros(excel["Last exit fill UTC"])-end)<1000
        for field,expected in [("Gross P&L $",gross),("Net P&L $",net),("Fees $",fee),("Funding $",fund)]:
            assert abs(num(excel[field])-expected) <= num(".00000001")
        mark0,mark1=[num(f["meta_data"]["mark"]) for f in (a,b)]
        spot0,spot1=[num(f["meta_data"]["spot"]) for f in (a,b)]
        assert all(not {"best_bid","best_ask","bid","ask"}.intersection(f["meta_data"]) for f in (a,b))
        mark=(mark1-mark0)*q
        spot=(spot1-spot0)*q
        entry_diff=(mark0-p0)*q
        exit_diff=(p1-mark1)*q
        assert gross==mark+entry_diff+exit_diff
        batch=int(tr["batch_id"].split("-")[1])
        observed=dict(gross=gross,net=net,funding=fund,fees=fee,mark_move=mark,spot_move=spot,basis_change=mark-spot,
                      entry_vs_mark=entry_diff,exit_vs_mark=exit_diff,spot_net=spot-fee+fund,mark_net=mark-fee+fund)
        lg=dict(s=tr["symbol"],q=q,begin=begin,end=end,batch=batch,spot0=spot0,spot1=spot1,px0=p0,px1=p1,
                posted=max(micros(p["created_at"]) for p in wallets),expected=observed)
        assert batch<begin*1000<end*1000
        if "preflight_quote" in sj:
            quote=sj["preflight_quote"]
            bid,ask=(num(quote[k]) for k in ("bid","ask"))
            ex=quote["exchange_timestamp_us"];seen=micros(quote["checked_at"]);sent=micros(sj["submission_started_at"])
            assert 0<bid<=ask and (ask-bid)/bid==num(quote["spread_fraction"]) and 0<=seen-ex<15000000
            assert seen<=sent and ex<=begin
            lg["quote"]=dict(exchange_age_at_local_check_us=seen-ex,check_to_submit_us=sent-seen,exchange_quote_to_fill_us=begin-ex,
                local_submit_to_exchange_fill_us=begin-sent,fill_minus_ask=q*(p0-ask),
                half_spread=q*(ask-bid)/2,fill_minus_midpoint=q*(p0-(ask+bid)/2),same_fill_entry_vs_mark=entry_diff)
            assert lg["quote"]["fill_minus_ask"]+lg["quote"]["half_spread"]==lg["quote"]["fill_minus_midpoint"]
        legs.append(lg)
    assert not table and not fills and not payments and not any(cashflows.values())
    for k,field,sign in [("cashflow","gross",1),("commission","fees",-1),("funding","funding",1)]:
        assert amounts[k]==sign*sum(r["expected"][field] for r in legs)
    assert sum(amounts.values())==sum(r["expected"]["net"] for r in legs)
    return legs,dict(wallet_rows=counts,wallet_amounts_usd=amounts,verified_legs=len(legs))


def verify_slice(groups,reference):
    legs=[r["expected"] for g in groups for r in g]
    assert (len(groups),len(legs))==(reference["baskets"],reference["legs"])
    for k in FIELDS:
        assert sum(r[k] for r in legs)==num(reference[k])
    for k,v in reference["absolute_components"].items():
        assert sum(abs(r[k]) for r in legs)==num(v)
    for k in ("net","spot_net","mark_net"):
        assert sum(r[k]>0 for r in legs)==reference[k+"_positive_legs"]
        assert sum(sum(r["expected"][k] for r in g)>0 for g in groups)==reference[k+"_positive_baskets"]
    for mode in ("mark","spot"):
        assert sum((r["net"]>0)!=(r[mode+"_net"]>0) for r in legs)==reference[mode+"_actual_win_disagreements"]
    assert sum(r["spot_move"]>r["fees"] for r in legs)==reference["spot_moved_more_than_fees"]


def depth_coverage(legs):
    captures=[]
    for file in ACCOUNT.glob("shadow-books-*.json"):
        packet=json.loads(file.read_bytes())
        assert packet["environment"]=="india_testnet"
        captures.extend(row["capture"] for row in packet["comparisons"] if row.get("capture"))
    with closing(sqlite3.connect((ACCOUNT/"four-ready-quotes.sqlite3").as_uri()+"?mode=ro",uri=True)) as conn:
        for table in ("observations","deadline_books"):
            for payload, in conn.execute("SELECT payload FROM "+table):
                captures.extend(json.loads(payload).get("coins",{}).values())
    quotes=set()
    for c in captures:
        book=c.get("book") or {}
        if c.get("status")!="valid" or not c.get("book_observed_at") or not book.get("buy") or not book.get("sell"):
            continue
        received=int(num(c["book_observed_at"])*1000000)
        updated=int(book["last_updated_at"])
        bid=max(book["buy"],key=lambda v:num(v["price"]))
        ask=min(book["sell"],key=lambda v:num(v["price"]))
        if updated<=received and 0<num(bid["price"])<=num(ask["price"]) and min(num(bid["size"]),num(ask["size"]))>=3:
            quotes.add((book["symbol"],received,updated,num(bid["price"]),num(ask["price"])))
    by_symbol=defaultdict(list)
    for s,*v in sorted(quotes):
        by_symbol[s].append(v)
    out={}
    for us in (3000000,15000000):
        grouped={}
        for kind in ("entry","exit"):
            diffs=[]
            for leg in legs:
                # For the entry, quotes must already be known at batch creation; exits are compared against the fill clock.
                end=leg["begin"] if kind=="entry" else leg["end"]
                known=leg["batch"]//1000 if kind=="entry" else end
                valid=[p for p in by_symbol[leg["s"]] if end-us<=p[1]<=p[0]<=known]
                if valid:
                    _,_,bid,ask=max(valid)
                    diffs.append(leg["q"]*((leg["px0"]-ask) if kind=="entry" else (bid-leg["px1"])))
            grouped[kind]=dict(matched=len(diffs),sum_fill_cost_against_earlier_touch=sum(diffs) if diffs else None)
        out[str(us//1000000)+"s"]=grouped
    earliest_protective=min(int(p.name.split("-")[0])*1000 for p in (ACCOUNT/"protective-quotes").glob("*/*.jsonl.gz"))
    out["protective_tape_starts_after_final_exit"]=earliest_protective>max(r["end"] for r in legs)
    return out


def check():
    ref=json.loads((ROOT/"fill_reference_results.json").read_bytes())
    assert sha256(BOOK.read_bytes()).hexdigest()==ref["workbook_sha256"]
    legs,out=load_legs()
    baskets=defaultdict(list)
    for row in legs:
        baskets[row["batch"]].append(row)
    groups=[g for _,g in sorted(baskets.items())]
    states=[]
    late_postings=0
    for group in groups:
        t=group[0]["batch"]
        excess=Decimal(0)
        missing=False
        for row in group:
            past=[p for p in legs if p["s"]==row["s"] and 0<t-p["end"]*1000<3600000000000]
            if not past:
                missing=True
                continue
            p=max(past,key=lambda x:x["end"])
            assert p["batch"]<t
            late_postings+=int(p["posted"]*1000>=t)
            prior=p["expected"]
            ret=(p["spot1"]-p["spot0"])/p["spot0"]
            friction=(prior["fees"]+max(Decimal(0),prior["mark_move"]-prior["gross"]))/(p["q"]*p["spot0"])
            excess+=row["q"]*p["spot1"]*(ret-friction)
        states.append("missing" if missing else "accepted" if excess>0 else "rejected")
    for label,subset in [("all",range(len(groups))),("first_32",range(32)),("last_33",range(32,len(groups))),
            ("exact_four",[i for i,g in enumerate(groups) if {r["s"] for r in g}==FOUR])]:
        for state,target in ref["retrospective_baskets"][label].items():
            verify_slice([groups[i] for i in subset if state=="all" or states[i]==state],target)
    for s,target in ref["by_coin"].items():
        part=[[r for r in g if r["s"]==s] for g in groups]
        verify_slice([p for p in part if p],target)
    out["prior_commissions_posted_at_or_after_next_decision"]=late_postings
    out["separate_shadow_and_candidate_depth"]=depth_coverage(legs)
    out["quote_subset"]={}
    for s in ("all",*sorted(ref["by_coin"])):
        subset=[r for r in legs if s=="all" or r["s"]==s]
        q=[r["quote"] for r in subset if "quote" in r]
        summary=dict(eligible=len(subset),quoted=len(q))
        for field in ("fill_minus_ask","half_spread","fill_minus_midpoint","same_fill_entry_vs_mark"):
            summary[field+"_usd"]=sum((r[field] for r in q),Decimal(0))
        summary["fill_above_quoted_ask"]=sum(r["fill_minus_ask"]>0 for r in q)
        summary["fill_below_quoted_ask"]=sum(r["fill_minus_ask"]<0 for r in q)
        summary["fill_at_quoted_ask"]=sum(r["fill_minus_ask"]==0 for r in q)
        for field in ("exchange_age_at_local_check_us","check_to_submit_us","exchange_quote_to_fill_us","local_submit_to_exchange_fill_us"):
            timings=[r[field] for r in q]
            summary[field]=[min(timings),median(timings),max(timings)] if timings else []
        out["quote_subset"][s]=summary
    out["reference_counterfactual"]={}
    for k in ("entry_vs_mark","exit_vs_mark"):
        diffs=[r["expected"][k] for r in legs]
        out["reference_counterfactual"][k]=dict(negative=sum(min(0,x) for x in diffs),positive=sum(max(0,x) for x in diffs),
            adverse_legs=sum(x<0 for x in diffs),worst_leg=min(diffs),best_leg=max(diffs))
    for key,fields in [("entry",("entry_vs_mark",)),("exit",("exit_vs_mark",)),("both",("entry_vs_mark","exit_vs_mark"))]:
        hypothetical=[r["expected"]["net"]-sum(min(0,r["expected"][k]) for k in fields) for r in legs]
        out["reference_counterfactual"][key+"_only_adverse_replaced"]=dict(wins=sum(x>0 for x in hypothetical),net=sum(hypothetical))
    return json.loads(json.dumps(out,default=str))


if __name__=="__main__":
    import sys
    result=check()
    if "--write" in sys.argv:
        RESULT.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    assert json.loads(RESULT.read_bytes())==result
    print("Verified",result["verified_legs"],"ledger positions and",result["quote_subset"]["all"]["quoted"],"pre-submit quote receipts.")
