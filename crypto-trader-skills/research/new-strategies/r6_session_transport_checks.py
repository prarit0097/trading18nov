"""Independently audit the market, bracket and chronological account results at exact registry times."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
import gzip
import json
import sys
from urllib.parse import urlsplit,parse_qs

from basket_replay import plan,reserve
from btc_print_check_replay import leg,match
from r6_session_transport import CACHE,MARKET,NATIVE_PACK,NATIVE_OUT,OUT,SYMBOLS,load


def simulation(t,side,history,meta,cash,used):
    prior={s:history[s].get(t-60) for s in SYMBOLS}
    if any(r is None or r[5]<=0 for r in prior.values()):return "inactive_prior",None
    plans=plan({s:[dict(close=r[4],volume=r[5])] for s,r in prior.items()},side,t,meta,cash,used)
    if plans is None:return "planning_veto",None
    if any(t not in history[s] or history[s][t][5]<3 for s in SYMBOLS):return "entry_insufficient",None
    if reserve(plans[0],{s:D(str(history[s][t][1])) for s in SYMBOLS},side,meta,cash,used) is None:return "reserve_veto",None
    legs={s:leg(history,meta[s],s,t,side[s]) for s in SYMBOLS}
    return ("settled" if all(r[0]=="modeled" for r in legs.values()) else "unknown_exit"),legs


def mark(t,ds,tape,meta):
    total=F(0)
    for s,side in ds.items():
        rows=tape["MARK:"+s]
        if t not in rows or t+600 not in rows:return None
        a,b=[F(str(rows[k][1])) for k in (t,t+600)]
        total+=3*F(meta[s]["contract_value"])*(side*(b-a)-(a+b)*F(89,100000))
    return float(total)


def inspect(events,tape,meta,saved,mode,acct):
    cash=peak=D("136.80");daily=defaultdict(D);dd=D(0);blocked=False;until=0;states=Counter();values=[];filled={}
    prefix="chronological" if acct else "standalone"
    for e,expected,m in zip(events,saved[prefix],saved["mark_endpoints"],strict=True):
        t=e["t"];day=(t+19800)//86400
        side={"candidate":e["sides"],"long":dict.fromkeys(SYMBOLS,1),"reverse":{s:-v for s,v in e["sides"].items()}}[mode]
        match(mark(t,side,tape,meta),m)
        if acct and blocked:status,legs="suspended",None
        elif acct and t<until:status,legs="overlap",None
        else:status,legs=simulation(t,side,tape,meta,cash if acct else D("136.8"),daily[day] if acct else D(0))
        assert status==expected["status"];states[status]+=1
        if status=="unknown_exit":blocked=True
        if legs is None:continue
        for s,(kind,r) in legs.items():
            actual=expected["model"]["legs"][s];assert kind==actual["status"]
            if r:
                assert r["reason"]==actual["reason"] and r["exit_evidence_clock"]==actual["exit_evidence_clock"]
                for k in ("entry","exit","gross","fee","drag","net"):match(r[k],actual[k])
        if status!="settled":continue
        rows=[r for kind,r in legs.values()];v={k:sum(r[k] for r in rows) for k in ("gross","fee","drag","net")}
        v["stress"]=v["gross"]-1.5*(v["fee"]+v["drag"])
        for k,x in v.items():match(x,expected["model"][k])
        filled[t]=v["net"];values.append(v)
        if acct:
            until=max(r["exit_evidence_clock"] for r in rows);cash+=D(str(v["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for r in rows:daily[(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
    stats=saved["summary"][prefix];assert stats["statuses"]==states and stats["wins"]==sum(x>0 for x in filled.values()) and stats["settled"]==len(filled)
    for k in ("gross","fee","drag","net","stress"):match(stats[k],sum(v[k] for v in values) if values else None)
    if acct:
        match(stats["terminal_net"],None if blocked else float(cash-D("136.8")))
        match(stats["terminal_dd"],None if blocked else float(dd))
    return filled


def matched(a,b,q):
    common=a.keys()&b.keys();assert len(common)==q["matched"]
    for side,table in (("left",a),("right",b)):
        assert q[side+"_wins"]==sum(table[k]>0 for k in common)
        match(q[side+"_net"],sum(table[k] for k in common) if common else None)


def main(raw=True):
    out=load(OUT);packet=load(MARKET);prior=load(NATIVE_OUT);n=load(NATIVE_PACK)
    assert out["market_sha256"]==sha256(MARKET.read_bytes()).hexdigest() and len(out["signals"])==62
    assert out["signals"]==[{k:e[k] for k in ("t","day","sides","session")} for e in prior["signals"]]
    wanted={u for e in out["signals"] for u in range(e["t"]-60,e["t"]+601,60)}
    nt=defaultdict(dict);pt=defaultdict(dict)
    for src in packet["production"]:
        parts=urlsplit(src["url"]);assert parts.netloc=="api.india.delta.exchange"
        query=parse_qs(parts.query);assert query["resolution"]==["1m"] and query["symbol"]==[src["symbol"]]
        reduced={r[0]:r for r in src["rows"]};assert len(reduced)==len(src["rows"]) and set(reduced)<=wanted
        if raw:
            original=gzip.decompress((CACHE/(sha256(src["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(original).hexdigest()==src["response_sha256"]
            observations=json.loads(original)["result"];assert len(observations)==src["source_rows"]
            assert {x["time"]:[x[k] for k in ("time","open","high","low","close")]+[x.get("volume") or 0]
                    for x in observations if x["time"] in wanted}==reduced
        assert not pt[src["symbol"]].keys()&reduced.keys();pt[src["symbol"]].update(reduced)
    for d in n["dates"].values():
        for s,rs in d["minute"].items():nt[s].update((r[0],r) for r in rs if r[0] in wanted)
    candidates={}
    for v,table,meta in (("demo",nt,n["products"]),("production",pt,packet["production_products"])):
        report=out["venues"][v];filled={}
        for mode,scores in report["policies"].items():
            for account in (False,True):
                key="chronological" if account else "standalone"
                filled[(mode,key)]=inspect(out["signals"],table,meta,scores,mode,account)
                if mode=="candidate":candidates[v,key]=filled[(mode,key)]
        for key in ("standalone","chronological"):
            for mode in ("reverse","long"):matched(filled["candidate",key],filled[mode,key],report["paired_controls"][key][mode])
    for key in ("standalone","chronological"):matched(candidates["production",key],candidates["demo",key],out["matched_across_venues"][key])
    print("Verified",len(out["signals"]),"registry timestamps,",len(packet["production"]),"production pages,",len(wanted),
          "unique required minutes, three policies at two venues plus overlapping/unknown account paths. Orders:",out["orders"])


if __name__=="__main__":main("--portable" not in sys.argv)
