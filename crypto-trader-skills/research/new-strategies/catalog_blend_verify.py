"""Independent source-state, four-coin allocation, chronology and P&L audit."""
from collections import Counter
from math import isclose
from pathlib import Path
import gzip
import json

ROOT=Path(__file__).resolve().parent
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def near(a,b):
    assert isclose(a,b,abs_tol=1e-7,rel_tol=1e-9),(a,b)


def rebuild(records):
    result={};bars=[]
    for row in records:
        t,o,h,l,c,v=row
        if not bars or t-bars[-1][0]!=1800:
            bars=[];bp=bb=0;low_flags=set();high_flags=set()
        if bars:
            pc=bars[-1][4]
            if c<o:
                power=max(c-o,h-l) if pc>o else h-l
            elif c>o:
                power=max(pc-l,h-c) if pc>o else max(o-l,h-c)
            elif h-c>c-l:
                power=max(pc-o,h-l) if pc>o else h-l
            elif h-c<c-l:
                power=max(c-l,h-c) if c>o else o-l
            elif c>o:
                power=max(pc-o,h-c)
            else:
                power=max(o-l,h-c) if pc<o else h-l
            if power>10:bp=-1
            elif power<=1:bp=1
        bars.append(row)
        if len(bars)<13:continue
        a=bars[-12:];old=bars[-13:-1]
        width=sum(max(q[2]-q[3],abs(q[2]-p[4]),abs(q[3]-p[4])) for q,p in zip(a,old))/12
        center=sum(q[4] for q in a)/12
        if not width:continue
        for j,k in enumerate((1,.236,.382,.5,.618)):
            lo=center-12*(width*.72)*k
            hi=center+12*(width*.72)*k
            if j in low_flags:
                if l>center:low_flags.remove(j)
            elif c<lo:bb=1;low_flags.add(j)
            if j in high_flags:
                if h<center:high_flags.remove(j)
            elif c>hi:bb=-1;high_flags.add(j)
        if bp and bb:result[t]=(bp,bb,(center-c)/width)
    return result


def run():
    source=json.loads(gzip.decompress((ROOT/"catalog_blend_inputs.json.gz").read_bytes()))
    out=json.loads(gzip.decompress((ROOT/"catalog_blend_results.json.gz").read_bytes()))
    books={r["t"]:r for r in json.loads((ROOT/"catalog_blend_books.json").read_bytes())["rows"]}
    checked=legs=0
    for name,block in source["periods"].items():
        tapes={s:{row[0]:row[1:] for row in data} for s,data in block["minutes"].items()}
        for fld,h in block["bars30"].items():
            tracker={s:rebuild(rows) for s,rows in h.items()};count=Counter(); groups=Counter()
            if name!="books":
                info=out["by_block"][name][fld]
                rmap={r["t"]:r for r in info["events"]}
            for t in block["clocks"]:
                count["scheduled"]+=1;checked+=1
                state={s:v.get(t-2100) for s,v in tracker.items()}
                if any(a is None for a in state.values()):why="source_state_unavailable"
                else:
                    ranks={s:(a+b,c) for s,(a,b,c) in state.items()}
                    ordered=sorted(SYMS,key=ranks.__getitem__,reverse=True)
                    why="middle_tie" if ranks[ordered[1]]==ranks[ordered[2]] else "signal"
                count[why]+=1
                if name=="books":
                    assert why==books[t][fld]["status"] and why!="signal";continue
                if why!="signal":assert t not in rmap;continue
                record=rmap[t];directions={s:(1 if s in ordered[:2] else -1) for s in SYMS}
                assert record["ds"]==directions
                groups[",".join(s for s in SYMS if directions[s]>0)]+=1
                for s,v in state.items():
                    obs=record["source"][s]
                    assert (obs["bear"],obs["band"])==v[:2];near(obs["rank"],v[2])
                patterns=dict(candidate=directions,mirror={s:-d for s,d in directions.items()},long=dict.fromkeys(SYMS,1),
                              fixed=dict(BTCUSD=-1,ETHUSD=-1,SOLUSD=1,XRPUSD=1))
                for strategy,ds in patterns.items():
                    mark=0
                    for s in SYMS:
                        a=tapes["MARK:"+s][t][0];b=tapes["MARK:"+s][t+600][0];qty=3*float(source["products"][s]["contract_value"])
                        mark+=qty*(ds[s]*(b-a)-.00089*(a+b))
                    near(mark,record["mark"][strategy])
                    for kind in ("account","standalone"):
                        if "models" not in record[kind]:continue
                        model=record[kind]["models"][strategy];gross=fees=drag=0;complete=True
                        for s,l in model["legs"].items():
                            if l["status"]!="modeled":complete=False;continue
                            exit_t=l["exit_evidence_clock"];a=tapes[s][t];b=tapes[s][exit_t]
                            assert t<exit_t<=t+600 and a[4]>=3 and b[4]>=3
                            assert (l["reason"]!="deadline" or exit_t==t+600)
                            near(a[0],l["entry"])
                            if l["reason"]!="target":near(b[0],l["exit"])
                            else:assert ds[s]*(l["exit"]-b[0])<=1e-7
                            qty=3*float(source["products"][s]["contract_value"])
                            m=ds[s]*(l["exit"]-l["entry"])*qty;turn=qty*(l["exit"]+l["entry"])
                            near(m,l["gross"]);near(turn*.00059,l["fee"]);near(turn*.0003,l["drag"])
                            legs+=1;gross+=m;fees+=turn*.00059;drag+=turn*.0003
                        if complete:near(gross-fees-drag,model["net"]);near(gross-1.5*(fees+drag),model["stress"])
                        else:assert model["net"] is None
            if name!="books":
                assert count==info["counts"] and groups==info["vectors"]
                for kind in ("account","standalone"):
                    closed=[x[kind]["models"]["candidate"] for x in rmap.values() if x[kind]["status"]=="modeled"]
                    assert len(closed)==info[kind]["closed"] and sum(v["net"]>0 for v in closed)==info[kind]["wins"]
                    if closed:near(sum(v["net"] for v in closed),info[kind]["known"]["net"])
    print(dict(source_and_clock_classifications=checked,checked_leg_economics=legs))


if __name__=="__main__":run()
