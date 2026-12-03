"""Match preregistered family signals to sealed Delta displayed bid/ask and mark exits."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json

from basket_replay import CASH, DRAG, FEE, PRODUCTS, SYMBOLS, levels, reserve
from family_transfer import ROOT, PROTOCOL, check_freeze, decision, grid, halves, merged
from liquidation_joint import DELTA, index_delta, quote_asof, rows

ARCHIVE=Path("F:/Trade-research-scratch/triad-forward")
RUNS=[
    ("microtape","run-1796239693917-5572"),
    ("microtape","run-1796243599657-3008"),
    ("microrep_20261203","run-1796258621387-7892"),
    ("book_transport_extension","run-1796261460077-8988")]


def quotes(idx,t):
    result={s:quote_asof(idx,s,t*1000) for s in SYMBOLS}
    for s,v in result.items():
        if not v["reason"] and min(D(str(v[k])) for k in ("bid_contracts","ask_contracts"))<3:
            v["reason"]="thin_book"
    return result


def evaluate():
    check_freeze()
    bars=merged("books");blocks=halves(bars);products=json.loads(PRODUCTS.read_bytes())["products"]
    seen=set(); sources={}; evidence=[]; count=Counter()
    for parent,name in RUNS:
        directory=ARCHIVE/parent/name
        manifest=json.loads((directory/"status.json").read_bytes())
        if not manifest["terminal"] or manifest["source"]!=DELTA or tuple(manifest["symbols"])!=SYMBOLS:
            raise ValueError("Wrong or open depth source")
        idx=index_delta(rows(directory,manifest,manifest["chunks"]))
        start,end=idx[2]
        sources[name]=dict(start_ms=start,end_ms=end,hashes={c["file"]:c["sha256"] for c in manifest["chunks"]})
        for t in grid((start+999)//1000,end//1000):
            if t in seen:continue
            seen.add(t);count["clocks"]+=1
            why,sides,features=decision(bars,blocks,products,t)
            count[why]+=1
            entry=quotes(idx,t);deadline=quotes(idx,t+600)
            usable=lambda q:all(v["reason"] is None for v in q.values())
            count["complete_entry"]+=int(usable(entry))
            count["complete_deadline"]+=int(usable(deadline))
            count["complete_pair"]+=int(usable(entry) and usable(deadline))
            rec=dict(t=t,run=name,rule=why,sides=sides,features=features,entry_books=entry,deadline_books=deadline)
            evidence.append(rec)
            if not sides or not usable(entry):continue
            px={s:D(str(entry[s]["ask" if sides[s]>0 else "bid"])) for s in SYMBOLS}
            orders=[dict(symbol=s,quantity=str(3*D(products[s]["contract_value"])),leverage=5) for s in SYMBOLS]
            budget=reserve(orders,px,sides,products,CASH,D(0))
            # Each observation is an isolated cash/fee scenario. The historical
            # strategy's account simulations remain in family_transfer_history.
            if not budget: count["margin_veto"]+=1;continue
            rec["reserve"]=budget;legrows={}
            for s in SYMBOLS:
                stop,target=levels(px[s],D(products[s]["tick_size"]),sides[s])
                when=t+600;kind="deadline"
                for u in range(t,t+600,60):
                    mark=bars["MARK:"+s].get(u)
                    if mark is None:kind="missing_mark";break
                    adverse=D(str(mark["low" if sides[s]>0 else "high"]))
                    favorable=D(str(mark["high" if sides[s]>0 else "low"]))
                    if sides[s]*(adverse-stop)<=0:when,kind=u+60,"stop";break
                    if sides[s]*(favorable-target)>=0:when,kind=u+60,"target";break
                q=quotes(idx,when)[s]
                if kind=="missing_mark" or q["reason"]:
                    legrows[s]=dict(status=kind if kind=="missing_mark" else q["reason"]);continue
                exitpx=D(str(q["bid" if sides[s]>0 else "ask"]))
                if kind=="target":exitpx=min(exitpx,target) if sides[s]>0 else max(exitpx,target)
                units=D(products[s]["contract_value"])*3
                gross=(exitpx-px[s])*sides[s]*units
                costs=(px[s]+exitpx)*units*(FEE+DRAG)
                legrows[s]=dict(status="modeled",entry=str(px[s]),exit=str(exitpx),time=when,kind=kind,
                                net=float(gross-costs),stress=float(gross-D("1.5")*costs))
            rec["legs"]=legrows
            if all(x["status"]=="modeled" for x in legrows.values()):
                rec["net"]=sum(x["net"] for x in legrows.values());count["fully_priced"]+=1
    return dict(protocol=PROTOCOL,sources=sources,counts=count,events=evidence,orders=0,account_net=None)


if __name__=="__main__":
    result=evaluate()
    (ROOT/"family_transfer_books.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(result["counts"])
