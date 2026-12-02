"""Independently reconcile the #4547 June 1 prefix through the KSM rotation."""

import argparse
import json
import sys
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

PREVIOUS = "302daf9d529dedb101502ecda6425881e901c2fa5ed48d6dc5847567c91446c1"
FUNDING_RECEIPT = "8a3c75546cc50fd518e94d3ddbf1f6b74563f5054e2b9234023b1b7374bcba7b"
START_MS = 1654041600000
DAY_MS = 86_400_000
FEE = D("0.0004")
TOLERANCE = D("1e-20")


def same(a,b):
    assert abs(D(a)-D(b))<TOLERANCE,(a,b)


def cash_and_drawdown(orders,funding,issuer,rates,checked_rows):
    symbols = {row["symbol"] for row in orders}
    marks = {symbol:checked_rows(issuer,symbol,"mark") for symbol in symbols}
    minute_close = {s:{int(r[6])+1:D(r[4]) for r in rows} for s,rows in marks.items()}
    envelopes = {s:{int(r[0]):(D(r[3]),D(r[2])) for r in rows} for s,rows in marks.items()}
    settlements = {
        (int(r[0]),s):D(r[2]) for s in symbols for r in checked_rows(issuer,s,"funding")
        if START_MS<=int(r[0])<START_MS+DAY_MS
    }
    end = orders[-1]["arrival_ms"]
    updates = {(row["event_ms"],"AXS_USDT"):row for row in funding}
    assert len(updates)==len(funding)
    tape = [(row["arrival_ms"],0,row) for row in orders]
    tape += [(ms,1,(symbol,rate)) for (ms,symbol),rate in settlements.items() if ms<=end]
    tape += [(ms,2,None) for ms in range(START_MS+60_000,end+1,60_000)]
    tape.sort(key=lambda row:row[:2])
    wallet=peak=D(1000)
    position=D(0)
    basis=D(0)
    symbol=None
    gross_total=fees_total=funding_total=cycle_net=worst=worst_fraction=D(0)
    completed=[]
    filled_rates=[]
    checked_takes=[]
    for clock,event,row in tape:
        equity_mark = basis
        if event==0:
            direction = row["direction"]
            quantity = D(row["quantity"])
            filled = [(D(p),D(q)) for p,q in row["fills"]]
            assert quantity>0 and sum(q for _,q in filled)==quantity
            total = sum(p*q for p,q in filled)
            fee = total*FEE
            vwap = total/quantity
            assert row["arrival_ms"]-row["submitted_ms"]==40
            same(vwap,row["vwap"])
            same(fee,row["fees"])
            if "conservative_market_take_bound" in row:
                low,high = envelopes[row["symbol"]][clock-clock%60_000]
                worst_gap=max(abs(px/mark-1) for px,_ in filled for mark in (low,high))
                limit=D(row["conservative_market_take_bound"])
                assert worst_gap<limit
                checked_takes.append((row["symbol"],clock,worst_gap,limit))
            if direction in {"buy","sell"}:
                assert position==0
                symbol=row["symbol"]
                position=quantity if direction=="buy" else -quantity
                basis=vwap
                gross=D(0)
                cycle_net=-fee
            else:
                assert symbol==row["symbol"] and abs(position)>=quantity>0
                assert direction==("closebuy" if position>0 else "closesell")
                sign=1 if position>0 else -1
                gross=(vwap-basis)*quantity*sign
                position-=quantity*sign
                cycle_net+=gross-fee
                if position==0:
                    completed.append(cycle_net)
            equity_mark=vwap
            gross_total+=gross
            fees_total+=fee
            wallet+=gross-fee
            same(wallet,row["cash_after"])
            same(position,row["position_after"])
            same(gross,row["gross"])
        elif event==1:
            funded,rate=row
            if not position or symbol!=funded:
                assert (clock,funded) not in updates
                continue
            ledger=updates.pop((clock,funded))
            official=rates[(clock,funded)]
            assert rate==D(official["signed_rate"])==D(ledger["signed_rate"])
            assert D(ledger["quantity"])==position
            mark=D(official["mark_event_at_nominal_clock"]["mark_price"])
            assert mark==D(ledger["exchange_time_public_mark"])
            prior_mark=D(official["latest_mark_received_by_funding_clock"]["mark_price"])
            assert prior_mark==D(ledger["causal_capture_mark"])
            same(-position*prior_mark*rate,ledger["capture_mark_model_cash"])
            cash=-position*mark*rate
            same(cash,ledger["modeled_cash"])
            wallet+=cash
            cycle_net+=cash
            funding_total+=cash
            same(wallet,ledger["cash_after"])
            equity_mark=mark
            filled_rates.append({"event_ms":clock,"symbol":funded,"held_quantity":position,
                                 "verified_rate":rate,"model_mark":mark,"model_cash":cash})
        else:
            equity_mark=minute_close[symbol][clock] if position else D(0)
        equity=wallet+(equity_mark-basis)*position
        peak=max(peak,equity)
        worst=max(worst,peak-equity)
        worst_fraction=max(worst_fraction,(peak-equity)/peak)
    assert not updates
    return {"modeled_order_count":len(orders),"fully_closed_position_cycles":len(completed),
            "positive_net_cycles":sum(value>0 for value in completed),
            "gross_realized_usdt":gross_total,"fees_usdt":fees_total,
            "modeled_funding_usdt":funding_total,"realized_net_usdt":wallet-D(1000),
            "terminal_cash_usdt":wallet,"terminal_quantity":position,
            "last_arrival_ms":end,"sampled_drawdown_usdt":worst,"sampled_drawdown_fraction":worst_fraction,
            "validated_price_caps":len(checked_takes),"matched_funding_events":filled_rates}


def check(repo,new_file,issuer,output,ksm=None):
    research = repo/"research"
    sys.path.insert(0,str(research/"round116-4547"))
    from verify_4547_economics import checked_rows,events,match_signed_ticks

    before = research/"round115-4547/fmz-round115-4547-stateful-direction-correction.json"
    prior = json.loads(before.read_bytes())
    old_file = research/"round116-4547/round116-4547-axs-through-285.json"
    assert sha256(old_file.read_bytes()).hexdigest()==PREVIOUS
    old = json.loads(old_file.read_bytes())
    base_orders = events(prior,old)
    base_digest = sha256(new_file.read_bytes()).hexdigest()
    new = json.loads(new_file.read_bytes())
    assert new["previous_report_sha256"]==PREVIOUS
    path = research/"round116-4547/round116-4547-funding-inputs.json"
    assert sha256(path.read_bytes()).hexdigest()==new["funding_input_sha256"]==FUNDING_RECEIPT
    funding = json.loads(path.read_bytes())
    rates = {(r["funding_time_ms"],r["symbol"].replace("USDT","_USDT")):r
             for r in funding["held_clock_mark_proxies"]}
    results={}
    for label in ("collector_replay","venue_last_sensitivity"):
        model=new[label]
        first,last = model["order_ledger"][0],base_orders[-1]
        assert all(first[k]==last[k] for k in ("symbol","direction","arrival_ms","quantity","fills","cash_after"))
        orders=base_orders+model["order_ledger"][1:]
        assert all(a["arrival_ms"]<=b["submitted_ms"] for a,b in zip(orders,orders[1:]))
        result=cash_and_drawdown(orders,model["modeled_funding"],issuer,rates,checked_rows)
        same(result["terminal_cash_usdt"],model["terminal_cash_usdt"])
        same(result["terminal_quantity"],model["terminal_position"])
        assert model["next_gap"] is None
        assert model["next_source_transition"]["symbol"]=="KSM_USDT"
        assert model["next_source_transition"]["minute"]==810
        result["signed_native_ticker_matches"]=match_signed_ticks(issuer,model["ticker_observations"])
        results[label]=result
    ksm_digest=None
    if ksm is not None:
        ksm_digest=sha256(ksm.read_bytes()).hexdigest()
        ksm_report=json.loads(ksm.read_bytes())
        assert ksm_report["input_sha256"]["previous_axs_replay"]==base_digest
        model=ksm_report["modeled_venue_branch"]
        baseline=new["collector_replay"]
        prefix=base_orders+baseline["order_ledger"][1:]
        first,last=model["orders"][0],prefix[-1]
        assert all(first[k]==last[k] for k in ("symbol","direction","arrival_ms","quantity","fills","cash_after"))
        orders=prefix+model["orders"][1:]
        assert all(a["arrival_ms"]<=b["submitted_ms"] for a,b in zip(orders,orders[1:]))
        result=cash_and_drawdown(orders,baseline["modeled_funding"],issuer,rates,checked_rows)
        same(result["terminal_cash_usdt"],model["terminal_cash_usdt"])
        same(result["terminal_quantity"],model["terminal_position"])
        assert model["gap"] is None and model["boundary"]["symbol"]=="ENS_USDT" and model["boundary"]["minute"]==900
        result["signed_native_ticker_matches"]=match_signed_ticks(issuer,model["ticker_observations"])
        results["ksm_venue_execution_extension"]=result
    report={"strategy_id":4547,"continuation_sha256":base_digest,
            "drawdown_method":"Signed completed minute closes plus equity at fills and modeled funding.",
            "reconciled_scenarios":results,
            "scope":"Fixed June 1 replay from 00:00 to the pre-KSM state at 13:30 UTC. Fees and funding are modeled. The whole day and original BTC/ETH outcome remain unscored."}
    if ksm_digest is not None:
        report["ksm_venue_scenario_sha256"]=ksm_digest
        report["scope"]+=" The separately labeled venue execution extension ends at the pre-ENS rotation at 15:00."
    output.write_text(json.dumps(report,default=str,indent=2)+"\n",encoding="utf-8",newline="\n")
    for label,result in results.items():
        print(label,{k:str(v) for k,v in result.items()
                     if k not in {"matched_funding_events","signed_native_ticker_matches"}})
    print(sha256(output.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("repo","continuation","issuer","output"):
        parser.add_argument(name,type=Path)
    parser.add_argument('--ksm',type=Path)
    args=parser.parse_args()
    check(args.repo,args.continuation,args.issuer,args.output,args.ksm)
