"""Independently check selected four-of-five rosters, wallet state and protected outcomes."""
from collections import defaultdict
from hashlib import sha256
import gzip,json,sys
from urllib.parse import parse_qs,urlsplit
from jump_roster_checks import COINS,D,EQ,budget,coverage,dec,match,signed,summary,verify_path
from flow_learning import CACHE,ROOT,hashfile,read


def run(raw):
    scores=read(ROOT/"flow_learning_scores.json.gz");results=read(ROOT/"flow_learning_delta_results.json.gz")
    assert results["orders"]==0 and results["score_sha256"]==hashfile(ROOT/"flow_learning_scores.json.gz")
    meta=read(ROOT/"jump_roster_delta.json.gz")["products"]
    for period,block in results["blocks"].items():
        choices=scores["blocks"][period]["rows"]
        offers=dict(admitted=[(e["t"],e["side"]) for e in choices if e["admit"]],
                    noon_diagnostic=[(e["t"],e["side"]) for e in choices if e["side"] and e["t"]%86400==45300])
        f=ROOT/f"flow_learning_delta_{period}.json.gz";assert hashfile(f)==block["market_hash"]
        archive=read(f);assert archive["scores"]==results["score_sha256"]
        assert archive["products"]==hashfile(ROOT/"jump_roster_delta.json.gz")
        all_t={t for o in offers.values() for t,_ in o}
        for v in ("demo","production"):
            tape={"5m":defaultdict(dict),"1m":defaultdict(dict)};seen=defaultdict(set)
            for p in archive["pages"]:
                src=p["receipt"]
                if src["venue"]!=v:continue
                s,k=src["symbol"],src["resolution"];url=urlsplit(src["url"]);q=parse_qs(url.query)
                assert url.hostname==("cdn-ind.testnet.deltaex.org" if v=="demo" else "api.india.delta.exchange") and q["symbol"]==[s] and q["resolution"]==[k]
                a,b=int(q["start"][0]),int(q["end"][0])
                wanted={u for t in all_t for u in (range(t-7200,t,300) if k=="5m" else range(t,t+600,60) if s.startswith("MARK:") else range(t-60,t+601,60)) if a<=u<=b}
                assert len(wanted)==src["requested_count"] and not seen[k,s]&wanted;seen[k,s].update(wanted)
                data={r[0]:r for r in p["rows"]};assert len(data)==len(p["rows"])==src["returned_count"] and data.keys()<=wanted
                if raw:
                    buf=gzip.decompress((CACHE/"delta"/(sha256(src["url"].encode()).hexdigest()+".gz")).read_bytes())
                    assert sha256(buf).hexdigest()==src["sha256"];body=json.loads(buf);assert body["success"] and len(body["result"])==src["raw_count"]
                    assert data=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume")] for r in body["result"] if r["time"] in wanted}
                tape[k][s].update(data)
            for group,registry in offers.items():
                report=block["policies"][group][v];events=report["events"];state={}
                assert [(e["t"],e["side"]) for e in events]==registry
                for e in events:
                    t=e["t"];active=coverage(t,tape,meta[v],e["coverage"])
                    for mode in ("standalone","accounts"):
                        for arm,r in e[mode].items():
                            scope,rule=arm.split("_");side={"candidate":e["side"],"reverse":-e["side"],"long":1}[rule]
                            acc=state.setdefault(arm,[EQ,EQ,D(0),defaultdict(D),False])
                            if mode=="accounts" and acc[4]:assert r["status"]=="suspended";continue
                            cash,loss=(acc[0],acc[3][(t+19800)//86400]) if mode=="accounts" else (EQ,D(0))
                            rank,reject,chosen,lev,info,status=budget(active,meta[v],cash,loss,COINS if scope=="five" else COINS[:4])
                            assert rank==r["ranked"] and reject==set(r["rejected"]) and status==r["planner"]
                            if chosen:verify_path(t,side,chosen,lev,info,meta[v],tape["1m"],cash,loss,r)
                            else:assert r["status"]==status
                            if mode=="accounts":
                                if r["status"]=="unknown_exit":acc[4]=True
                                if r["status"]=="settled":
                                    acc[0]+=dec(r["net"]);acc[1]=max(acc[:2]);acc[2]=max(acc[2],acc[1]-acc[0])
                                    for leg in r["legs"].values():acc[3][(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-dec(leg["net"]))
                for arm in report["standalone"]:
                    for mode in ("standalone","accounts"):summary([e[mode][arm] for e in events],report[mode][arm])
                    a=state.get(arm,[EQ,EQ,D(0),{},False]);account=report["accounts"][arm]
                    match(None if a[4] else float(a[0]-EQ),account["terminal_net"]);match(None if a[4] else float(a[2]),account["terminal_drawdown"])
                    both=[e for e in events if e["standalone"][arm]["status"]==e["standalone"]["five_candidate"]["status"]=="settled"]
                    pair=report["matched"][arm];assert len(both)==pair["n"] and len({e["t"]//86400 for e in both})==pair["dates"]
                    for side,name in (("candidate","five_candidate"),("control",arm)):summary([e["standalone"][name] for e in both],pair[side])
                print(period,v,group,len(registry),"four-of-five and fixed-roster decisions and control comparisons verified")


if __name__=="__main__":run("--raw" in sys.argv)
