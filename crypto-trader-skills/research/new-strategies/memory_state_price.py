"""Price only pre-enrolled in-band comparisons and the separate causal four-coin policy."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
from memory_state import ASSETS,ROOT,STUDY,read,seal
from openlot_802_transfer import evaluate
from rolloff import archives
from runner_tranche import fixed_account_summary


def pair_arms(long,short,units):
    returns=[]
    for part in (long,short):
        a,b=part;notional=units*(a+b)
        returns.append((units*(b-a),notional*D(".00059"),notional*D(".0003")))
    g1,f1,d1=returns[0];g2,f2,d2=returns[1];fee=f1+f2;drag=d1+d2
    out={}
    for arm,g in (("candidate",g1-g2),("reversed",-g1+g2),("long",g1+g2),("short",-g1-g2)):
        out[arm]={k:float(v) for k,v in dict(gross=g,fee=fee,drag=drag,net=g-fee-drag,stress=g-D("1.5")*(fee+drag)).items()}
    spread=10000*((long[1]-long[0])/long[0]-(short[1]-short[0])/short[0])
    return out,float(spread)


def run():
    src=read(STUDY)
    if not src["passes"]:raise ValueError("Pre-registered source coverage gate failed")
    inputs=ROOT/"openlot_census_prices.json.gz";mkt=read(inputs)
    tapes,cohort_hashes=archives("november","seasonal_room_production.json.gz")
    metadata=read(ROOT/"openlot_802_market.json.gz")["products"]
    output={}
    for s in ASSETS:
        group=src["assets"][s];peer={q["t"]:q["peer"] for q in group["clocks"]}
        tables={}
        for venue in ("demo","production"):
            tape=mkt["prices"][venue][s];qty=3*D(mkt["products"][venue][s]["contract_value"])
            rows=[]
            for x,y,gap in group["pairs"]:
                parts=[[tape.get(str(k)),tape.get(str(k+600))] for k in (x,y)]
                record=dict(long=x,short=y,peers=peer[x] and peer[y],same_day=x//86400==y//86400,
                            status="missing",present=[[bool(r and r[0]>0 and r[1]>=3) for r in leg] for leg in parts])
                if all(all(p) for p in record["present"]):
                    values=[[D(str(r[0])) for r in leg] for leg in parts]
                    arms,spread=pair_arms(*values,qty)
                    record.update(status="priced",arms=arms,spread_bps=spread)
                rows.append(record)
            tables[venue]=rows
        output[s]=tables
    btc=src["assets"]["BTCUSD"]["clocks"]
    coins=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
    offers=[dict(t=z["t"],sides=dict.fromkeys(coins,z["sign"])) for z in btc]
    models={venue:{arm:fixed_account_summary(evaluate(offers,metadata[venue],tapes,venue,arm)) for arm in
            ("candidate","reversed","all_long")} for venue in ("demo","production")}
    result=dict(source_sha256=sha256(STUDY.read_bytes()).hexdigest(),endpoint_pack_sha256=sha256(inputs.read_bytes()).hexdigest(),
        cohort_archives=cohort_hashes,pairs=output,cohort=models,orders=0,actual_account_pnl=None)
    seal(ROOT/"memory_state_results.json.gz",result)
    for symbol,series in output.items():
        for venue,rs in series.items():
            priced=[q for q in rs if q["status"]=="priced"]
            print(symbol,venue,len(priced),"of",len(rs),[(a,round(sum(r["arms"][a]["net"] for r in priced),4))
                  for a in ("candidate","reversed","long","short")])
    for v,arms in models.items():
        print(v,[(arm,m["standalone"]["closed"],m["standalone"]["wins"],m["standalone"]["totals"]["net"],m["account"]["terminal_net"]) for arm,m in arms.items()])


if __name__=="__main__":run()
