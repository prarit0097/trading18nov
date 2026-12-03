"""Paired and sequential evaluation of a delayed, fee-aware basket exit."""
from collections import Counter, defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from account_edge_replay import CASH, PRODUCTS, COINS, trial, units_of
from basket_replay import FEE, DRAG, levels
from crosslead_v2_capture import listed

ROOT = Path(__file__).resolve().parent


def dollar(px, exit_px, sides, qty):
    gross = sum(qty[s]*sides[s]*(exit_px[s]-px[s]) for s in COINS)
    turnover = sum(qty[s]*(exit_px[s]+px[s]) for s in COINS)
    return gross,turnover*FEE,turnover*DRAG


def exit_policy(tape, t, sides, prices, products, original):
    entry={s:D(v) for s,v in prices.items()}
    qty=units_of(products)
    limits={s:levels(entry[s],D(products[s]["tick_size"]),sides[s]) for s in COINS}
    hurdle=sum(entry[s]*qty[s] for s in COINS)*(FEE+DRAG)
    activation=None
    for when in range(t,t+540,60):
        marks={s:tape["MARK:"+s].get(when) for s in COINS}
        # Protective orders operate throughout the delay, including the minute
        # after the trigger and before an early execution at its boundary.
        if any(row is None for row in marks.values()):
            return "mark_path_unknown",dict(net=None,stress=None),activation
        for s,bar in marks.items():
            stop,target=limits[s]
            lo,hi=D(str(bar["low"])),D(str(bar["high"]))
            low_limit,high_limit=sorted((stop,target))
            if lo<=low_limit or hi>=high_limit:
                return "ordinary_bracket",original,activation
        if activation is not None:
            clock=when+60
            trade={s:tape[s].get(clock) for s in COINS}
            if any(row is None or row["volume"]<3 for row in trade.values()):
                return "early_exit_price_unknown",dict(net=None,stress=None),activation
            quotes={s:D(str(row["open"])) for s,row in trade.items()}
            legs={}
            for s in COINS:
                gross=qty[s]*sides[s]*(quotes[s]-entry[s])
                turnover=qty[s]*(quotes[s]+entry[s])
                legs[s]=dict(exit_evidence_clock=clock,entry=float(entry[s]),exit=float(quotes[s]),
                    net=float(gross-turnover*(FEE+DRAG)))
            gross,fee,drag=dollar(entry,quotes,sides,qty)
            return "early_exit",dict(gross=float(gross),fee=float(fee),drag=float(drag),
                    net=float(gross-fee-drag),stress=float(gross-D("1.5")*(fee+drag)),legs=legs),activation
        if when+120<t+600:
            closes={s:D(str(bar["close"])) for s,bar in marks.items()}
            gross,fee,drag=dollar(entry,closes,sides,qty)
            if gross-fee-drag>hurdle:
                activation=dict(known_after=when+60,threshold=float(hurdle),estimated_net=float(gross-fee-drag))
    return "ordinary_deadline_or_bracket",original,activation


def decoded(data):
    tape={}
    for s,v in data["coins"].items():
        for name,key in ((s,"trades"),("MARK:"+s,"marks")):
            tape[name]={r[0]:dict(zip(("time","open","high","low","close","volume"),r)) for r in v[key]}
    return tape


def score_block(tape,events,products,mode):
    cash=CASH
    loss=defaultdict(D)
    suspended=False
    rows=[]
    for e in events:
        t=e["t"]
        if mode=="sequential" and suspended:
            rows.append(dict(t=t,status="suspended_after_unresolved_exit"))
            continue
        baseline=trial(tape,products,t,e["sides"],e["features"],cash,loss[listed(t+19800)])
        if mode=="standalone" and baseline["status"]!=e["standalone"]["status"]:
            raise ValueError("Historical fixed entry differs")
        if baseline["status"] not in ("modeled","unresolved_exit"):
            rows.append(dict(t=t,status=baseline["status"]))
            continue
        ordinary=baseline["models"]["candidate"]
        label,adjusted,trigger=exit_policy(tape,t,e["sides"],baseline["prices"],products,ordinary)
        rows.append(dict(t=t,status=label,trigger=trigger,result=adjusted,baseline_net=ordinary["net"],
                         baseline_stress=ordinary["stress"]))
        if mode=="sequential":
            if adjusted["net"] is None:
                suspended=True
            else:
                cash+=D(str(adjusted["net"]))
                for leg in adjusted["legs"].values():
                    loss[listed(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
    marked=[r for r in rows if r.get("result",{}).get("net") is not None]
    both=[r for r in marked if r["baseline_net"] is not None]
    peak=wealth=dd=0
    for r in marked:
        wealth+=r["result"]["net"]
        peak=max(wealth,peak)
        dd=max(dd,peak-wealth)
    return dict(states=dict(Counter(r["status"] for r in rows)),settled=len(marked),
                wins=sum(r["result"]["net"]>0 for r in marked),net=wealth if marked else None,
                stress=sum(r["result"]["stress"] for r in marked) if marked else None,
                known_close_drawdown=dd if marked else None,unknown=sum("result" in r and r["result"]["net"] is None for r in rows),
                paired=dict(n=len(both),adjusted_net=sum(r["result"]["net"] for r in both),
                            baseline_net=sum(r["baseline_net"] for r in both),baseline_wins=sum(r["baseline_net"]>0 for r in both),
                            adjusted_wins=sum(r["result"]["net"]>0 for r in both)),events=rows)


def run():
    evidence=ROOT/"account_edge_evidence.json.gz"
    hist=ROOT/"account_edge_history.json"
    data=json.loads(gzip.decompress(evidence.read_bytes()))
    history=json.loads(hist.read_bytes())
    products=json.loads(PRODUCTS.read_bytes())["products"]
    blocks={}
    for label,block in history["blocks"].items():
        tape=decoded(data["blocks"][label])
        blocks[label]={mode:score_block(tape,block["events"],products,mode) for mode in ("standalone","sequential")}
    result=dict(evidence_sha256=sha256(evidence.read_bytes()).hexdigest(),history_sha256=sha256(hist.read_bytes()).hexdigest(),
                blocks=blocks,orders=0,account_pnl=None)
    return result


if __name__=="__main__":
    import sys
    path=ROOT/"basket_lock_results.json"
    out=run()
    if "--verify" in sys.argv:
        assert out==json.loads(path.read_bytes())
    else:path.write_text(json.dumps(out,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    for month,modes in out["blocks"].items():
        for mode,v in modes.items():
            print(month,mode,{k:x for k,x in v.items() if k!="events"})
