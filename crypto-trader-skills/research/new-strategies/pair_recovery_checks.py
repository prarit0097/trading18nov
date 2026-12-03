"""Audit four-coin pair recoveries at source and price checkpoints with a distinct ratio formula."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction as Q
from hashlib import sha256
from math import expm1, isclose, log1p
from pathlib import Path
import gzip,json,sys

ROOT=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from r6_session_transport_checks import simulation

COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
def load(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def match(a,b):
    if a is None or b is None:
        assert a is b
    else:
        assert isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-10),(a,b)


def decide(clock,tape,units):
    prices={}
    for s in (*COINS,*("MARK:"+s for s in COINS)):
        stream=tape[s]
        for k in range(clock-21*60,clock-60,60):
            if k not in stream:
                return "feature_missing", None
        prices[s]=[Q(str(stream[clock-u*60])) for u in (17,12,2)]
    directions={};detail=[];g=turn=0.
    for a,b in (("ETHUSD","BTCUSD"),("SOLUSD","XRPUSD")):
        moves=[]
        for prefix in ("","MARK:"):
            ratio=[n/d for n,d in zip(prices[prefix+a],prices[prefix+b],strict=True)]
            x,y=(log1p(float(right/left-1)) for left,right in zip(ratio,ratio[1:]))
            if x*y>=0 or not .25<=abs(y/x)<=.75:
                return "pair_condition_failed",None
            moves.append((x,y,1 if y>0 else -1,abs(log1p(float(ratio[2]/ratio[0]-1)))))
        if moves[0][2]!=moves[1][2]:
            return "trade_mark_direction_conflict",None
        side=moves[0][2];magnitude=min(r[3] for r in moves)
        detail.append(moves)
        for s,sg in ((a,side),(b,-side)):
            directions[s]=sg
            value=float(prices[s][-1])*units[s]
            diff=value*expm1(sg*magnitude/2)
            g+=sg*diff;turn+=2*value+diff
    if directions["ETHUSD"]==directions["SOLUSD"]:
        return "same_recovery_direction", None
    cost=turn*.001335
    return ("passes_room" if g>cost else "room_veto"),(directions,detail,g,cost)


def verify():
    cache=Path("F:/Trade-research-scratch/seasonal-room/production")
    result=load(ROOT/"pair_recovery_results.json.gz")
    products=load(ROOT/"openlot_802_market.json.gz")["products"]
    units={s:3*float(products["production"][s]["contract_value"]) for s in COINS}
    assert result["orders"]==0 and result["account_pnl"] is None
    for b,x in result["blocks"].items():
        streams=defaultdict(dict);seen=defaultdict(set)
        for page in x["feature_sources"]:
            s=page["symbol"]
            if s.removeprefix("MARK:") not in COINS:
                continue
            raw=gzip.decompress((cache/(sha256(page["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(raw).hexdigest()==page["raw_sha256"]
            rows=json.loads(raw)["result"]
            assert len(rows)==page["rows"]
            for r in rows:
                assert r["time"] not in seen[s];seen[s].add(r["time"])
                o,h,l,c=(r[k] for k in ("open","high","low","close"))
                if 0<l<=min(o,c)<=max(o,c)<=h and (s.startswith("MARK:") or (r.get("volume") or 0)>0):
                    streams[s][r["time"]]=c
        start=int(datetime(2026,7 if b=="july" else 11,14 if b=="july" else 25,tzinfo=timezone.utc).timestamp())
        counts=Counter();rc={r["t"]:r for r in x["signals"]};found={}
        for k in range(7*1440):
            if k%60 not in (5,20,35):
                continue
            t=start+k*60;kind,ev=decide(t,streams,units);counts[kind]+=1
            if ev:
                d,details,g,c=ev;row=rc[t]
                assert d==row["sides"] and row["passes"]==(g>c)
                match(g,row["gross"]);match(c,row["cost"])
                for origin,z in zip(details,row["details"],strict=True):
                    for ref,(first,second,side,residue) in zip(("trade","mark"),origin,strict=True):
                        saved=z[ref];assert side==saved["side"]
                        for key,value in (("first",first),("second",second),("residual",residue)):
                            match(value,saved[key])
                found[t]=row
        assert set(found)==set(rc) and counts==x["counts"] and sum(counts.values())==504
        native=defaultdict(lambda:defaultdict(dict))
        for filename,digest in x["market_hashes"].items():
            assert sha256((ROOT/filename).read_bytes()).hexdigest()==digest
            venue="demo" if "_demo_" in filename else "production"
            for page in load(ROOT/filename):
                for r in page["rows"]:
                    assert native[venue][page["symbol"]].setdefault(r[0],r)==r
        nl=0
        for variant,comparators in x["results"].items():
            cases={t:r for t,r in found.items() if variant=="no_cost_gate" or r["passes"]}
            for venue,v in comparators.items():
                incomes={}
                for arm,p in v["arms"].items():
                    assert [it["t"] for it in p["events"]]==list(cases)
                    for accounting in ("standalone","account"):
                        cash=peak=Decimal("136.8");dd=Decimal(0);loss=defaultdict(Decimal);blocked=False;score={}
                        for it in p["events"]:
                            t=it["t"];saved=it[accounting]
                            if accounting=="account" and blocked:
                                assert saved["status"]=="suspended"
                                continue
                            sides={s:1 if arm=="all_long" else d if arm=="candidate" else -d for s,d in cases[t]["sides"].items()}
                            st,legs=simulation(t,sides,native[venue],products[venue],cash if accounting=="account" else Decimal("136.8"),loss[(t+19800)//86400] if accounting=="account" else Decimal(0))
                            allowed={"settled":{"modeled"},"unknown_exit":{"unresolved_exit"},"inactive_prior":{"inactive_planning_minute"},"planning_veto":{"planning_veto","planning_reserve_veto"},"reserve_veto":{"opening_reserve_veto"},"entry_insufficient":{"missing_entry_volume"}}
                            assert saved["status"] in allowed[st]
                            if st=="unknown_exit":
                                blocked=True
                            if st!="settled":
                                continue
                            sums=Counter()
                            for s,(_,leg) in legs.items():
                                nl+=1
                                for f in ("entry","exit","gross","fee","drag","net","exit_evidence_clock"):
                                    match(leg[f],saved["legs"][s][f])
                                for f in ("gross","fee","drag","net"):
                                    sums[f]+=leg[f]
                                if accounting=="account":
                                    loss[(leg["exit_evidence_clock"]+19800)//86400]+=max(Decimal(0),-Decimal(str(leg["net"])))
                            sums["stress"]=sums["gross"]-1.5*(sums["fee"]+sums["drag"])
                            for f,w in sums.items():
                                match(w,saved[f])
                            score[t]=sums;cash+=Decimal(str(sums["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
                        stat=p[accounting]
                        assert len(score)==stat["closed"] and sum(vv["net"]>0 for vv in score.values())==stat["wins"]
                        for f,vv in stat["totals"].items():
                            match(sum(i[f] for i in score.values()) if score else None,vv)
                        if accounting=="account":
                            match(None if blocked else dd,stat["terminal_dd"])
                            match(None if blocked else cash-Decimal("136.8"),stat["terminal_net"])
                        else:
                            incomes[arm]=score
                for arm,row in v["matched"].items():
                    paired=incomes["candidate"].keys()&incomes[arm].keys(); assert len(paired)==row["n"]
                    for key,kk in (("candidate","candidate_net"),(arm,"control_net")):
                        match(sum(incomes[key][t]["net"] for t in paired) if paired else None,row[kk])
        print(b,counts,"priced leg comparisons",nl)


if __name__=="__main__":
    verify()
