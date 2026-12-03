"""Verify the ratio algebra, clocks, source ranges, and cash/filled-leg outcomes independently."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
import csv,gzip,io,json,math,sys
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from zipfile import ZipFile
from btc_print_check_replay import leg,match
from jump_roster_checks import budget,signed,summary

ROOT=Path(__file__).resolve().parent;LOCAL=Path("F:/Trade-research-scratch/dual-cross")
C=("DOGEUSD","BTCUSD","SOLUSD","ETHUSD")
PAIRS=[("DOGEBTC",0,1),("SOLETH",2,3)];Q=dict(zip(C,(F(300),F(3,1000),F(3),F(3,100))))


def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def sha(p):return sha256(p.read_bytes()).hexdigest()


def audit_native(pages,venue,wanted,syms,raw):
    tape=defaultdict(dict);seen=defaultdict(set)
    for p in pages:
        u=urlparse(p["url"]);q=parse_qs(u.query);s=p["symbol"]
        assert u.hostname==("cdn-ind.testnet.deltaex.org" if venue=="demo" else "api.india.delta.exchange") and q["symbol"]==[s] and s in syms and q["resolution"]==["1m"]
        a,b=int(q["start"][0]),int(q["end"][0]);slots={t for t in wanted if a<=t<=b}
        assert not seen[s]&slots;seen[s]|=slots
        rows={r[0]:r for r in p["rows"]};assert len(rows)==len(p["rows"]) and rows.keys()<=slots
        if raw:
            body=gzip.decompress((LOCAL/venue/(sha256(p["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(body).hexdigest()==p["response_sha256"]
            doc=json.loads(body);assert doc["success"] and len(doc["result"])==p["source_rows"]
            assert rows=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0] for r in doc["result"] if r["time"] in slots}
        tape[s].update(rows)
    assert all(seen[s]==wanted for s in syms)
    return tape


def grade(t,spot,tape):
    u=t-120
    if not all(u in spot[n] for n,_,_ in PAIRS):return "missing_cross_bar",None
    if not all(F(spot[n][u][4])>0 for n,_,_ in PAIRS):return "inactive_cross",None
    if not all(u in tape[s] for s in C):return "missing_native_trade",None
    if not all(tape[s][u][5]>=3 for s in C):return "thin_native_trade",None
    side={};bound=0;stress=0
    for n,i,j in PAIRS:
        a,b=C[i],C[j];ah,al=[F(str(x)) for x in tape[a][u][2:4]];bh,bl=[F(str(x)) for x in tape[b][u][2:4]]
        hi,lo=map(F,spot[n][u][1:3])
        if al/bh>hi:
            side[a],side[b]=-1,1
            jump=al-hi*bh
        elif ah/bl<lo:
            side[a],side[b]=1,-1
            jump=lo*bl-ah
        else:return "cross_ranges_overlap",None
        bound+=min(Q[a]*jump,Q[b]*(jump/hi))
        stress+=F(1335,1000000)*(Q[a]*ah+Q[b]*bh+Q[a]*max(ah,hi*bh)+Q[b]*max(bh,ah/lo))
    return ("offered" if bound>stress else "below_stress_cost"),(side,bound,stress)


def path(t,side,tape,meta,cash,loss,row):
    if any(t-60 not in tape[s] or not tape[s][t-60][5] for s in C):assert row["status"]=="inactive_prior";return
    ranked={s:(D(str(tape[s][t-60][4]))*D(meta[s]["contract_value"])*D(tape[s][t-60][5]),D(str(tape[s][t-60][4]))) for s in C}
    _,_,pick,lev,legs,st=budget(ranked,meta,cash,loss,C)
    if not pick:assert row["status"]==st;return
    # Mixed signs require summing independent per-leg reserve; the shared uniform-side audit cannot be used.
    def ok(px):
        risk=margin=D(0)
        for s,p in px.items():
            one=signed({s:p},{s:lev[s]},side[s],meta,cash,loss)
            if one is None:return False
            risk+=D(str(one[0]));margin+=D(str(one[1]))
        return risk+loss<=30 and margin<=cash*D(".8")
    if not ok({s:legs[s][1] for s in C}):assert row["status"]=="signed_planning_veto";return
    if any(t not in tape[s] or tape[s][t][5]<3 for s in C):assert row["status"]=="entry_insufficient";return
    if not ok({s:D(str(tape[s][t][1])) for s in C}):assert row["status"]=="opening_reserve_veto";return
    pn=[]
    for s in C:
        status,leg_pnl=leg(tape,meta[s],s,t,side[s]);r=row["legs"][s]
        if status=="less_than_three_exit_minute_contracts":status="insufficient_exit_volume"
        assert status==r["status"]
        if leg_pnl:
            assert leg_pnl["reason"]==r["reason"] and leg_pnl["exit_evidence_clock"]==r["exit_evidence_clock"]
            for k in ("gross","fee","drag","net"):match(leg_pnl[k],r[k])
            pn.append(leg_pnl)
    if len(pn)<4:assert row["status"]=="unknown_exit";return
    assert row["status"]=="settled"
    for k in ("gross","fee","drag","net"):match(sum(r[k] for r in pn),row[k])


def audit(raw):
    p=ROOT/"dual_cross_results.json.gz";out=read(p);terms=read(ROOT/"jump_roster_delta.json.gz")["products"]
    assert out["orders"]==0 and sha(ROOT/"jump_roster_delta.json.gz")==out["product_source_sha256"]
    assert sha256((ROOT/"dual_cross_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==out["protocol"]
    for k,begin in (("july","2026-07-11"),("august","2026-08-11"),("november","2026-11-22")):
        start=int(datetime.fromisoformat(begin).replace(tzinfo=timezone.utc).timestamp())
        grid=[t for t in range(start,start+864000,60) if t%3600 in (300,1200,2100)]
        requested={t-120 for t in grid};block=out["blocks"][k]
        f=ROOT/f"dual_cross_{k}_discovery.json.gz";assert sha(f)==block["native_source_sha256"]
        data=read(f);spot=defaultdict(dict)
        for e in data["spot"]:
            n=e["symbol"];vals={r[0]:r for r in e["rows"]};assert vals.keys()<=requested
            if raw and e["status"]=="verified":
                name=e["url"].split("/")[-1];z=LOCAL/"spot"/name
                assert sha(z)==e["sha256"]==(LOCAL/"spot"/(name+".CHECKSUM")).read_text().split()[0]
                with ZipFile(z) as archive:
                    obj,=archive.namelist()
                    with archive.open(obj) as src:
                        original={int(r[0])//10**6:[int(r[0])//10**6,r[2],r[3],r[4],r[7]] for r in csv.reader(io.TextIOWrapper(src,encoding="utf8")) if r[0].isdigit() and int(r[0])//10**6 in requested}
                    assert original==vals
            spot[n].update(vals)
        for venue,result in block["venues"].items():
            native=audit_native(data["venues"][venue],venue,requested,set(C),raw)
            counts=Counter();picked={};disjoint={e["t"]:e for e in result["disjoint"]}
            for t in grid:
                state,calc=grade(t,spot,native);counts[state]+=1
                if calc:
                    d,a,b=calc;e=disjoint[t];assert d==e["sides"]
                    match(float(a),float(e["gross_bound_usd"]));match(float(b),float(e["cost_bound_usd"]))
                    if state=="offered":picked[t]=d
            assert counts==result["counts"] and set(picked)==set(result["offered"])
            m=ROOT/f"dual_cross_{k}_{venue}_prices.json.gz";assert sha(m)==result["market_sha256"]
            req={u for t in picked for u in range(t-60,t+601,60)}
            tape=audit_native(read(m)["pages"],venue,req,set(C)|{"MARK:"+s for s in C},raw)
            for arm,r in result["policies"].items():
                for track in ("standalone","walk"):
                    cash=peak=D("136.80");dd=D(0);loss=defaultdict(D);suspended=False
                    for (t,d),attempt,bm in zip(picked.items(),r[track],r["marks"],strict=True):
                        side={s:(x if arm=="candidate" else -x if arm=="reverse" else 1) for s,x in d.items()}
                        ms=[tape["MARK:"+s] for s in C]
                        if all(t in vv and t+600 in vv for vv in ms):
                            gross=cost=F(0)
                            for s,vs in zip(C,ms):
                                a,b=(F(str(vs[u][1])) for u in (t,t+600))
                                gross+=Q[s]*side[s]*(b-a);cost+=Q[s]*(a+b)*F(89,100000)
                            match(float(gross-cost),bm["net"])
                            for n,i,j in PAIRS:
                                ref=F(spot[n][t-120][3]);A,B=ms[i],ms[j]
                                for index,u in enumerate((t,t+600)):
                                    distance=abs(F(str(A[u][1]))/F(str(B[u][1]))/ref-1)*10000
                                    match(float(distance),bm["distance_to_frozen_spot_bp"][n][index])
                        else:assert bm is None
                        if track=="walk" and suspended:assert attempt["status"]=="suspended";continue
                        day=(t+19800)//86400;path(t,side,tape,terms[venue],cash,loss[day],attempt)
                        if track=="walk":
                            if attempt["status"]=="unknown_exit":suspended=True
                            if attempt["status"]=="settled":
                                cash+=D(str(attempt["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
                                for x in attempt["legs"].values():loss[(x["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(x["net"])))
                    stats=r["stats"] if track=="standalone" else r["account"];summary(r[track],stats)
                    if track=="walk":
                        match(None if suspended else float(cash-D("136.80")),stats["terminal_net"])
                        match(None if suspended else float(dd),stats["terminal_dd"])
            print(k,venue,len(grid),"clocks,",len(picked),"risk-checked mixed-side offers")


if __name__=="__main__":audit("--raw" in sys.argv)
