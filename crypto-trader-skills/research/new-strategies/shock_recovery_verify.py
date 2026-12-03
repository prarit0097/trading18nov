"""Independently reconstruct shock chronology and costed outcomes from saved rows."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
from hashlib import sha256
from itertools import product
import gzip
import json

from alt_public_verify import expected_leg, near, mark_levels

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def dec(x):return D(str(x))


def independently_classify(t,tapes):
    shock=[];sides={}
    for s in COINS:
        series=tapes["MARK:"+s]
        old=[series.get(t-i*60) for i in range(21,6,-1)]
        fresh=[series.get(t-i*60) for i in range(6,1,-1)]
        if any(q is None for q in old+fresh):return "missing_input",None
        assert old[-1][0]+60==fresh[0][0] and fresh[-1][0]+60==t-60
        a,b=dec(old[0][1]),dec(old[-1][4]);shock.append((b-a)/a)
        bottom=min(dec(q[3]) for q in fresh);top=max(dec(q[2]) for q in fresh)
        if bottom==top:return "flat_range",None
        sides[s]=dec(fresh[-1][4])-(bottom+top)/2
    if sum(v>0 for v in sides.values())!=2 or sum(v<0 for v in sides.values())!=2:return "unbalanced",None
    magnitudes=sorted(abs(q) for q in shock)
    gated=(all(v>0 for v in shock) or all(v<0 for v in shock)) and magnitudes[1]+magnitudes[2]>D(".00356")
    return ("candidate" if gated else "no_shock"),{s:(1 if v>0 else -1) for s,v in sides.items()}


def fixed_return(t,series,directions,products):
    result=D(0)
    for s,sign in directions.items():
        a,b=(series["MARK:"+s].get(k) for k in (t,t+600))
        if a is None or b is None:return None
        p,x=dec(a[1]),dec(b[1])
        result+=3*dec(products[s]["contract_value"])*(sign*(x-p)-D(".00089")*(p+x))
    return result


def verify():
    buf=(ROOT/"shock_recovery_inputs.json.gz").read_bytes();study=json.loads(gzip.decompress(buf))
    out=json.loads((ROOT/"shock_recovery_results.json").read_bytes())
    assert sha256(buf).hexdigest()==out["sha256"]
    report=Counter()
    for label,block in study["periods"].items():
        got=out["blocks"][label];demo={s:{q[0]:q for q in rr} for s,rr in block["demo"].items()}
        prod=defaultdict(dict)
        for rec in block["production"]:
            assert rec["url"].startswith("https://api.india.delta.exchange/v2/history/candles?")
            for q in rec["rows"]:
                if q[0] in prod[rec["symbol"]]:assert prod[rec["symbol"]][q[0]]==q
                prod[rec["symbol"]][q[0]]=q
        reasons=Counter();events=[];nonshocks=[]
        for t in block["schedule"]:
            assert t%3600 in (300,1200,2100);status,signs=independently_classify(t,demo)
            reasons[status]+=1;report["clocks"]+=1
            if status=="candidate":events.append((t,signs))
            elif status=="no_shock":nonshocks.append(fixed_return(t,demo,signs,study["demo_products"]))
        assert reasons==got["reasons"] and len(block["schedule"])==len(set(block["schedule"]))==720
        obs=[x for x in nonshocks if x is not None]
        assert len(obs)==got["no_shock_testnet_marks"]["n"];near(sum(obs),got["no_shock_testnet_marks"]["net"])
        for venue,tape in (("demo",demo),("production",prod)):
            p=study[venue+"_products"];result=got[venue];cash=peak=D("136.80");dd=D(0);daily=defaultdict(D);suspended=False
            assert len(events)==len(result["events"])
            for (t,sides),ev in zip(events,result["events"]):
                assert t==ev["t"] and sides==ev["sides"];day=(t+19800)//86400
                for k,ds in (("candidate",sides),("long",dict.fromkeys(COINS,1)),("mirror",{s:-d for s,d in sides.items()})):
                    net=fixed_return(t,tape,ds,p);near(net,ev["marks"][k])
                for mode in ("standalone","account"):
                    trial=ev[mode];st=trial["status"]
                    if mode=="account" and suspended:assert st=="suspended";continue
                    if any(tape[s].get(t-60,[0]*6)[5]<=0 for s in COINS):assert st=="inactive_prior";continue
                    if st=="planning_veto":continue
                    if any(tape[s].get(t,[0]*6)[5]<3 for s in COINS):assert st=="entry_insufficient";continue
                    if st=="reserve_veto":continue
                    reserve=trial["reserve"];initial=D("136.80") if mode=="standalone" else cash
                    risk=comm=D(0);exposures=[]
                    for s in COINS:
                        start=dec(tape[s][t][1]);tick=dec(p[s]["tick_size"]);size=3*dec(p[s]["contract_value"])
                        stop,take=mark_levels(start,tick,sides[s]);turn=(start+max(stop,take))*size
                        fees=turn*max(D(".001"),dec(p[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
                        leg=abs(start-stop)*size+fees+turn*D(".0003")+D(".50")
                        assert leg<=10;risk+=leg;comm+=fees;exposures.append(start*size)
                    near(risk,reserve["planned_loss"])
                    assert risk+(daily[day] if mode=="account" else 0)<=30 and dec(reserve["margin"])<=initial*D(".8")
                    assert any(abs(sum(x/l for x,l in zip(exposures,levels))+comm-dec(reserve["margin"]))<D("1e-8") for levels in product((1,2,5),repeat=4))
                    for k,ds in (("candidate",sides),("long",dict.fromkeys(COINS,1)),("mirror",{s:-d for s,d in sides.items()})):
                        m=trial["models"][k];gross=fee=drag=D(0);prices=True;loss=defaultdict(D)
                        for s in COINS:
                            leg=expected_leg(t,tape,p,s,ds[s]);report["leg_decisions"]+=1
                            if leg is None:prices=False;continue
                            ref=m["legs"].get(s)
                            if ref and ref.get("status")=="modeled":
                                for key in ("gross","fee","drag"):near(leg[key],ref[key])
                                assert ref["exit_evidence_clock"]==leg["end"]
                            g,f,x=(leg[key] for key in ("gross","fee","drag"))
                            gross+=g;fee+=f;drag+=x;loss[(leg["end"]+19800)//86400]+=max(D(0),-g+f+x)
                        if prices:
                            near(gross-fee-drag,m["net"]);near(gross-D("1.5")*(fee+drag),m["stress"])
                        else:assert m["net"] is None
                        if k=="candidate":
                            assert st==("settled" if prices else "unknown_exit")
                            if mode=="account":
                                if not prices:suspended=True
                                else:
                                    cash+=gross-fee-drag;peak=max(peak,cash);dd=max(dd,peak-cash)
                                    for idx,used in loss.items():daily[idx]+=used
            if suspended:assert result["account"]["terminal_net"] is None and result["account"]["terminal_dd"] is None
            else:near(cash-D("136.80"),result["account"]["terminal_net"]);near(dd,result["account"]["terminal_dd"])
            if result["account"]["n"]:near(dd,result["account"]["observed_dd"])
            closed=[r["standalone"]["models"]["candidate"] for r in result["events"] if r["standalone"]["status"]=="settled"]
            assert sum(v["net"]>0 for v in closed)==result["standalone"]["wins"]
            near(sum(v["net"] for v in closed),result["standalone"]["totals"]["net"])
    print(report)


if __name__=="__main__":verify()
