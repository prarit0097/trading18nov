"""Offline independent reconstruction of the March price veto and protective legs."""
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from math import exp,isclose,log
from pathlib import Path
import gzip
import json

from basket_replay import PRODUCTS

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def near(a,b):
    assert isclose(a,b,abs_tol=1e-8,rel_tol=1e-9),(a,b)


def verify():
    results=json.loads((ROOT/"repricing_transfer_results.json").read_bytes())
    raw=(ROOT/"repricing_transfer_minutes.json.gz").read_bytes()
    assert sha256(raw).hexdigest()==results["price_capture_sha256"]
    cap=json.loads(gzip.decompress(raw));bars={}
    assert len(cap["receipts"])==112
    for rec in cap["receipts"]:
        tape=bars.setdefault(rec["symbol"],{})
        for row in rec["bars"]:
            assert row[0] not in tape and rec["start"]<=row[0]<rec["end"]
            tape[row[0]]=row
    old=json.loads((ROOT/"residual_minute_tape.json").read_bytes());matches=0
    for clock,series in old.items():
        t=int(clock)
        for s,history in series.items():
            for item in history:
                u=item["time"]
                if not t<=u<=t+600:continue
                assert [item.get(k) or 0 for k in ("time","open","high","low","close","volume")]==bars[s][u]
                matches+=1
    src=(ROOT/"residual_newdays_capture.json.gz").read_bytes()
    assert sha256(src).hexdigest()==results["source_capture_sha256"]
    five={s:{r["time"]:r for r in rows} for s,rows in json.loads(gzip.decompress(src))["march"].items()}
    products=json.loads(PRODUCTS.read_bytes())["products"]
    units={s:float(products[s]["contract_value"])*3 for s in COINS}
    groups=Counter();nlegs=0
    for r in results["events"]:
        t=r["t"];sd=r["sides"];res={};latest={}
        for s in COINS:
            hist=[(five[s][u],five["MARK:"+s][u]) for u in range(t-3900,t,300)]
            base=sorted(log(a["close"])-log(b["close"]) for a,b in hist[:-1] if a["volume"]>0)
            cutoff=(base[len(base)//2]+base[(len(base)-1)//2])/2
            a,b=hist[-1];latest[s]=a["close"];res[s]=log(a["close"])-log(b["close"])-cutoff
        common=(res["BTCUSD"]+res["ETHUSD"])/2
        target={s:latest[s]*exp(common-res[s]) for s in COINS}
        assert all(sd[s]*(common-res[s])>0 for s in COINS)
        for s in COINS:near(target[s],float(r["target"][s]))
        available=all(t in bars[s] and bars[s][t][5]>=3 for s in COINS)
        group="entry_unavailable"
        if available:
            px={s:bars[s][t][1] for s in COINS}
            gross=sum((target[s]-px[s])*units[s]*sd[s] for s in COINS)
            expected_cost=.00267*sum(units[s]*px[s] for s in COINS)
            near(gross,r["repricing"]["gross"]);near(expected_cost,r["repricing"]["hurdle"])
            group="retained" if gross>expected_cost else "rejected"
        assert r["group"]==group;groups[group]+=1
        for name in ("candidate","long","mirror"):
            direction={s:(1 if name=="long" else sd[s]*(1 if name=="candidate" else -1)) for s in COINS}
            pnl=0
            for s in COINS:
                a=bars["MARK:"+s][t][1];b=bars["MARK:"+s][t+600][1]
                pnl+=(direction[s]*(b-a)-.00089*(a+b))*units[s]
            near(pnl,r["marks"][name])
            if not available:continue
            m=r["models"][name];g=f=drag=0;complete=True
            for s in COINS:
                side=direction[s]; entry=D(str(px[s]));tick=D(products[s]["tick_size"])
                def rounded(p,up):
                    return (p/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
                stop=rounded(entry*(1-side*D(".01")),side<0);targetpx=rounded(entry*(1+side*D(".02")),side>0)
                clock=t+600;why="deadline";prior=r["models"][name]["legs"][s]
                for u in range(t,t+600,60):
                    q=bars["MARK:"+s].get(u)
                    if q is None:
                        why="missing_trigger_minute";break
                    op,high,low=map(lambda v:D(str(v)),q[1:4])
                    sl=low<=stop if side>0 else high>=stop
                    tp=high>=targetpx if side>0 else low<=targetpx
                    if sl or tp:
                        why=("stop" if side*(op-stop)<=0 else ("target" if side*(op-targetpx)>=0 else ("stop" if sl else "target")))
                        clock=u+60;break
                if why=="missing_trigger_minute":
                    assert prior["status"]==why;complete=False;continue
                last=bars[s].get(clock)
                if last is None or last[5]<=0:
                    assert prior["status"] in {"missing_next_active_minute","missing_active_deadline"}
                    complete=False;continue
                if last[5]<3:
                    assert prior["status"]=="less_than_three_exit_minute_contracts";complete=False;continue
                out=D(str(last[1]))
                if why=="target":out=min(out,targetpx) if side>0 else max(out,targetpx)
                assert prior["status"]=="modeled" and prior["reason"]==why and prior["exit_evidence_clock"]==clock
                near(float(out),prior["exit"]);near(float(entry),prior["entry"])
                gross=float((out-entry)*side)*units[s];turn=float(out+entry)*units[s]
                near(gross,prior["gross"]);near(turn*.00059,prior["fee"]);near(turn*.0003,prior["drag"])
                g+=gross;f+=turn*.00059;drag+=turn*.0003;nlegs+=1
            if complete:near(g-f-drag,m["net"]);near(g-1.5*(f+drag),m["stress"])
            else:assert m["net"] is None
    assert set(groups)==set(results["all"]) and all(results["all"][k]["n"]==v for k,v in groups.items())
    for account in ("baseline","transfer"):
        counted=Counter(r[account] for r in results["events"])
        assert counted==results["accounts"][account]["counts"]
        if counted["unresolved_exit"]:assert results["accounts"][account]["full_account_net"] is None
    print(dict(groups=groups,priced_leg_sensitivities=nlegs,prior_minute_rows_crosschecked=matches))


if __name__=="__main__":verify()
