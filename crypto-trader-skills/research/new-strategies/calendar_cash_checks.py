"""Independent price, leverages, collateral limits, sequencing and cash-only audit."""
from collections import Counter, defaultdict
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import median
from math import log
from datetime import datetime, timezone
import json
import gzip

from btc_print_check_replay import leg, match

ROOT=Path(__file__).resolve().parent
S=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def read(path):
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix==".gz" else raw)


def rounded(x,tick,up):
    return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick


def amount(meta,symbol):
    p=meta[symbol]
    return D(p["tick_size"]),3*D(p["contract_value"]),max(D(".001"),D(p["taker_commission_rate"])*D("1.18")+D(".0001"))


def gate(t,series,meta,side,cash,loss):
    prev={s:series[s].get(t-60) for s in S}
    if any(r is None or r[5]<=0 for r in prev.values()):return "inactive_prior","inactive_prior",None
    risk0=D(0);budget=cash*D(".8");fees={};price={};notional={};turnover={}
    for s,r in prev.items():
        tick,qty,fee=amount(meta,s);mid=D(str(r[4]));p=rounded(mid*D("1.00030"),tick,True)+10*tick
        stop=rounded(p*D(".99"),tick,False);target=rounded(p+2*(p-stop),tick,True)
        fees[s]=(p+target)*qty*fee
        planned=(p-stop)*qty+fees[s]+D(".50")
        if planned>10:return "planning_veto","individual_planned_risk",None
        if planned+loss>30:return "planning_veto","individual_remaining_daily_risk",None
        risk0+=planned;price[s]=p;notional[s]=p*qty
        turnover[s]=mid*qty*D(str(r[5]))
    floor=sum(notional.values())/5+sum(fees.values())
    if risk0+loss>30:return "planning_veto","combined_daily_risk",None
    if floor>budget:return "planning_veto","combined_margin_at_5x",float(floor)
    ordered=sorted(S,key=lambda s:(-turnover[s],s))
    levels=min((ls for ls in product((1,2,5),repeat=4) if
        sum(notional[s]/lev+fees[s] for s,lev in zip(ordered,ls))<=budget),key=lambda ls:(sum(ls),ls))
    lev=dict(zip(ordered,levels))
    def reserve(prices):
        planned=margin=D(0)
        for s,p in prices.items():
            tick,qty,fee=amount(meta,s);stop=rounded(p*(1-side*D(".01")),tick,side<0)
            target=rounded(p*(1+side*D(".02")),tick,side>0)
            twice=(p+max(target,stop))*qty;cost=twice*fee
            risk=abs(stop-p)*qty+cost+twice*D(".00030")+D(".50")
            if risk>10:return "leg_adjusted_risk",None
            planned+=risk;margin+=p*qty/lev[s]+cost
        if loss+planned>30:return "combined_adjusted_risk",None
        if margin>budget:return "adjusted_margin",None
        return None,(planned,margin)
    why,vals=reserve(price)
    if why:return "planning_veto",why,None
    if any(t not in series[s] or series[s][t][5]<3 for s in S):return "entry_insufficient","entry_insufficient",None
    why,vals=reserve({s:D(str(series[s][t][1])) for s in S})
    if why:return "reserve_veto",why,None
    return "allowed","passed",vals


def calls(label,raw):
    periods={"sep25":("2025-09-01",15,"250926"),"nov25":("2025-11-01",15,"251226"),
             "nov11_20":("2026-11-11",10,"261225"),"nov22_dec01":("2026-11-22",10,"261225")}
    first,length,expiry=periods[label];start=int(datetime.fromisoformat(first).replace(tzinfo=timezone.utc).timestamp())
    tape={s:{r[0]:r for r in rs} for s,rs in raw.items()};selected=[]
    for hour in range(start,start+length*86400,3600):
        for shift in (300,1200,2100):
            t=hour+shift;sides=[]
            for base in ("BTCUSDT","ETHUSDT"):
                features=[]
                for i in range(13):
                    a=t-12000+900*i;g=[]
                    for symbol in (base+"_"+expiry,base):
                        bars=[tape[symbol].get(u) for u in (a,a+300,a+600)]
                        if any(r is None or r[3]<=0 for r in bars):break
                        g.append(log(bars[2][2]/bars[0][1]))
                    if len(g)<2:break
                    features.append(g[0]-g[1])
                if len(features)<13:break
                value=features[-1]
                if abs(value)<=median(abs(v) for v in features[:-1]):break
                sides.append(1 if value>0 else -1)
            if len(sides)==2 and sides[0]==sides[1]:selected.append((t,sides[0]))
    return selected


def calc(events,series,meta,cap,mode,walking):
    state=Counter();blocking=Counter();floor=[];nets=[];settled={}
    cash=peak=cap;dd=D(0);loss=defaultdict(D);suspended=False
    for t,signal in events:
        sd={"candidate":signal,"reverse":-signal,"long":1}[mode]
        if walking and suspended:state["suspended"]+=1;continue
        result,why,data=gate(t,series,meta,sd,cash if walking else cap,loss[(t+19800)//86400] if walking else D(0))
        if result!="allowed":
            state[result]+=1;blocking[why]+=1
            if why=="combined_margin_at_5x":floor.append(data)
            continue
        ref=[leg(series,meta[s],s,t,sd) for s in S]
        if any(status!="modeled" for status,r in ref):
            state["unknown_exit"]+=1;suspended=True;continue
        rows=[r for _,r in ref]
        values={k:sum(r[k] for r in rows) for k in ("gross","fee","drag","net")}
        values["stress"]=values["gross"]-1.5*(values["fee"]+values["drag"])
        nets.append(values);settled[t]=values;state["settled"]+=1
        if walking:
            cash+=D(str(values["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for r in rows:loss[(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
    summary=totals(nets);summary["counts"]=dict(state)
    if walking:summary.update(terminal_net=None if suspended else float(cash-cap),terminal_drawdown=None if suspended else float(dd),
                             observed_drawdown=float(dd) if nets else None)
    details=dict(vetoes=dict(blocking),five_x_margin_range_usd=[min(floor),max(floor)] if floor else None)
    return summary,settled,details


def totals(nets):
    return dict(n=len(nets),wins=sum(r["net"]>0 for r in nets),
            **{k:sum(r[k] for r in nets) if nets else None for k in ("gross","fee","drag","net","stress")})


def compare(actual,expected):
    for k,v in expected.items():
        if isinstance(v,dict):assert actual[k]==v,(k,actual[k],v)
        else:match(actual[k],v)


def main():
    source=ROOT/"calendar_impulse_inputs.json.gz";base=ROOT/"calendar_impulse_results.json.gz"
    pack=read(source);old=read(base);official=read(ROOT/"calendar_cash_results.json");audit={}
    assert sha256(source.read_bytes()).hexdigest()==official["source_inputs_sha256"]
    assert sha256(base.read_bytes()).hexdigest()==official["source_results_sha256"]
    assert sha256((ROOT/"calendar_cash_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==official["protocol_sha256"]
    for label,group in pack["blocks"].items():
        events=calls(label,group["binance"]);assert events==[(v["t"],v["side"]) for v in old["blocks"][label]["signals"]]
        audit[label]={}
        for venue in ("demo","production"):
            tape={s:{r[0]:r for r in rs} for s,rs in group[venue]["series"].items()}
            products=pack["products"][venue];rep=official["blocks"][label][venue];assert len(events)==rep["offers"]
            targets={};audit[label][venue]={}
            for name,cap in (("standard",D("136.80")),("increased",D("1000"))):
                observed={}
                for model in ("candidate","long","reverse","account"):
                    is_account=model=="account"
                    summary,priced,why=calc(events,tape,products,cap,"candidate" if is_account else model,is_account)
                    compare(summary,rep[name]["account"] if is_account else rep[name]["standalone"][model])
                    observed[model]=priced
                    if model in ("candidate","account"):
                        audit[label][venue][name+"_"+model]=dict(summary,**why)
                targets[name]=observed["candidate"]
                for control in ("long","reverse"):
                    paired=observed["candidate"].keys()&observed[control].keys()
                    compare(dict(n=len(paired),candidate=sum(observed["candidate"][t]["net"] for t in paired) if paired else None,
                        control=sum(observed[control][t]["net"] for t in paired) if paired else None),rep[name]["paired"][control])
            new=[row for t,row in targets["increased"].items() if t not in targets["standard"]]
            increment=totals(new);increment["counts"]=({"settled":len(new)} if new else {})
            compare(increment,rep["newly_priceable"])
    (ROOT/"calendar_cash_checks_results.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf8")
    print("All four windows, both venues, all candidate/control/portfolio totals at both cash levels verified.")


if __name__=="__main__":main()
