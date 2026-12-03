"""Rebuild reference-premium shocks and leg outcomes from the portable input archive."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from datetime import datetime,timezone,timedelta
from itertools import product
from math import log
from statistics import median
import gzip
import json

from alt_public_verify import expected_leg,mark_levels,near
from calendar_impulse_capture import BLOCKS,DIR,NAMES,PACK,PROTO,S,digest,freeze
from calendar_impulse import RESULT


def signal(t,rows,suffix):
    # Use successive basis ratios independently from the scorer's difference of log returns.
    features={}
    end=t-300
    for s in ("BTCUSDT","ETHUSDT"):
        changes=[]
        for j in range(13):
            begin=end-(13-j)*900
            data=[[rows[k].get(begin+i*300) for i in range(3)] for k in (s+"_"+suffix,s)]
            if any(r is None for triple in data for r in triple):return "missing_input",None
            if any(r[3]<=0 for triple in data for r in triple):return "inactive_input",None
            f,p=data
            changes.append(log((f[2][2]/p[2][2])/(f[0][1]/p[0][1])))
        features[s]=(changes[-1],median([abs(v) for v in changes[:-1]]))
    (a,m),(b,n)=features.values()
    if a*b<=0:return "nonconcordant",None
    if min(abs(a)-m,abs(b)-n)<=0:return "below_median",None
    return "signal",1 if a>0 else -1


def verify_state(t,state,sign,series,meta,cash,daily,coverage):
    reason=state["status"]
    if any(series[s].get(t-60,[0]*6)[5]<=0 for s in S):
        assert reason=="inactive_prior";return
    if reason=="planning_veto":
        return
    if any(series[s].get(t,[0]*6)[5]<3 for s in S):
        assert reason=="entry_insufficient";return
    if reason=="reserve_veto":return
    assert reason in ("settled","unknown_exit")
    model=state["model"]
    risk=fees=D(0);notionals=[];data=[]
    for s in S:
        qty=3*D(meta[s]["contract_value"]);p=D(str(series[s][t][1]))
        sl,tp=mark_levels(p,D(meta[s]["tick_size"]),sign)
        basis=(p+max(sl,tp))*qty
        fee=basis*max(D(".001"),D(meta[s]["taker_commission_rate"])*D("1.18")+D(".0001"))
        rr=abs(p-sl)*qty+fee+basis*D(".0003")+D(".50")
        assert rr<=10
        risk+=rr;fees+=fee;notionals.append(p*qty)
        expected=expected_leg(t,series,meta,s,sign)
        actual=model["legs"][s];data.append(expected)
        coverage["leg_reconstructions"]+=1
        if expected is None:assert actual["status"]!="modeled";continue
        assert expected["end"]==actual["exit_evidence_clock"] and expected["reason"]==actual["reason"]
        for k in ("gross","fee","drag"):near(expected[k],actual[k])
        near(expected["gross"]-expected["fee"]-expected["drag"],actual["net"])
    near(state["reserve"]["planned_loss"],risk)
    assert risk+daily<=30
    margin=D(str(state["reserve"]["margin"]))
    assert margin<=cash*D(".8") and any(abs(sum(p/k for p,k in zip(notionals,lev))+fees-margin)<D(".0000001")
        for lev in product((1,2,5),repeat=4))
    if any(v is None for v in data):
        assert reason=="unknown_exit" and model["net"] is None
        return
    g=sum(v["gross"] for v in data);f=sum(v["fee"]+v["drag"] for v in data)
    assert reason=="settled"
    near(g-f,model["net"]);near(g-D("1.5")*f,model["stress"])
    return g-f,[(v["end"],max(D(0),v["fee"]+v["drag"]-v["gross"])) for v in data]


def check(check_cache=False):
    freeze();raw=PACK.read_bytes()
    pack=json.loads(gzip.decompress(raw));out=json.loads(gzip.decompress(RESULT.read_bytes()))
    assert out["input_sha256"]==digest(raw) and out["protocol"]==pack["protocol"]==PROTO
    coverage=Counter()
    for label,(first,days,suffix) in BLOCKS.items():
        b=pack["blocks"][label];score=out["blocks"][label]
        external={s:{v[0]:v for v in a} for s,a in b["binance"].items()}
        receipts=b["binance_receipts"]
        assert len(receipts)==4*(days+1)
        assert len({r["url"] for r in receipts})==len(receipts)
        for r in receipts:
            assert len(r["sha256"])==64 and r["symbol"] in external and r["url"].startswith("https://data.binance.vision/data/futures/um/daily/klines/")
            if check_cache:assert digest((DIR/r["url"].split("/")[-1]).read_bytes())==r["sha256"]
        coverage["signal_archive_days"]+=len(receipts)
        lo=datetime.fromisoformat(first).replace(tzinfo=timezone.utc)
        times=[int((lo+timedelta(days=d,hours=h,minutes=m)).timestamp()) for d in range(days) for h in range(24) for m in (5,20,35)]
        found=[];statuses=Counter()
        for t in times:
            what,side=signal(t,external,suffix);statuses[what]+=1
            if side:found.append((t,side))
        assert statuses==score["counts"] and found==[(r["t"],r["side"]) for r in score["signals"]]
        coverage["clock_reconstructions"]+=len(times);coverage["signals"]+=len(found)
        for v in ("demo","production"):
            meta=pack["products"][v];markets={s:{r[0]:r for r in b[v]["series"].get(s,[])} for s in NAMES}
            result=score[v];events=result["events"]
            assert [(r["t"],r["direction"]) for r in events]==found
            runs={k:[] for k in ("candidate","reverse","long")};paired=defaultdict(list);realised=[];markouts=defaultdict(list)
            cash=peak=D("136.80");dd=D(0);daily=defaultdict(D);suspended=False
            for e in events:
                t,side=e["t"],e["direction"];d=(t+19800)//86400;exposures={"candidate":side,"reverse":-side,"long":1}
                for k,sign in exposures.items():
                    state=e["standalone"][k];trial=verify_state(t,state,sign,markets,meta,D("136.80"),D(0),coverage)
                    if trial is not None:
                        runs[k].append(trial[0])
                        if k!="candidate" and e["standalone"]["candidate"]["status"]=="settled":paired[k].append((runs["candidate"][-1],trial[0]))
                    val=D(0)
                    for s in S:
                        u=markets["MARK:"+s].get(t);z=markets["MARK:"+s].get(t+600)
                        if not u or not z:val=None;break
                        a,bp=D(str(u[1])),D(str(z[1]))
                        val+=3*D(meta[s]["contract_value"])*(sign*(bp-a)-D(".00089")*(bp+a))
                    if val is None:assert e["marks"][k] is None
                    else:near(val,e["marks"][k]);markouts[k].append(val)
                if v=="production" and first.startswith("2025"):
                    notional=sum(3*D(meta[s]["contract_value"])*D(str(markets[s][t-60][4])) for s in S)
                    assert notional/5>D("136.80")*D(".8")
                    coverage["2025_exceeds_margin_at_5x"]+=1
                state=e["account"]
                if suspended:
                    assert state["status"]=="suspended";continue
                trial=verify_state(t,state,side,markets,meta,cash,daily[d],coverage)
                if state["status"]=="unknown_exit":suspended=True
                if trial is not None:
                    net,losses=trial;realised.append(net);cash+=net;peak=max(peak,cash);dd=max(dd,peak-cash)
                    for z,loss in losses:daily[(z+19800)//86400]+=loss
            for k,values in runs.items():
                assert len(values)==result["standalone"][k]["n"] and sum(w>0 for w in values)==result["standalone"][k]["wins"]
                if values:near(sum(values),result["standalone"][k]["net"])
                if markouts[k]:near(sum(markouts[k]),result["marks"][k]["net"])
                if k!="candidate":
                    matches=paired[k];assert len(matches)==result["paired"][k]["n"]
                    if matches:
                        a,bp=zip(*matches);near(sum(a),result["paired"][k]["candidate"]);near(sum(bp),result["paired"][k]["control"])
            account=result["account"]
            if suspended:assert account["terminal_net"] is None and account["terminal_drawdown"] is None
            else:near(cash-D("136.8"),account["terminal_net"]);near(dd,account["terminal_drawdown"])
            if realised:near(sum(realised),account["net"]);near(dd,account["observed_drawdown"])
    print(dict(coverage))


if __name__=="__main__":
    import sys
    check("--check-cache" in sys.argv)

