
"""Reconcile every OctoBot replay fill, full captured account and acquired-lot returns."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json
import sys

from replay6010 import END, FEE, SOURCES, START, TAPES, US, checked, read_tape

OFFICIAL = "f4e20d6b2f12c74a707e5d964596cfebb596251b341dba14faf82e7ccdb2763b"


def iso(t):
    return datetime.fromtimestamp(t/US,UTC).isoformat()


def verifier(modulepath):
    sys.path.insert(0,str(modulepath.parent))
    import verify5983_stress as module
    return module


def qty(item):
    return D(item["fill_qty"])


def paid(item):
    return D(item["fee_paid"])


def leg(item):
    return D(item["limit"])


def read_inputs(args):
    raw=args.first.read_bytes()
    assert raw==args.repeat.read_bytes()
    x=json.loads(raw)
    assert x["source_pins"]==SOURCES and x["market_pins"]==TAPES
    assert x["archived_window_utc"]==[START,END]
    assert not x["notifications"] and not x["source_error_messages"]
    assert x["initial_portfolio"]=={"BTC":"10","USDT":"1000"}
    for name,digest in TAPES.items():
        checked(args.market/name,digest)
    return x,sha256(raw).hexdigest()


def validate_proofs(args, fills):
    history=verifier(args.market_verifier)
    names=list(TAPES)
    archive=args.market/"BTCUSDT-trades-2020-12-01.zip"
    checked(archive,OFFICIAL)
    assert archive.with_suffix(".zip.CHECKSUM").read_text().split()[0]==OFFICIAL
    required={}
    for f in fills:
        trade_id,stamp,receipt,price,amount,side=f["print"]
        record={"side":f["side"].upper(),"exchange_us":stamp,"receipt_us":receipt,
                "size":f["fill_qty"],"price":f["limit"],"trade_price":price,"trade_quantity":amount,"ack_us":f["order_ack_us"]}
        required.setdefault(int(trade_id),[]).append(record)
    official=history.signed_official(archive,required.keys())
    history.raw_market(args.market/names[1],"BTC",required,official)
    return len(official)


def transfer(f, balance):
    if f["side"]=="buy":
        assert f["fee_asset"]=="BTC" and paid(f)==qty(f)*FEE
        balance["BTC"]+=qty(f)-paid(f)
        balance["USDT"]-=qty(f)*leg(f)
    else:
        assert f["side"]=="sell" and f["fee_asset"]=="USDT" and paid(f)==qty(f)*leg(f)*FEE
        balance["BTC"]-=qty(f)
        balance["USDT"]+=qty(f)*leg(f)-paid(f)
    assert all(v>=0 for v in balance.values())


def read_quotes(tape):
    refs=[]
    for received,ex,(bid,ask,_,_) in read_tape(tape,"quotes"):
        if received>END:
            break
        if refs and received<START-3*US:
            refs.clear()
        refs.append((received,ex,bid,ask))
    assert refs[0][0]<=START<refs[-1][0]
    return refs


def order_checks(doc, refs):
    clocks=[r[0] for r in refs]
    reserved, balance={}, {"BTC":D(10),"USDT":D(1000)}
    joins=[(a["receipt_us"],1,i,a) for i,a in enumerate(doc["orders"])]
    joins.extend((f["print"][2],0,i,f) for i,f in enumerate(doc["fills"]))
    placements={}
    checks=[]
    for t, category, _, item in sorted(joins):
        ident=item["id"]
        assert START<=t<=END
        if category==0:
            active,left=reserved[ident]
            assert left>=qty(item)
            assert item["side"]==active["side"] and leg(item)==D(active["price"])
            assert item["order_ack_us"]==active["receipt_us"]
            reserved[ident]=(active,left-qty(item))
            if left==qty(item):
                del reserved[ident]
            transfer(item,balance)
        elif item["event"]=="place":
            assert item["receipt_us"]-item["plan_at_us"]==250_000
            assert ident not in placements
            i=bisect_right(clocks,t)-1
            quote=refs[i]
            age=t-quote[0]
            assert 0<=age<=3*US
            price,n=D(item["price"]),D(item["size"])
            assert n>0 and price>0 and n*price>=D(5)
            assert price==price.quantize(D(".01")) and n==n.quantize(D(".00001"))
            assert price<quote[3] if item["side"]=="buy" else price>quote[2]
            placements[ident]=item
            reserved[ident]=(item,n)
            checks.append({"id":ident,"quote_age_us":age,"bid":str(quote[2]),"ask":str(quote[3])})
        else:
            assert item["event"]=="cancel" and ident in reserved
            del reserved[ident]
        used_quote=sum(D(a["price"])*n for a,n in reserved.values() if a["side"]=="buy")
        held_base=sum(n for a,n in reserved.values() if a["side"]=="sell")
        assert used_quote<=balance["USDT"] and held_base<=balance["BTC"]
    assert sorted(reserved)==sorted(doc["end_open_orders"])
    assert balance=={k:D(v) for k,v in doc["ending_portfolio"].items()}
    return checks


def owned_lots(fills, pending):
    seed=D(10)
    lots=deque([(None,seed,D(0),D(0))])
    paired=defaultdict(lambda:[D(0),D(0),D(0),None])
    acquired=Counter()
    seed_sold=D(0)
    for item in fills:
        n, px, fee=qty(item),leg(item),paid(item)
        stamp=item["print"][2]
        if item["side"]=="buy":
            tail=n-fee
            assert tail>0
            acquired[item["id"]]+=tail
            lots.append((item["id"],tail,px,fee*px/tail))
            continue
        amount_left=n
        while amount_left:
            origin,left,entry,fee_rate_equiv=lots[0]
            leg_fill=min(amount_left,left)
            if origin:
                acc=paired[origin]
                acc[0]+=leg_fill
                acc[1]+=leg_fill*(px-entry)
                acc[2]+=leg_fill*fee_rate_equiv+fee*leg_fill/n
                acc[3]=stamp
            else:
                seed_sold+=leg_fill
            if leg_fill==left:
                lots.popleft()
            else:
                lots[0]=(origin,left-leg_fill,entry,fee_rate_equiv)
            amount_left-=leg_fill
    closed=[]
    for origin, qty_net in acquired.items():
        matched,gross,fees,time=paired[origin]
        assert 0<=matched<=qty_net
        if matched==qty_net and origin not in pending:
            closed.append((time,origin,matched,gross,fees,gross-fees))
    closed.sort()
    remainder=sum(v[1] for v in lots)
    assert remainder==sum(acquired.values())+seed_seeded_left(seed,seed_sold)-sum(x[0] for x in paired.values())
    return closed, remainder, seed_sold, len(acquired)-len(closed)


def seed_seeded_left(seed,sold):
    assert sold<=seed
    return seed-sold


def dd(values):
    current=peak=worst=D(0)
    for value in values:
        current+=value
        peak=max(peak,current)
        worst=max(worst,peak-current)
    return worst


def full_marker(refs, fills):
    balance={"BTC":D(10),"USDT":D(1000)}
    start=next(q for q in reversed(refs) if q[0]<=START)
    first=balance["USDT"]+balance["BTC"]*start[2]
    peak=first
    worst=D(0)
    visible_bid=start[2]
    quoted=[(q[0],0,i,q) for i,q in enumerate(refs) if q[0]>START]
    ft=[(f["print"][2],1,i,f) for i,f in enumerate(fills)]
    for t,case,_,row in sorted(quoted+ft):
        if case:
            transfer(row,balance)
        else:
            visible_bid=row[2]
        equity=balance["USDT"]+balance["BTC"]*visible_bid
        peak=max(peak,equity)
        worst=max(worst,peak-equity)
    last=balance["USDT"]+balance["BTC"]*visible_bid
    return {"start":str(first),"end":str(last),"quote_plus_btc_bid_mark_change":str(last-first),
            "marker_max_drawdown_usdt":str(worst),"hold_starting_inventory_end_mark":str(D(1000)+D(10)*visible_bid),
            "end_bid":str(visible_bid),"start_bid":str(start[2])}


def main(args):
    doc,repeat_sha=read_inputs(args)
    fills=doc["fills"]
    assert len(fills)==1038
    receipts=validate_proofs(args,fills)
    ref=read_quotes(args.market/next(iter(TAPES)))
    order_quotes=order_checks(doc,ref)
    closed,remain,seed_sales,open_acquisitions=owned_lots(fills,doc["end_open_orders"])
    assert len(closed)==15 and open_acquisitions==3 and seed_sales==D(10)
    assert remain==D(doc["ending_portfolio"]["BTC"])
    mark=full_marker(ref,fills)
    g,f,n=(sum(x[i] for x in closed) for i in (3,4,5))
    after_dd=dd(x[5] for x in closed)
    result={
        "id":6010,"group":"OctoBot / BTC spot market making","market":"Binance BTC/USDT spot",
        "period":"2020-12-01 10:00–14:00 UTC","exit":"Complete FIFO disposal of acquired orders",
        "archive_interval":"Event stream","interval":"1 s + 250 ms receipt","order_family":"Maker acquire/dispose",
        "repairs":"Offline live-mode adapter, serialized order plan",
        "quote_currency":"USDT","trades":len(closed),"unsettled":open_acquisitions,
        "gross_wins":sum(x[3]>0 for x in closed),"fee_wins":sum(x[5]>0 for x in closed),
        "net_wins":sum(x[5]>0 for x in closed),"gross":float(g),"fees":float(f),
        "after_fees":float(n),"net":float(n),"funding":0,"execution":0,
        "gross_dd":float(dd(x[3] for x in closed)),"fee_dd":float(after_dd),"net_dd":float(after_dd),
        "net_dd_pct":float(after_dd/D(mark["start"])),
        "realized_gross":float(g),"realized_after_fees":float(n),"realized_net":float(n),
    }
    report={
        "coverage":[[6010,"Tested · OctoBot BTC spot live-mode complete acquired lots",
                     "Offline pinned producer, distribution and consumer processed the historically sequenced BTC spot test. "
                     "Fifteen new acquisition orders were fully disposed with known costs. Ten seeded BTC were depleted separately, "
                     "and three partly disposed or open acquisitions remained. The vendor backtest launcher stays unsupported."]],
        "results":[result],"repeat_sha256":repeat_sha,"separately_verified_signed_print_ids":receipts,
        "order_quote_checks":order_quotes,"complete_FIFO_acquired_orders":[
            {"closed_utc":iso(t),"open_order_id":o,"base":str(q),"gross":str(g),"fee":str(f),"net":str(n)}
            for t,o,q,g,f,n in closed],
        "seeded_btc_disposed":str(seed_sales),"unresolved_acquisition_orders":open_acquisitions,
        "investment_mark":mark,"scope_limits":[
            "Shipped 2% to 10% spread, three bids and asks, one BTC/USDT pair and local reference. The upstream test holdings provided the 10 BTC and 1,000 USDT seed.",
            "The original producer, distribution and consumer run unchanged. The offline live-mode fixture serializes each plan and samples ticker-close input from the most recent visible trade once per second.",
            "Reported realized P&L includes source fills that ran through a fully disposed new acquisition, excluding unknown seeded acquisition costs and unclosed acquisition parents.",
            "BTC buy fees reduce acquired BTC and sell fees reduce proceeds at the public test fixture rate. Actual account fees and queue priority are unverified.",
            "The full portfolio mark uses historical bids for valuation and does not model a final liquidation."],
        "replay":doc,
    }
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified",len(fills),"modeled receipts",receipts,"exchange prints",len(closed),"complete acquired orders",g,f,n,mark)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("first","repeat","market","market-verifier","output"):
        p.add_argument("--"+arg,type=Path,required=True)
    main(p.parse_args())
