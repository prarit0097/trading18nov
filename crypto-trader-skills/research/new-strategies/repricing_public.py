"""Compare original price targets with fractionally reanchored forecasts on public prices."""
from collections import Counter
from copy import deepcopy
from decimal import Decimal as D
from hashlib import sha256
from statistics import median
import gzip
import json

from account_edge_replay import alternatives,modeled,units_of
from basket_replay import PRODUCTS
from crosslead_v2 import endpoints
from repricing_public_capture import COINS,PACK,REG,ROOT
from repricing_transfer import admission,state
from residual_newdays import DEFAULT
from round7_replay import deserialize,index

FIELDS=("time","open","high","low","close","volume")
ARMS=("baseline","literal","fractional")


def history_at(t,bars):
    hist={}
    for s in COINS:
        intervals=[]
        for k in range(t-3900,t,300):
            minute=[bars[s].get(u) for u in range(k,k+300,60)]
            if any(r is None for r in minute): return None
            intervals.append(dict(time=k,close=minute[-1]["close"],volume=sum(r["volume"] for r in minute)))
        hist[s]=intervals
    return hist if all(hist[s][-1]["volume"]>0 for s in COINS) else None


def performance(rows,group):
    known=[row for row in rows if row["models"] and row["models"]["candidate"]["net"] is not None]
    candidate=[r["models"]["candidate"] for r in known]
    measures={k:sum(v[k] for v in candidate) if candidate else None for k in ("gross","fee","drag","net","stress")}
    measures.update(n=len(rows),priced=len(known),wins=sum(v["net"]>0 for v in candidate))
    marks=[row["mark"]["candidate"] for row in rows if row["mark"]["candidate"] is not None]
    measures["mark"]={"priced":len(marks),"wins":sum(x>0 for x in marks),"net":sum(marks) if marks else None}
    measures["paired"]={}
    for side in ("long","mirror"):
        paired=[r["models"] for r in known if r["models"][side]["net"] is not None]
        measures["paired"][side]={k:dict(wins=sum(r[k]["net"]>0 for r in paired),
                                     net=sum(r[k]["net"] for r in paired) if paired else None) for k in ("candidate",side)}
        measures["paired"][side]["n"]=len(paired)
    return measures


def compare(source,source_prices,tape,products):
    accounts={arm:state() for arm in ARMS}; rows=[]
    units=units_of(products)
    for original in source["events"]:
        t=original["t"]; directions=original["sides"]; history=history_at(t,tape)
        anchors={s:str(source_prices[s][t-300]["close"]) for s in COINS}
        prior={s:str(history[s][-1]["close"]) for s in COINS} if history else None
        px={s:D(str(tape[s][t]["open"])) for s in COINS} if all(t in tape[s] and tape[s][t]["volume"]>=3 for s in COINS) else None
        literal={s:D(original["target"][s]) for s in COINS}
        fractional={s:literal[s]*D(prior[s])/D(anchors[s]) for s in COINS} if prior else None
        groups={}; margins={}
        for method,targets in (("literal",literal),("fractional",fractional)):
            if not px or not targets:
                groups[method]="unavailable";margins[method]=None
            else:
                expected=sum(units[s]*directions[s]*(targets[s]-px[s]) for s in COINS)
                hurdle=D(".00267")*sum(units[s]*px[s] for s in COINS)
                margins[method]=str(expected-hurdle)
                groups[method]="retained" if expected>hurdle else "rejected"
        choices=alternatives(directions)
        outcomes={k:modeled(tape,products,t,ds) for k,ds in choices.items()} if px else None
        candidate=outcomes["candidate"] if outcomes else None
        def run(st,arm):
            group=groups.get(arm,"retained")
            if st["suspended"]: return "suspended_after_unknown"
            if not history: return "missing_history"
            if arm!="baseline" and group=="unavailable" and px is not None: return "missing_target"
            return admission(st,t,history,px,directions,products,group,candidate,arm!="baseline")
        statuses={k:run(st,k) for k,st in accounts.items()}
        standalone={k:run(state(),k) for k in ARMS}
        rows.append(dict(t=t,partition=original["partition"],side=directions,source_anchor=anchors,
                         production_anchor=prior,production_entry={s:str(v) for s,v in px.items()} if px else None,
                         original_group=original["group"],group=groups,excess=margins,models=outcomes,
                         mark={k:endpoints(tape,products,t,ds) for k,ds in choices.items()},account=statuses,standalone=standalone))
    stats={}
    for period,subset in (("all",rows),("first",[r for r in rows if r["partition"]=="first"]),
                          ("second",[r for r in rows if r["partition"]=="second"])):
        stats[period]={}
        for arm in ("literal","fractional"):
            stats[period][arm]={g:performance([r for r in subset if r["group"][arm]==g],g) for g in ("retained","rejected","unavailable")}
        by_consensus={}
        for r in subset:
            a,b=r["group"].values()
            label="missing" if "unavailable" in (a,b) else "both_"+a if a==b else "disagree"
            by_consensus.setdefault(label,[]).append(r)
        stats[period]["consensus"]={k:performance(v,k) for k,v in by_consensus.items()}
        stats[period]["account"]={k:performance([r for r in subset if r["account"][k]=="modeled"],k) for k in ARMS}
        stats[period]["standalone"]={k:performance([r for r in subset if r["standalone"][k]=="modeled"],k) for k in ARMS}
    full={}
    for k,st in accounts.items():
        known=stats["all"]["account"][k]
        full[k]=dict(counts=Counter(r["account"][k] for r in rows),known=known,
                     full_account_net=None if st["suspended"] else float(st["cash"]-D("136.80")),
                     settled_drawdown=float(st["known_drawdown"]) if known["priced"] else None)
    basis={}
    for s in COINS:
        observed=[10000*(D(r["production_anchor"][s])/D(r["source_anchor"][s])-1) for r in rows if r["production_anchor"]]
        basis[s]=dict(n=len(observed),minimum_bp=float(min(observed)),maximum_bp=float(max(observed)),
                      median_absolute_bp=float(median(map(abs,observed)))) if observed else {"n":0}
    return dict(summary=stats,accounts=full,basis=basis,events=rows)


def main():
    raw=PACK.read_bytes();captured=json.loads(gzip.decompress(raw))
    source=(ROOT/"repricing_transfer_results.json").read_bytes()
    assert sha256(source).hexdigest()==captured["source_sha256"] and REG==captured["reg"]
    assert sha256((ROOT/"repricing_public_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==REG
    assert sha256((ROOT/"repricing_public_tick_note.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()=="5ad0ba18aefb342368fb363695ef2353bc0df59dc1bd1de93113ddb271671a38"
    tape={s:{} for s in (*COINS,*("MARK:"+k for k in COINS))}
    for r in captured["responses"]:
        stream=tape[r["s"]]
        for record in r["rows"]:
            assert record[0] not in stream
            stream[record[0]]=dict(zip(FIELDS,record))
    source_prices=index(deserialize(DEFAULT)["march"])
    products=json.loads(PRODUCTS.read_bytes())["products"]
    updated=deepcopy(products)
    for s in COINS:
        assert D(captured["specs"][s]["contract_value"])==D(products[s]["contract_value"])
        updated[s]["tick_size"]=captured["specs"][s]["tick_size"]
    inputs=json.loads(source)
    base=compare(inputs,source_prices,tape,products)
    alt=compare(inputs,source_prices,tape,updated)
    old={r["t"]:r for r in inputs["events"]}
    fixed_labels={}
    for k in ("retained","rejected","entry_unavailable"):
        group=[r for r in base["events"] if r["original_group"]==k]
        paired=[r for r in group if (old[r["t"]]["models"] or {}).get("candidate",{}).get("net") is not None]
        fixed_labels[k]={"public":performance(group,k),"both_venues_priced":performance(paired,k)}
    outcome=dict(source_sha256=captured["source_sha256"],public_capture_sha256=sha256(raw).hexdigest(),
                 primary=base,current_tick_sensitivity=dict(accounts=alt["accounts"],summary=alt["summary"]),
                 original_testnet_label_diagnostic=fixed_labels,orders=0)
    (ROOT/"repricing_public_results.json.gz").write_bytes(gzip.compress(json.dumps(outcome,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    print({k:(v["known"]["wins"],v["known"]["priced"],v["full_account_net"],v["counts"]) for k,v in base["accounts"].items()})
    print({arm:{g:(s["wins"],s["priced"],s["net"]) for g,s in base["summary"]["all"][arm].items()} for arm in ("literal","fractional","consensus")})


if __name__=="__main__": main()
