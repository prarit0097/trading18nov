"""Independently verify one-basket equity and source clocks across three route delays."""
import argparse
from bisect import bisect_left
from decimal import Decimal as D, getcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

getcontext().prec=60
A,B="XBTUSDM","XBTMU24"
TICKER_LAGS=(0,250,1000)
SEED=D("0.001")
MINUTE=60000
DAY="2024-09-01"
PROOF_SHA="82db008d07017ab7dce0ee0291f1edd69bb373fd863d8df66f7ca8141e345322"
MAKER_TAKER={"maker":D("0.0002"),"taker":D("0.0006")}

def clocks(tapes, begin, open_fill, close, lag):
    ix = {s:[row[0] for row in tape] for s,tape in tapes.items()}
    first_available=(max(rows[0] for rows in ix.values())//MINUTE)*MINUTE
    results, early_opens, early_closes=[],[],[]
    for poll in range(first_available,close+1,MINUTE):
        rows={}
        for s,times in ix.items():
            i=bisect_left(times,poll-lag)-1
            if i>=0:
                rows[s]=tapes[s][i]
        if len(rows)<2:
            assert poll<begin
            continue
        spread=rows[A][1]-rows[B][1]
        if poll<=begin and (spread<D(35)-D("14.999") or spread>D(35)+D("14.999")):
            early_opens.append(poll)
        if open_fill < poll*1000 and spread>D(35):
            early_closes.append(poll)
        if poll in (begin,close):
            results.append({"source_poll_ms":poll,"spread":str(spread),
                            "ticker_age_ms":{s:poll-row[0] for s,row in rows.items()}})
    assert early_opens==[begin] and early_closes==[close]
    return {"ticker_report_lag_ms":lag,"predicates":results}

def measure(variant,rates,marks):
    orders,fills=variant["orders"],variant["fills"]
    assert len(orders)==len(fills)==4 and all(not row["remaining"] for row in orders)
    assert all(not order["prior_same_side_open_ids"] for order in orders)
    assert variant["remaining_lots"]=={A:0,B:0} and not variant["unresolved_order_ids"]
    cash_flow, per_fill, funding=[],[],[]
    for order, fill in zip(orders,fills,strict=True):
        assert order["id"]==fill["id"] and order["arrival_us"]<=fill["fill_us"]
        signed=1 if fill["side"]=="buy" else -1
        assert fill["qty"]==order["qty"]==1
        price=D(fill["price"])
        fee=MAKER_TAKER[fill["role"]]/price
        assert abs(fee-D(fill["fee_btc"]))<D("1e-45")
        per_fill.append(fee)
        cash_flow.append(D(signed)/price)
    a_open, b_open, a_close, _=fills
    assert a_open["symbol"]==a_close["symbol"]==A and b_open["symbol"]==B
    for row in rates:
        event=int(row["time"])
        if a_open["fill_us"] < event*1000 < a_close["fill_us"]:
            mark=marks[event]
            rate=D(row["fundingRate"])
            debit=-rate/D(mark["open"])
            funding.append({"timestamp_ms":event,"rate":str(rate),"mark_open":mark["open"],
                            "debit_btc":str(debit),"minimum_open_minute_mark":mark["low"],
                            "maximum_open_minute_mark":mark["high"]})
    gross=sum(cash_flow,D(0))
    charged=sum(per_fill,D(0))
    signed_funding=sum((D(row["debit_btc"]) for row in funding),D(0))
    net=gross-charged+signed_funding
    parent=variant["conditional_pnl"]
    for key,val in {"gross_btc":gross,"fee_btc":charged,"funding_btc":signed_funding,"net_btc":net}.items():
        assert abs(D(parent[key])-val)<D("1e-44"),(key,parent[key],val)
    terminal=SEED+net
    assert net>0
    exposure_at_execution=sum((D(1)/D(f["price"]) for f in fills[:2]),D(0))
    return {"gross_btc":str(gross),"unrounded_fee_btc":str(charged),
            "unrounded_fees_by_order_btc":[str(f) for f in per_fill],
            "funding_btc":str(signed_funding),"funding_events":funding,
            "net_btc":str(net),"synthetic_starting_equity_btc":str(SEED),
            "end_closed_equity_btc":str(terminal),"closed_basket_drawdown_btc":"0",
            "closed_basket_return_pct":str(net/SEED*100),
            "one_x_opening_notional_btc_at_executions":str(exposure_at_execution)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--prior",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--sensitivity",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    sys.path.insert(0,str(args.prior))
    from screen5767 import read_trades, PIN
    from verify_quote_trade_clock5767 import checked_zip
    tapes={s:read_trades(args.data, alias, DAY)[0] for s,alias in ((A,"BTCUSDM"),(B,B))}
    rates,funding_hash=checked_zip(args.data,f"BTCUSDM-fundingRates-{DAY}.zip")
    marks,mark_hash=checked_zip(args.data,f"BTCUSDM-1m-{DAY}.zip")
    marks={int(row["time"]):row for row in marks}
    assert [int(row["time"]) for row in rates]==[1725163200000,1725192000000,1725220800000]
    ledgers=[]
    for delay,f in ((0,args.sensitivity/"latency-0.json"),(100000,args.baseline),
                    (250000,args.sensitivity/"latency-250.json")):
        blob=f.read_bytes()
        proof=json.loads(blob)
        assert proof["source_sha256"]==PIN and not proof["results"]
        assert sha256(blob).hexdigest()==PROOF_SHA if delay==100000 else proof["order_arrival_delay_us"]==delay
        assert funding_hash==proof["funding_source_archive"]["sha256"] and mark_hash==proof["funding_source_archive"]["mark_1m_sha256"]
        for variant in proof["conditional_paths"]:
            orders,fills=variant["orders"],variant["fills"]
            assert all(o["arrival_us"]==o["poll_ms"]*1000+delay+((o["id"]-1)%2)*25000 for o in orders)
            ticker_reports=[clocks(tapes,orders[0]["poll_ms"],fills[1]["fill_us"],orders[2]["poll_ms"],lag) for lag in TICKER_LAGS]
            ledgers.append({"arrival_delay_us":delay,"path":variant["path"],"report_sha256":sha256(blob).hexdigest(),
                            "ticker_clocks":ticker_reports,"equity":measure(variant,rates,marks)})
    out={"source_sha256":PIN,"strategy_id":5767,"ledger_rows":ledgers,
         "notes":[
            "Rows are alternative model settings for a single basket and may not be pooled.",
            "The drawdown is measured only at initial equity and completion of this one basket.",
            "The two alternative order clocks and the unchanged-source predicates survive up to 1 second of bounded added ticker-publication lag. This tests causality without assuming the actual deployed ticker receipt.",
            "Trading fees and funding use unrounded inverse arithmetic. Counterfactual matching and no account-specific fee tiers are assumptions.",
         ]}
    result=(json.dumps(out,sort_keys=True,indent=2)+"\n").encode()
    args.output.write_bytes(result)
    print(sha256(result).hexdigest())
    for row in ledgers:
        print(row["arrival_delay_us"],row["path"],row["equity"]["net_btc"],
              row["ticker_clocks"][0]["predicates"])

if __name__=="__main__":
    main()
