"""Compare the previously specified portfolio profit lock with R6 native exits."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import sys

from basket_lock import exit_policy
import r6_session_transport as history

OUT=history.ROOT/"r6_exit_lock_results.json.gz"


def adjusted(t,sides,tape,terms,cash,loss):
    baseline=history.attempt(t,sides,tape,terms,cash,loss)
    if "model" not in baseline:
        return baseline
    entries={s:str(tape[s][t]["open"]) for s in sides}
    reason,model,trigger=exit_policy(tape,t,sides,entries,terms,baseline["model"])
    return dict(status="settled" if model["net"] is not None else "unknown_exit",model=model,
                trigger=trigger,reason=reason,reserve=baseline["reserve"])


def replay(events,tape,terms,walk):
    cash=peak=history.CASH
    dd=D(0)
    next_entry=0
    suspended=False
    losses=defaultdict(D)
    ledger=[]
    for event in events:
        t=event["t"]
        day=(t+19800)//86400
        if walk and suspended:
            row=dict(status="suspended")
        elif walk and t<next_entry:
            row=dict(status="overlap")
        else:
            row=adjusted(t,event["sides"],tape,terms,cash if walk else history.CASH,losses[day] if walk else D(0))
        ledger.append(row)
        if walk and row["status"]=="unknown_exit":
            suspended=True
        if walk and row["status"]=="settled":
            model=row["model"]
            cash+=D(str(model["net"]))
            peak=max(peak,cash)
            dd=max(dd,peak-cash)
            next_entry=max(v["exit_evidence_clock"] for v in model["legs"].values())
            for leg in model["legs"].values():
                losses[(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(leg["net"])))
    counts=history.summarize(ledger)
    counts.update(reasons=Counter(r["reason"] for r in ledger if "reason" in r),
                  activations=sum(r.get("trigger") is not None for r in ledger))
    if walk:
        counts.update(terminal_net=None if suspended else float(cash-history.CASH),observed_dd=float(dd),
                      terminal_dd=None if suspended else float(dd))
    return ledger,counts


def study():
    events=history.signals()
    baseline=history.load(history.OUT)
    p=history.load(history.MARKET)
    n=history.load(history.NATIVE_PACK)
    series=dict(production=defaultdict(list),demo=defaultdict(list))
    for receipt in p["production"]:
        series["production"][receipt["symbol"]].extend(receipt["rows"])
    for piece in n["dates"].values():
        for s,rr in piece["minute"].items():
            series["demo"][s].extend(rr)
    result=dict(original_sha256=history.digest(history.OUT),protocol_sha256=history.sha256(
        (history.ROOT/"r6_exit_lock_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),venues={},orders=0)
    for venue,terms in (("demo",n["products"]),("production",p["production_products"])):
        tape=history.indexed(series[venue])
        report={}
        for key in ("standalone","chronological"):
            base=baseline["venues"][venue]["policies"]["candidate"][key]
            rows,totals=replay(events,tape,terms,key=="chronological")
            ref=history.summarize(base)
            report[key]=dict(rows=rows,summary=totals,original=ref,paired=history.pairing(rows,base))
            if key=="standalone":
                assert all((a["status"] in ("settled","unknown_exit"))==(b["status"] in ("settled","unknown_exit")) for a,b in zip(rows,base,strict=True))
                for name,select in (("first_week",lambda e:e["day"]<"2026-11-26"),("second_week",lambda e:e["day"]>="2026-11-26")):
                    pairs=[(a,b) for e,a,b in zip(events,rows,base,strict=True) if select(e)]
                    left,right=zip(*pairs)
                    report[key][name]=dict(adjusted=history.summarize(left),original=history.summarize(right),paired=history.pairing(left,right))
        result["venues"][venue]=report
    return result


if __name__=="__main__":
    result=study()
    if "--write" in sys.argv:
        history.write(OUT,result)
    assert history.load(OUT)==result
    for v,report in result["venues"].items():
        for k,row in report.items():print(v,k,row["summary"],row["paired"])
