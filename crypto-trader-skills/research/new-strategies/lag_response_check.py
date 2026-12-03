"""Check the frozen signals and simulate the public candle exits independently."""
from collections import Counter
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from hashlib import sha256
from math import isclose, log
from pathlib import Path
from statistics import median
import gzip
import json

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
SPEC="1fb135317f56c88f592249869fc6ba309cb0b033f02efcf54bd69d890f8b6e63"


def prediction(rows):
    if None in rows: return None
    arrays=[[log(v[1]/v[0]) for v in row] for row in rows]
    # Covariance expressed as cross-products of all six pair differences.
    def diffs(row):
        return [row[i]-row[j] for i in range(4) for j in range(i)]
    spreads=[diffs(row) for row in arrays]
    slope_sign=sum(sum(x*y for x,y in zip(first,second)) for first,second in zip(spreads[:10],spreads[1:11]))
    energies=[sum(x*x for x in row) for row in spreads]
    if not slope_sign or energies[-1] <= median(energies[:-1]): return None
    ordered=sorted(zip(arrays[-1],COINS),reverse=slope_sign>0)
    if ordered[1][0]==ordered[2][0]: return None
    return {s:1 if s in [p[1] for p in ordered[:2]] else -1 for s in COINS}


def amount(leg,price):
    return 3*D(leg["contract_value"])*price


def exit_net(s,t,side,data,leg):
    entry_row=data[s][t]
    first=D(str(entry_row[1]))
    tick=D(leg["tick_size"])
    def boundary(p,up):
        return (p/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    stop=boundary(first*(1-D(".01")*side),side<0)
    target=boundary(first*(1+D(".02")*side),side>0)
    fill_t=t+600
    hit_target=False
    for k in range(t,t+600,60):
        bar=data["MARK:"+s].get(k)
        if bar is None: return None
        op,hi,lo=map(lambda v:D(str(v)),bar[1:4])
        adverse=lo<=stop if side==1 else hi>=stop
        favorable=hi>=target if side==1 else lo<=target
        if adverse or favorable:
            hit_target=(side*(op-target)>=0) or (not adverse and favorable)
            fill_t=k+60
            break
    row=data[s].get(fill_t)
    if row is None or row[5]<3: return None
    px=D(str(row[1]))
    if hit_target: px=min(px,target) if side==1 else max(px,target)
    gross=amount(leg,(px-first)*side)
    turnover=amount(leg,px+first)
    fee=turnover*D(".00059")
    drag=turnover*D(".00030")
    return {"entry":first,"exit":px,"exit_evidence_clock":fill_t,"gross":gross,"fee":fee,"drag":drag,"net":gross-fee-drag}


def close(actual, expected):
    assert isclose(actual,float(expected),abs_tol=1e-8),(actual,expected)


def main():
    spec=(ROOT/"lag_response_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    raw=(ROOT/"lag_response_inputs.json.gz").read_bytes()
    source=json.loads(gzip.decompress(raw))
    outcome=json.loads((ROOT/"lag_response_results.json").read_bytes())
    assert outcome["protocol"]==sha256(spec).hexdigest()==SPEC
    assert outcome["source_sha256"]==sha256(raw).hexdigest() and outcome["orders"]==0
    product_path=ROOT.parents[1]/"runs/trade1/candidate-input-products.json"
    products=json.loads(product_path.read_bytes())["products"]
    checked=Counter()
    for name,sample in source["blocks"].items():
        result=outcome["blocks"][name]
        groups={int(k):v for k,v in sample["external"].items()}
        data={s:{r[0]:r for r in rows} for s,rows in sample["delta"].items()}
        start=1794355200 if name=="nov11_20" else 1795305600
        rows={row["t"]:row for row in result["events"]}
        assert len(rows)==len(result["events"])
        counts=Counter()
        unknown=False
        expected_status=Counter()
        for hour in range(240):
            for minute in (5,20,35):
                t=start+hour*3600+minute*60
                ds=prediction([groups[k] for k in range(t-3660,t-60,300)])
                checked["scheduled"]+=1
                assert (ds is not None)==(t in rows)
                if not ds: continue
                event=rows[t]
                assert event["sides"]==ds
                checked["signals"]+=1
                sides={"candidate":ds,"long":dict.fromkeys(COINS,1),"mirror":{s:-d for s,d in ds.items()}}
                for alt,directions in sides.items():
                    move=D(0)
                    for s,direction in directions.items():
                        pre,post=[data["MARK:"+s][k][1] for k in (t,t+600)]
                        a,b=D(str(pre)),D(str(post))
                        move+=amount(products[s],direction*(b-a)-D(".00089")*(a+b))
                    close(event["marks"][alt],move)
                for mode in ("standalone","account"):
                    trial=event[mode]
                    if mode=="account":
                        if unknown: assert trial["status"]=="suspended"
                        if trial["status"]=="unknown_exit": unknown=True
                    if "models" not in trial: continue
                    assert trial["reserve"]["planned_loss"]<=30
                    if mode=="standalone": assert trial["reserve"]["margin"]<=.8*136.8
                    assert all(data[s][t][5]>=3 and data[s][t-60][5]>0 for s in COINS)
                    for alt,model in trial["models"].items():
                        nets=[]
                        for s in COINS:
                            expected=exit_net(s,t,sides[alt][s],data,products[s])
                            observed=model["legs"][s]
                            assert (expected is None)==(observed["status"]!="modeled")
                            if expected is None: continue
                            for key,value in expected.items(): close(observed[key],value)
                            nets.append(expected["net"])
                            checked["priced_legs"]+=1
                        assert (len(nets)==4)==(model["net"] is not None)
                        if len(nets)==4: close(model["net"],sum(nets))
                    assert (trial["status"]=="settled")==(trial["models"]["candidate"]["net"] is not None)
                expected_status[event["standalone"]["status"]]+=1
                if event["standalone"]["status"]=="settled":
                    net=event["standalone"]["models"]["candidate"]["net"]
                    counts["settled"]+=1
                    counts["win"]+=net>0
        assert result["account_net"] is None and unknown
        assert expected_status==result["summary"]["standalone"]["counts"]
        assert (counts["settled"],counts["win"])==((64,4) if name=="nov11_20" else (37,3))
    print(dict(checked))


if __name__=="__main__": main()
