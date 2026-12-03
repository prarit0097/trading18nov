"""Replay the census against testnet captures and report the priced denominators."""
from collections import Counter,defaultdict
from calendar import monthrange
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from account_edge_replay import modeled
from basket_replay import CASH, PRODUCTS, SYMBOLS, plan, reserve
from crosslead_v2 import endpoints
from crosslead_v2_capture import listed
from option_delta_capture import CACHE,KEYS,ROOT,read_response
from option_impulse import model


def initial():
    return dict(cash=CASH,loss=defaultdict(D),unresolved=False)


def with_size(t,ds,tape,products,state):
    if state["unresolved"]: return {"status":"suspended_after_unknown"}
    prior={s:[tape[s].get(t-60)] for s in SYMBOLS}
    if any(not a[0] or a[0]["volume"]<=0 for a in prior.values()):
        return {"status":"missing_active_prior"}
    day=listed(t+19800)
    chosen=plan(prior,ds,t,products,state["cash"],state["loss"][day])
    if not chosen: return {"status":"planning_veto"}
    if any(not tape[s].get(t) or tape[s][t]["volume"]<3 for s in SYMBOLS):
        return {"status":"insufficient_size_entry"}
    px={s:D(str(tape[s][t]["open"])) for s in SYMBOLS}
    budget=reserve(chosen[0],px,ds,products,state["cash"],state["loss"][day])
    if budget is None: return {"status":"opening_margin_or_risk_veto"}
    out=modeled(tape,products,t,ds)
    if out["net"] is None:
        state["unresolved"]=True
        return {"status":"unknown_exit","budget":budget,"outcome":out}
    state["cash"]+=D(str(out["net"]))
    for leg in out["legs"].values():
        state["loss"][listed(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
    return {"status":"settled","budget":budget,"outcome":out}


def raw_evidence(capture):
    target=ROOT/"option_delta_raw.json.gz"
    if not target.exists():
        raw={}
        for receipt in capture["receipts"]:
            buf=gzip.decompress((CACHE/receipt["filename"]).read_bytes())
            raw[receipt["raw_sha256"]]=buf.decode("utf-8")
        target.write_bytes(gzip.compress(json.dumps(raw,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    payload=json.loads(gzip.decompress(target.read_bytes()))
    for r in capture["receipts"]:
        buf=payload[r["raw_sha256"]].encode()
        assert sha256(buf).hexdigest()==r["raw_sha256"]
        returned=read_response(buf,r["start"],r["end"])
        assert len(returned)==r["rows"]
        kept={row[0]:row for row in capture["series"][r["symbol"]] if r["start"]<=row[0]<r["end"]}
        assert len(kept)==r["kept"] and all(returned[t]==v for t,v in kept.items())
    return payload


def summarize(rows):
    settled=[r["outcome"] for r in rows if r["status"]=="settled"]
    balance=high=CASH;draw=D(0)
    for r in settled:
        balance+=D(str(r["net"]));high=max(balance,high);draw=max(draw,high-balance)
    absent=any(r["status"]=="unknown_exit" for r in rows)
    sums={k:sum(r[k] for r in settled) if settled else None for k in ("gross","fee","drag","net","stress")}
    return dict(status=Counter(r["status"] for r in rows),priced=len(settled),wins=sum(r["net"]>0 for r in settled),
                win_rate=sum(r["net"]>0 for r in settled)/len(settled) if settled else None,
                settled=sums,settled_drawdown=float(draw) if settled else None,
                full_pnl=None if absent or not settled else float(balance-CASH))


def run():
    registry=(ROOT/"option_census_signals.json").read_bytes()
    registered=json.loads(registry)
    evidence_bytes=(ROOT/"option_delta_evidence.json.gz").read_bytes()
    evidence=json.loads(gzip.decompress(evidence_bytes))
    raw_evidence(evidence)
    signals=[{k:r[k] for k in ("t","side","month")} for r in registered["events"]]
    assert signals==evidence["signals"]
    market={s:{r[0]:dict(zip(KEYS,r)) for r in series} for s,series in evidence["series"].items()}
    products=json.loads(PRODUCTS.read_bytes())["products"]
    blocks={}
    for month in [f"2026-{m:02d}" for m in range(1,11)]:
        state={kind:{alt:initial() for alt in ("candidate","mirror","long")} for kind in ("original","three_contract_volume")}
        events=[]
        for signal in (s for s in signals if s["month"]==month):
            t=signal["t"];row={"t":t,"marks":{}}
            choices={"candidate":signal["side"],"mirror":-signal["side"],"long":1}
            for k,fun in (("original",model),("three_contract_volume",with_size)):
                row[k]={}
                for alt,side in choices.items():
                    sides=dict.fromkeys(SYMBOLS,side)
                    row[k][alt]=fun(t,sides,market,products,state[k][alt])
                    row["marks"][alt]=endpoints(market,products,t,sides)
            events.append(row)
        block={"events":events}
        for k in state:
            block[k]={alt:summarize([e[k][alt] for e in events]) for alt in state[k]}
            block[k]["matched"]={}
            for alt in ("mirror","long"):
                pairs=[(e[k]["candidate"]["outcome"]["net"],e[k][alt]["outcome"]["net"]) for e in events
                       if e[k]["candidate"]["status"]==e[k][alt]["status"]=="settled"]
                block[k]["matched"][alt]={"count":len(pairs),"candidate":sum(v[0] for v in pairs) if pairs else None,
                                           "control":sum(v[1] for v in pairs) if pairs else None}
        blocks[month]=block
    return dict(signal_registry_sha256=sha256(registry).hexdigest(),evidence_sha256=sha256(evidence_bytes).hexdigest(),
                registered_scheduled=sum(24*monthrange(2026,m)[1] for m in range(1,11)),
                directed_signals=len(signals),blocks=blocks,orders=0,account_fills=0)


if __name__=="__main__":
    results=run()
    (ROOT/"option_delta_results.json").write_text(json.dumps(results,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n",encoding="utf8")
    print("scheduled",results["registered_scheduled"],"signals",results["directed_signals"],
          "settled",sum(v["original"]["candidate"]["priced"] for v in results["blocks"].values()))
