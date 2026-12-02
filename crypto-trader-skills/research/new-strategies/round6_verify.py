"""Check round 6 closed basket chronology, cash flows and the September margin floor."""
import argparse
from collections import Counter
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
import json
from pathlib import Path

from collect import utc
from round6_inputs import BLOCKS, inputs
from round6_rules import SYMBOLS, UNITS, propose


def check(cache,report):
    data,features,_=inputs(cache)
    products=json.loads((Path(__file__).resolve().parents[2]/"runs/trade1/candidate-input-products.json").read_bytes())["products"]
    result=json.loads(report.read_bytes())
    floor_counts=Counter()
    minimum=None
    maximum=None
    baskets=legs=0
    for label,left,right in BLOCKS:
        tapes={s:{r["time"]:r for r in data[label][s]} for s in SYMBOLS}
        first,end=utc(left),utc(right)
        for name,cell in result["blocks"][label]["rules"].items():
            previous=first
            totals=[D(0),D(0),D(0)]
            winners=0
            equity=peak=D("136.80")
            dd=D(0)
            for basket in cell["baskets"]:
                t=basket["entry"]
                assert first<=previous<=t<end-600 and 0<t%3600<3000
                rows=basket["legs"]
                assert {r["symbol"] for r in rows}==set(SYMBOLS) and len(rows)==4
                sources={s:[features[s][u] for u in range(t-2400,t-300,300)] for s in SYMBOLS}
                prediction=propose(sources,{s:tapes[s][t-300]["close"] for s in SYMBOLS})[name]
                assert prediction=={r["symbol"]:r["side"] for r in rows}
                subtotal=[D(0),D(0),D(0)]
                for r in rows:
                    s=r["symbol"]; tape=tapes[s]; side=r["side"]; qty=D(str(UNITS[s]))
                    entry=D(str(tape[t]["open"]));tick=D(products[s]["tick_size"])
                    assert tape[t]["volume"]>0 and entry==D(str(r["entry_price"]))
                    def level(x,up):
                        return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
                    sl=level(entry*(1-side*D(".01")),side<0)
                    tp=level(entry*(1+side*D(".02")),side>0)
                    for u in (t,t+300):
                        b=tape[u]
                        if not b["volume"]:continue
                        op,hi,lo=(D(str(b[k])) for k in ("open","high","low"))
                        adverse,fav=(lo,hi) if side>0 else (hi,lo)
                        if side*(op-sl)<=0: price,et,why=op,u,"gap_stop";break
                        if side*(op-tp)>=0: price,et,why=tp,u,"gap_target";break
                        if side*(adverse-sl)<=0: price,et,why=sl,u+300,"stop";break
                        if side*(fav-tp)>=0: price,et,why=tp,u+300,"target";break
                    else:
                        assert tape[t+600]["volume"]>0
                        price,et,why=D(str(tape[t+600]["open"])),t+600,"deadline"
                    assert (price,et,why)==(D(str(r["exit_price"])),r["exit"],r["reason"])
                    value=qty*(entry+price)
                    for i,x in enumerate((qty*side*(price-entry),value*D(".00059"),value*D(".00030"))):
                        subtotal[i]+=x
                    legs+=1
                pnl=subtotal[0]-subtotal[1]-subtotal[2]
                assert abs(equity-D(str(basket["cash_before"])))<D("1e-8")
                equity+=pnl;peak=max(peak,equity);dd=max(dd,peak-equity)
                winners+=pnl>0
                for i,x in enumerate(subtotal):totals[i]+=x
                previous=max(r["exit"] for r in rows)
                assert basket["exit"]==previous
                baskets+=1
            m=cell["basket_summary"]
            tested=(("gross_usd",totals[0]),("fees_usd",totals[1]),("drag_usd",totals[2]),
                    ("net_usd",totals[0]-totals[1]-totals[2]),
                    ("stress_net_usd",totals[0]-D("1.5")*(totals[1]+totals[2])),("closed_drawdown_usd",dd))
            assert all(abs(D(str(m[k]))-v)<D("1e-8") for k,v in tested)
            assert m["wins"]==winners and m["trades"]==len(cell["baskets"]) and not cell["passes"]
        if label!="september":continue
        for t in range(first,end-600,300):
            if not 0<t%3600<3000:continue
            if any(u not in tapes[s] for s in SYMBOLS for u in range(t-7200,t,300)):continue
            if any(tapes[s][t-300]["volume"]<=0 for s in SYMBOLS):continue
            history={s:[features[s].get(u) for u in range(t-2400,t-300,300)] for s in SYMBOLS}
            if any(None in a for a in history.values()):continue
            closes={s:tapes[s][t-300]["close"] for s in SYMBOLS}
            for name,signal in propose(history,closes).items():
                if signal is None:continue
                # Favorable lower bound. Remove every fee/reserve and ignore the padded buy limit.
                floor=sum(D(str(closes[s]))*D(str(UNITS[s]))/5 for s in SYMBOLS)
                assert floor>D("136.80")*D(".80")
                minimum=floor if minimum is None else min(minimum,floor)
                maximum=floor if maximum is None else max(maximum,floor)
                floor_counts[name]+=1
        for name,cell in result["blocks"][label]["rules"].items():
            assert floor_counts[name]==cell["counters"]["planning_veto"]==cell["counters"]["signals"]
    print(baskets,"settled baskets;",legs,"legs;",dict(floor_counts),"above $109.44 margin cap")
    print("September pre-fee 5x margin bounds:",minimum,maximum)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    p.add_argument("results",type=Path)
    a=p.parse_args()
    check(a.cache,a.results)
