"""Score the frozen external-aggression rule with strict Delta minute execution."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from statistics import median

from basket_replay import CASH, DRAG, FEE, PRODUCTS, SYMBOLS, plan, reserve
from crosslead_v2_capture import BLOCKS, CACHE, PROTOCOL, ROOT, freeze_ok, listed
from residual_minute import leg


def predict(series,t):
    features = {}
    for s in SYMBOLS:
        inputs = [series[s].get(k) for k in range(t-2160,t-60,60)]
        if len(inputs)!=35 or any(r is None for r in inputs):
            return None, {}, "incomplete_external"
        blocks=[]
        for i in range(0,len(inputs),5):
            rows=inputs[i:i+5]
            turnover=sum(r[3] for r in rows)
            if turnover<=0:
                return None, {}, "no_external_volume"
            imbalance=2*sum(r[4] for r in rows)/turnover-1
            change=rows[-1][2]/rows[0][1]-1
            blocks.append((imbalance,turnover,change))
        i,q,change=blocks[-1]
        features[s]=dict(imbalance=i,turnover=q,change=change,absorption=(
            abs(i)>=max(.10,median(abs(v[0]) for v in blocks[:-1]))
            and q>=median(v[1] for v in blocks[:-1]) and i*change<=0))
    names={s for s,v in features.items() if v["absorption"]}
    if len(names)<2 or not names.intersection(("BTCUSD","SOLUSD")):
        return None,features,"no_breadth"
    if any(v["imbalance"]==0 for v in features.values()):
        return None,features,"flat_imbalance"
    return {s:(-1 if v["imbalance"]>0 else 1) for s,v in features.items()},features,"signal"


def load(label,manifest):
    names=[p+s for p in ("BIN:","","MARK:") for s in SYMBOLS]
    tapes={name:{} for name in names}
    for receipt in manifest[label]:
        buf=(CACHE/receipt["file"]).read_bytes()
        if sha256(buf).hexdigest()!=receipt["sha256"]:
            raise ValueError("Archive changed")
        data=json.loads(gzip.decompress(buf))
        if set(data)!=set(names):
            raise ValueError("Market universe differs")
        for name,rows in data.items():
            if len(rows)!=receipt["rows"][name]:
                raise ValueError("Series count differs")
            for r in rows:
                t=r[0]
                if t in tapes[name] or not receipt["start"]<=t<receipt["end"]:
                    raise ValueError("Nonunique input clock")
                tapes[name][t]=r if name.startswith("BIN:") else dict(
                    zip(("time","open","high","low","close","volume"),r))
    return tapes


def endpoints(tapes,products,t,sides):
    gross=turnover=0
    for s in SYMBOLS:
        a,b=[tapes["MARK:"+s].get(k) for k in (t,t+600)]
        if a is None or b is None: return None
        units=3*float(products[s]["contract_value"])
        gross+=sides[s]*(b["open"]-a["open"])*units
        turnover+=(a["open"]+b["open"])*units
    return gross-turnover*float(FEE+DRAG)


def outcomes(tapes,products,t,sides,mark_trigger):
    legs={s:leg(t,tapes[s],tapes["MARK:"+s],sides[s],products[s],mark_trigger) for s in SYMBOLS}
    if any(v["status"]!="modeled" for v in legs.values()):
        return dict(legs=legs,net=None,stress=None)
    gross=sum(v["gross"] for v in legs.values())
    fee=sum(v["fee"] for v in legs.values());drag=sum(v["drag"] for v in legs.values())
    return dict(legs=legs,gross=gross,fee=fee,drag=drag,net=gross-fee-drag,stress=gross-1.5*(fee+drag))


def score(label,manifest):
    tapes=load(label,manifest)
    start,end=BLOCKS[label]
    products=json.loads(PRODUCTS.read_bytes())["products"]
    cash=CASH; loss=defaultdict(D); unknown=False
    counts=Counter(); events=[]
    for t in range(start,end-600,60):
        if t%3600 not in (300,1200,2100): continue
        counts["scheduled"]+=1
        sides,features,why=predict({s:tapes["BIN:"+s] for s in SYMBOLS},t)
        counts[why]+=1
        if sides is None: continue
        alt={"candidate":sides,"reverse":{s:-v for s,v in sides.items()},"always_long":dict.fromkeys(SYMBOLS,1)}
        row=dict(t=t,utc_date=listed(t),sides=sides,features=features,
                 marks={k:endpoints(tapes,products,t,ds) for k,ds in alt.items()})
        events.append(row)
        history={s:[tapes[s].get(t-60)] for s in SYMBOLS}
        if unknown:
            row["status"]="suspended_after_unknown"
        elif any(v[0] is None or v[0]["volume"]<=0 for v in history.values()):
            row["status"]="missing_prior_trade"
        else:
            day=listed(t+19800)
            proposed=plan(history,sides,t,products,cash,loss[day])
            if proposed is None:
                row["status"]="planning_veto"
            elif any(t not in tapes[s] or tapes[s][t]["volume"]<=0 for s in SYMBOLS):
                row["status"]="unobserved_entry"
            else:
                px={s:D(str(tapes[s][t]["open"])) for s in SYMBOLS}
                check=reserve(proposed[0],px,sides,products,cash,loss[day])
                if check is None:
                    row["status"]="opening_reserve_veto"
                else:
                    row["reserve"]=check
                    candidate=outcomes(tapes,products,t,sides,True)
                    row["candidate"]=candidate
                    row["trade_trigger_sensitivity"]=outcomes(tapes,products,t,sides,False)
                    row["controls"]={k:outcomes(tapes,products,t,ds,True) for k,ds in alt.items() if k!="candidate"}
                    if candidate["net"] is None:
                        row["status"]="unresolved_exit"; unknown=True
                    else:
                        row["status"]="settled";cash+=D(str(candidate["net"]))
                        for v in candidate["legs"].values():
                            loss[listed(v["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(v["net"])))
        counts[row["status"]]+=1
    settled=[r for r in events if r["status"]=="settled"]
    primary={k:sum(r["candidate"][k] for r in settled) if settled else None for k in ("gross","fee","drag","net","stress")}
    primary.update(wins=sum(r["candidate"]["net"]>0 for r in settled),settled=len(settled),
                   trading_dates=len({r["utc_date"] for r in settled}),full_pnl_known=not unknown)
    common=[r for r in events if all(a is not None for a in r["marks"].values())]
    matched={k:dict(observations=len(common),wins=sum(r["marks"][k]>0 for r in common),
                    net=sum(r["marks"][k] for r in common) if common else None) for k in ("candidate","reverse","always_long")}
    pairs={}
    for k in ("reverse","always_long"):
        paired=[r for r in settled if r["controls"][k]["net"] is not None]
        pairs[k]=dict(n=len(paired),candidate_net=sum(r["candidate"]["net"] for r in paired) if paired else None,
                      control_net=sum(r["controls"][k]["net"] for r in paired) if paired else None)
    return dict(counts=counts,known_settled=primary,paired_settled_controls=pairs,all_signal_mark_endpoints=matched,events=events)


def main():
    freeze_ok()
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    out=dict(protocol_sha256=PROTOCOL,blocks={label:score(label,manifest) for label in BLOCKS},orders=0)
    (ROOT/"crosslead_v2_results.json").write_text(json.dumps(out,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
    for k,v in out["blocks"].items():
        print(k,v["counts"],v["known_settled"],v["all_signal_mark_endpoints"])


if __name__=="__main__":
    main()
