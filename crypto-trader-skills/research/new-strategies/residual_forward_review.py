"""Review the registered public residual observer at a fixed UTC cutoff."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3
from urllib.parse import urlencode

import residual_forward as obs
import residual_newdays as frozen
from replay import day
from round7_replay import index


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def snapshot(db_file, cutoff):
    """Copy only immutable, finished public phases from a single SQLite snapshot."""
    records = []
    with closing(sqlite3.connect(db_file.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("SELECT hash FROM registration").fetchall() == [(obs.filehash(obs.REG),)],
                "Local study registration mismatch")
        for t, phase, raw in db.execute("SELECT slot,phase,payload FROM receipt ORDER BY slot,phase"):
            row = json.loads(raw)
            if row["status"] != "in_progress" and row["finished"] <= cutoff:
                require(t <= cutoff and phase in obs.PHASES and t in obs.schedule(), "Unregistered phase")
                records.append([t, phase, row])
    return dict(cutoff_utc=datetime.fromtimestamp(cutoff,timezone.utc).isoformat(),
                registration_sha256=obs.filehash(obs.REG), records=records)


def verify_receipts(phase, slot, row, due, deadline):
    received = row.get("receipts", {})
    if not received:
        require(row["status"] not in ("signal","observed","below_cost","opposing_anchors","missing_history",
                "inactive_history","zero_forecast","missing_closed_bars","stale_or_unusable_price"),
                "Missing recorded market responses")
        return
    for key, rc in received.items():
        require(due <= rc["requested"] <= rc["received"] <= row["finished"], "Noncausal response timestamps")
        digest = rc["body_sha256"]
        require(len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), "Invalid response hash")
        if phase in ("decision","closed_bars"):
            start,end = (slot-3900,slot) if phase=="decision" else (slot,slot+900)
            query = urlencode(dict(symbol=key,resolution="5m",start=start,end=end-1))
            require(key in obs.STREAMS and rc["url"] == obs.BASE+"/history/candles?"+query and
                    end <= rc["requested"] and all(start <= b["time"] < end for b in rc["bars"]),
                    "Incorrect series or future candle")
        else:
            kind, symbol = key.split("/")
            endpoint={"book":"/l2orderbook/"+symbol+"?depth=1","mark":"/tickers/"+symbol}[kind]
            require(symbol in frozen.ASSETS and rc["symbol"]==symbol and rc["url"]==obs.BASE+endpoint,
                    "Incorrect price source")
    if row["status"] != "late":
        require(row["finished"] <= deadline, "Observation missed its deadline")
    if row["status"] not in ("late","incomplete_response","invalid_data"):
        require(not row.get("errors") and len(received)==8, "Incomplete observation marked usable")


def book_check(row):
    bad=[]
    for symbol in frozen.ASSETS:
        book,mark = [row["receipts"][k+"/"+symbol] for k in ("book","mark")]
        prices=[book["bid"],book["ask"],book["bid_size"],book["ask_size"],mark["mark"]]
        valid=(all(isfinite(x) for x in prices) and 0<book["bid"]<book["ask"] and mark["mark"]>0
               and min(book["bid_size"],book["ask_size"])>=3
               and all(0<=row["finished"]-r["updated_at"]<=3 and 0<=row["finished"]-r["received"]<=3
                       and r["updated_at"]<=r["received"] for r in (book,mark)))
        if not valid:
            bad.append(symbol)
    require((row["status"]=="observed")== (not bad) and bad==row.get("symbols",[]),
            "Quote freshness/depth classification mismatch")


def pnl_legs(entry, exit_row, sides, products):
    legs={}
    for s,side in sides.items():
        enter,leave=[r["receipts"]["book/"+s] for r in (entry,exit_row)]
        a,b = (D(str(enter["ask"])),D(str(leave["bid"]))) if side==1 else (
               D(str(enter["bid"])),D(str(leave["ask"])))
        qty=3*D(products[s]["contract_value"])
        gross=qty*side*(b-a)
        turnover=qty*(a+b)
        fee, drag=turnover*frozen.engine.FEE,turnover*frozen.engine.DRAG
        legs[s]=dict(side=side,entry=str(a),exit=str(b),gross=str(gross),fee=str(fee),drag=str(drag),
                     net=str(gross-fee-drag),stress_net=str(gross-D("1.5")*(fee+drag)),
                     leg_receipt_elapsed_seconds=leave["received"]-enter["received"])
    return legs


class Account:
    def __init__(self):
        self.cash=frozen.engine.CASH
        self.daily=defaultdict(D)
        self.hold=False
        self.settled=[]

    def loss(self,t):
        return max(D(0),-self.daily[day(t+19800)])

    def post(self,net,t):
        self.cash+=net
        self.daily[day(t+19800)]+=net

    def stats(self):
        equity=peak=frozen.engine.CASH
        drawdown=D(0)
        for v in self.settled:
            equity+=v
            peak=max(peak,equity)
            drawdown=max(drawdown,peak-equity)
        require(abs(equity-self.cash)<D("1e-8"),"Cash does not reconcile")
        return dict(closes=len(self.settled),wins=sum(n>0 for n in self.settled),
                    net_usd=str(sum(self.settled)) if self.settled else None,
                    settled_drawdown_usd=str(drawdown) if self.settled else None,
                    win_rate=sum(n>0 for n in self.settled)/len(self.settled) if self.settled else None,
                    unresolved_exposure_or_unknown_outcome=self.hold)


def model_candles(slot, state, signal, closed, products):
    sides,history=signal
    if state.hold:
        return {"status":"suspended"}
    plan=frozen.engine.plan(history,sides,slot,products,state.cash,state.loss(slot))
    if not plan:
        return {"status":"planning_veto"}
    if closed is None:
        state.hold=True
        return {"status":"pending_closed_bars"}
    if closed["status"] not in ("observed","missing_closed_bars"):
        state.hold=True
        return {"status":"censored_closed_bars"}
    tapes=index({s:rc["bars"] for s,rc in closed["receipts"].items()})
    original,record=frozen.engine.close_basket(tapes,slot,plan[0],sides,products,state.cash,state.loss(slot))
    if original=="exit_unobservable":
        state.hold=True
    if original=="settled":
        changes=[]
        for leg in record["legs"]:
            net=D(str(leg["gross"]))-D(str(leg["fee"]))-D(str(leg["drag"]))
            changes.append(net)
            state.post(net,leg["exit"])
        state.settled.append(sum(changes))
    return dict(status=original,pretrade_reserve=plan[1],result=record,
                full_closed_series=closed["status"]=="observed")


def model_quotes(slot,state,signal,entry,exit_row,products):
    sides,history=signal
    if state.hold:
        return {"status":"suspended"}
    if entry is None or entry["status"]!="observed":
        return {"status":"pending_entry" if entry is None else entry["status"]}
    plan=frozen.engine.plan(history,sides,slot,products,state.cash,state.loss(slot))
    if plan is None:
        return {"status":"planning_veto"}
    prices={s:D(str(entry["receipts"]["book/"+s]["ask" if side==1 else "bid"])) for s,side in sides.items()}
    funded=frozen.engine.reserve(plan[0],prices,sides,products,state.cash,state.loss(slot))
    if not funded:
        return {"status":"opening_budget_veto"}
    for s in sides:
        stop,target=frozen.engine.levels(prices[s],D(products[s]["tick_size"]),sides[s])
        mark=D(str(entry["receipts"]["mark/"+s]["mark"]))
        if not min(stop,target)<mark<max(stop,target):
            return {"status":"outside_initial_bracket","symbol":s}
    anchor=entry["finished"]
    if int(anchor)//3600!=int(anchor+605)//3600:
        return {"status":"funding_window"}
    if exit_row is None or exit_row["status"]!="observed":
        state.hold=True
        return dict(status="pending_exit" if exit_row is None else "censored_exit",entry_anchor=anchor)
    legs=pnl_legs(entry,exit_row,sides,products)
    net=sum(D(z["net"]) for z in legs.values())
    state.post(net,exit_row["finished"])
    state.settled.append(net)
    return dict(status="priced_endpoint",legs=legs,net_usd=str(net),entry_reserve=funded,
                scheduled_deadline=anchor+600,observed_seconds_after_deadline=exit_row["finished"]-anchor-600,
                protected_ten_minute_outcome=None)


def report(snap):
    cutoff=datetime.fromisoformat(snap["cutoff_utc"]).timestamp()
    reg=json.loads(obs.REG.read_bytes())
    require(snap["registration_sha256"]==obs.filehash(obs.REG) and reg["spec"]==obs.registration()
            and reg["registered_at"]<reg["spec"]["clocks"][0],"Registration verification failed")
    data={}
    for t,p,r in snap["records"]:
        require((t,p) not in data and t in obs.schedule() and p in obs.PHASES and
                t<=r["finished"]<=cutoff, "Wrong or duplicate phase record")
        data[t,p]=r
    products=json.loads(frozen.engine.PRODUCTS.read_bytes())["products"]
    candles,quotes=Account(),Account()
    counts=Counter()
    details=[]
    for t in obs.schedule():
        if t+1>cutoff:
            continue
        dec,ent,end,closed=[data.get((t,p)) for p in obs.PHASES]
        if not dec:
            require(not any((ent,end,closed)), "Child receipt without decision")
            counts["no_finished_decision_at_cutoff"]+=1
            continue
        counts[dec["status"]]+=1
        detail=dict(slot=t,decision=dec["status"],phases={p:data[t,p]["status"] for p in obs.PHASES if (t,p) in data})
        details.append(detail)
        verify_receipts("decision",t,dec,t+1,t+30)
        signal=None
        if all(k in dec.get("receipts",{}) for k in obs.STREAMS) and dec["status"] not in (
                "invalid_data","late","incomplete_response"):
            tapes=index({s:r["bars"] for s,r in dec["receipts"].items()})
            label,signal=frozen.propose(tapes,t,products)
            require(label==dec["status"] and (signal is None or signal[0]==dec["directions"]),
                    "Frozen signal or signs differ")
            detail["coverage"]={s:dict(present=len(tapes[s]),positive_trade=sum(b["volume"]>0 for b in tapes[s].values()),
                                      latest_positive=tapes[s].get(t-300,{}).get("volume",0)>0)
                                for s in frozen.ASSETS}
        if signal is None:
            require(not ent or ent["status"]=="no_on_time_signal", "Entry without signal")
            require(not end or end["status"]=="no_usable_entry", "Exit without signal")
            require(not closed or closed["status"]=="no_on_time_signal", "Postdecision bars without signal")
            for child,parent in [(ent,dec),(end,ent),(closed,dec)]:
                require(not child or (parent and child["finished"]>=parent["finished"] and
                        not child.get("receipts")), "Skipped phase chronology differs")
            continue
        if ent:
            verify_receipts("entry",t,ent,dec["finished"],t+55)
            if ent["status"] in ("observed","stale_or_unusable_price"):
                book_check(ent)
        if end and end["status"]!="no_usable_entry":
            require(ent and ent["status"]=="observed", "Exit lacks verified entry")
            verify_receipts("exit",t,end,ent["finished"]+600,ent["finished"]+605)
            if end["status"] in ("observed","stale_or_unusable_price"):
                book_check(end)
        if closed:
            verify_receipts("closed_bars",t,closed,t+905,t+935)
        detail["signal_sides"]=signal[0]
        if closed and closed["status"] in ("observed","missing_closed_bars"):
            bar_tapes=index({s:r["bars"] for s,r in closed["receipts"].items()})
            complete=all(set(tape)=={t,t+300,t+600} for tape in bar_tapes.values())
            require(complete==(closed["status"]=="observed"), "Closed-bar coverage label differs")
            detail["all_signal_mark_open_endpoints"]=frozen.markout(bar_tapes,t,signal[0],products)
        detail["closed_candle_model"]=model_candles(t,candles,signal,closed,products)
        detail["public_book_endpoint_model"]=model_quotes(t,quotes,signal,ent,end,products)
    return dict(asof=snap["cutoff_utc"],registration_sha256=snap["registration_sha256"],
                normalized_evidence_sha256=sha256(encoded(snap)).hexdigest(),scheduled=len(obs.schedule()),
                due=sum(t+1<=cutoff for t in obs.schedule()),decision_counts=dict(counts),
                finished_phases=len(data),clocks=details,closed_candle_model=candles.stats(),
                fixed_horizon_book_estimate=quotes.stats(),account_orders=0,account_fills=0,account_net=None)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asof",type=datetime.fromisoformat)
    parser.add_argument("--db",type=Path,default=obs.RUN/"receipts.sqlite")
    parser.add_argument("--snapshot",type=Path,default=obs.ROOT/"residual_forward_review_inputs.json.gz")
    parser.add_argument("--out",type=Path,default=obs.ROOT/"residual_forward_review_results.json")
    args=parser.parse_args()
    if args.asof:
        require(args.asof.utcoffset() is not None and args.asof.timestamp()<=datetime.now(timezone.utc).timestamp(),
                "A historical timezone-qualified cutoff is required")
        snap=snapshot(args.db,args.asof.timestamp())
        args.snapshot.write_bytes(gzip.compress(encoded(snap),mtime=0))
    else:
        snap=json.loads(gzip.decompress(args.snapshot.read_bytes()))
    result=report(snap)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(result["asof"],result["decision_counts"],result["finished_phases"])
