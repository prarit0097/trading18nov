"""Chronological account replay, with separately identified standalone sensitivities."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from account_edge_signal import COINS,ROOT,PROTOCOL,remaining,sealed,signal
from basket_replay import CASH,PRODUCTS,plan,reserve
from crosslead_v2 import endpoints,load,outcomes
from crosslead_v2_capture import BLOCKS,listed
from family_transfer import merged


def units_of(products):
    return {s:3*D(products[s]["contract_value"]) for s in COINS}


def alternatives(ds):
    return dict(candidate=ds,long=dict.fromkeys(COINS,1),mirror={s:-d for s,d in ds.items()})


def modeled(tapes,products,t,directions):
    result=outcomes(tapes,products,t,directions,True)
    for s,leg in result["legs"].items():
        if leg["status"]!="modeled":continue
        if tapes[s][leg["exit_evidence_clock"]]["volume"]<3:
            result["legs"][s]=dict(status="less_than_three_exit_minute_contracts",clock=leg["exit_evidence_clock"])
    if any(v["status"]!="modeled" for v in result["legs"].values()):
        result={k:v for k,v in result.items() if k not in ("gross","fee","drag")}
        result.update(net=None,stress=None)
    return result


def trial(tapes,products,t,ds,features,cash,dayloss):
    history={s:[tapes[s].get(t-60)] for s in COINS}
    if any(not v[0] or v[0]["volume"]<=0 for v in history.values()):return dict(status="inactive_planning_minute")
    budget=plan(history,ds,t,products,cash,dayloss)
    if budget is None:return dict(status="planning_veto")
    if any(not tapes[s].get(t) or tapes[s][t]["volume"]<3 for s in COINS):
        return dict(status="insufficient_entry_minute")
    px={s:D(str(tapes[s][t]["open"])) for s in COINS}
    margin=reserve(budget[0],px,ds,products,cash,dayloss)
    if margin is None:return dict(status="opening_reserve_veto")
    ok,edge=remaining({s:D(v) for s,v in features["anchors"].items()},px,ds,units_of(products))
    ensemble={k:modeled(tapes,products,t,v) for k,v in alternatives(ds).items()}
    status="entry_price_erased_edge" if not ok else ("modeled" if ensemble["candidate"]["net"] is not None else "unresolved_exit")
    return dict(status=status,prices={s:str(v) for s,v in px.items()},available_edge=edge,reserve=margin,models=ensemble)


def summarize(events,mode):
    groups=Counter(); agg={}; matches={}
    for e in events:groups[e[mode]["status"]]+=1
    active=[r for r in events if r[mode]["status"]=="modeled"]
    for v in ("gross","fee","drag","net","stress"):
        agg[v]=sum(r[mode]["models"]["candidate"][v] for r in active) if active else None
    agg["wins"]=sum(r[mode]["models"]["candidate"]["net"]>0 for r in active)
    agg["priced"]=len(active)
    for side in ("long","mirror"):
        matched=[r[mode]["models"] for r in active if r[mode]["models"][side]["net"] is not None]
        matches[side]=dict(n=len(matched),candidate=sum(v["candidate"]["net"] for v in matched) if matched else None,
                           control=sum(v[side]["net"] for v in matched) if matched else None)
    raw=[r[mode]["models"]["candidate"]["net"] for r in events if r[mode]["status"]=="entry_price_erased_edge"]
    return dict(counts=groups,priced=agg,paired=matches,veto_without_repricing=dict(opportunities=len(raw),
                known=sum(x is not None for x in raw),net=sum(x for x in raw if x is not None) if any(x is not None for x in raw) else None))


def history(label):
    a,b=BLOCKS[label]; tapes=merged(label); products=json.loads(PRODUCTS.read_bytes())["products"]
    features=Counter(); events=[];cash=CASH;loss=defaultdict(D);unknown=False
    for t in range(a,b-600,300):
        if t%3600 not in (300,1200,2100):continue
        why,sides,info=signal(tapes,t,units_of(products))
        features["clocks"]+=1;features[why]+=1
        if not sides:continue
        stand=trial(tapes,products,t,sides,info,CASH,D(0))
        if unknown:acct=dict(status="suspended_after_unknown_exit")
        else:
            day=listed(t+19800)
            acct=stand if cash==CASH and not loss[day] else trial(tapes,products,t,sides,info,cash,loss[day])
            if acct["status"]=="unresolved_exit":unknown=True
            if acct["status"]=="modeled":
                candidate=acct["models"]["candidate"];cash+=D(str(candidate["net"]))
                for v in candidate["legs"].values():
                    loss[listed(v["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(v["net"])))
        marks={k:endpoints(tapes,products,t,ds) for k,ds in alternatives(sides).items()}
        events.append(dict(t=t,sides=sides,features=info,standalone=stand,account=acct,mark_endpoints=marks))
    me={}
    for k in ("candidate","long","mirror"):
        v=[e["mark_endpoints"][k] for e in events if e["mark_endpoints"][k] is not None]
        me[k]=dict(n=len(v),wins=sum(x>0 for x in v),net=sum(v) if v else None)
    return dict(feature_counts=features,account=summarize(events,"account"),standalone=summarize(events,"standalone"),
                account_known=not unknown,mark_endpoints=me,events=events)


if __name__=="__main__":
    sealed()
    results={label:history(label) for label in ("nov11_20","nov22_dec01")}
    out=ROOT/"account_edge_history.json"
    out.write_text(json.dumps(dict(protocol=PROTOCOL,blocks=results,orders=0),allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    for k,v in results.items():print(k,v["feature_counts"],v["account"],v["standalone"],v["mark_endpoints"])
