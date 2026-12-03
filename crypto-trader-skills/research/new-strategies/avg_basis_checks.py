from collections import defaultdict
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip,json,sys

SRC=Path(__file__).resolve().parent
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from btc_print_check_replay import leg
from holdout_calendar import utc_date


def gap_reset_fixture():
    from avg_basis_replay import open_add
    stranded=[0,"Long",1,1,100,None]
    base=[3600,"Long",1,1,100,None]
    add=[4500,"AvgL",1,1,98,None]
    # Full chronological run knows the eventual exit. The prefix ends with both current lots open.
    full=[stranded,base[:5]+[5400],add[:5]+[5400]]
    prefix=[stranded,base,add]
    whole=open_add(full,4500,97,3600)
    early=open_add(prefix,4500,97,3600,True)
    assert early==whole and whole[0]=="paired" and whole[1]["basis"]=="99"
    assert open_add(full,4500,97,0)[0]=="unpaired_add"


def verify():
    gap_reset_fixture()
    z=json.loads(gzip.decompress((SRC/"avg_basis_results.json.gz").read_bytes()))
    assert z["registration"]==sha256((SRC/"avg_basis_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    meta=json.loads(gzip.decompress((SRC/"openlot_802_market.json.gz").read_bytes()))["products"]
    origins=protected=0
    gating_marks={}
    for label,b in z["blocks"].items():
        tape=defaultdict(lambda:defaultdict(dict))
        for name,h in b['archive_hashes'].items():
            raw=(SRC/name).read_bytes();assert sha256(raw).hexdigest()==h
            venue="demo" if "_demo_" in name else "production"
            for page in json.loads(gzip.decompress(raw)):
                for r in page["rows"]:
                    history=tape[venue][page["symbol"]]
                    assert history.setdefault(r[0],r)==r
        # Rebuild the entire scheduled source census, including the simulator's state resets.
        from collections import Counter
        begin=utc_date("2026-07-11" if label=="july" else "2026-11-22");end=begin+10*86400
        segments={};active_close={}
        for s in ("BTCUSD","ETHUSD"):
            history=tape["demo"][s];first=None
            for k in range(begin,end,900):
                minute=[history.get(u) for u in range(k,k+900,60)]
                if not all(minute):
                    first=None
                    continue
                if first is None:first=k
                segments[s,k]=first
                active=[r for r in minute if r[5]>0]
                if active:active_close[s,k]=D(str(active[-1][4]))
        statuses=Counter();rebuilt={}
        for t in range(begin+3*86400,end,300):
            if t%3600 not in (300,1200,2100):continue
            k=t-1200
            if any((s,k) not in active_close for s in ("BTCUSD","ETHUSD")):
                statuses["missing_source"]+=1
                continue
            pairs={}
            for s in ("BTCUSD","ETHUSD"):
                first=segments[s,k]
                current=[r for r in b["lots"][s] if first<=r[0]<=k and (r[5] is None or r[5]>k)]
                if len(current)!=2:continue
                old,new=sorted(current,key=lambda z:z[0])
                if not (old[0]<k==new[0] and old[2:4]==new[2:4]):continue
                if (old[1],new[1],old[2]) not in (("Long","AvgL",1),("Short","AvgS",-1)):continue
                pairs[s]=(old[:5],new[:5],first)
            if not pairs:
                statuses["no_qualifying_pair"]+=1
                continue
            if len({new[2] for old,new,first in pairs.values()})!=1:
                statuses["conflicting_pair"]+=1
                continue
            rebuilt[t]=pairs
        assert set(rebuilt)=={e["t"] for e in b["events"]}
        for e in b["events"]:
            assert rebuilt[e["t"]]=={s:(x["base"],x["add"],x["segment_start"]) for s,x in e["anchors"].items()}
            statuses["signal" if e["ok"] else "room_veto"]+=1
        assert dict(statuses)==b["counts"] and sum(statuses.values())==504
        for e in b["events"]:
            t=e["t"];start=t-1200;room=[]
            for s,q in e["anchors"].items():
                base,add=q["base"],q["add"];assert base[0]<start==add[0]
                assert [base[1],add[1]] in (["Long","AvgL"],["Short","AvgS"]) and base[2:4]==add[2:4]
                assert all(any(row[:5]==ref and (row[5] is None or row[5]>start) for row in b["lots"][s]) for ref in (base,add))
                m=[tape["demo"][s][u] for u in range(start,start+900,60)]
                price=D(str(next(r[4] for r in reversed(m) if r[5]>0)))
                quantity=D(str(base[3]))+D(str(add[3]))
                basis=sum(D(str(r[4]))*D(str(r[3])) for r in (base,add))/quantity
                assert price==D(q["p"]) and basis==D(q["basis"])
                gap=q["side"]*(basis-price);cost=(basis+price)*D(".001335");room.append((gap,cost))
                assert gap==D(q["room"]) and cost==D(q["stress_price"])
                origins+=1
            assert bool(e["ok"])==(all(g>0 for g,c in room) and any(g>c for g,c in room))
        for v,policy in b["models"]["gated"].items():
            touched=complete=0
            for event in (x for x in b["events"] if x["ok"]):
                for symbol,anchor in event["anchors"].items():
                    h=tape[v]["MARK:"+symbol]
                    path=[h.get(t) for t in range(event["t"],event["t"]+600,60)]
                    if not all(path):continue
                    complete+=1
                    basis=D(anchor["basis"])
                    touched+=any(D(str(r[2]))>=basis if anchor["side"]==1 else D(str(r[3]))<=basis for r in path)
            gating_marks[(label,v)]=(touched,complete)
            assert gating_marks[(label,v)]==(0,5 if label=="july" else 6)
            for a,models in policy["arms"].items():
                for r in models["events"]:
                    if r["standalone"]["status"]!="modeled":continue
                    t=r["t"];event=next(e for e in b["events"] if e["t"]==t);got=[]
                    for s,ds in event["sides"].items():
                        side=1 if a=="all_long" else ds*(-1 if a=="reversed" else 1)
                        kind,out=leg(tape[v],meta[v][s],s,t,side)
                        assert kind=="modeled";got.append(out);protected+=1
                    assert isclose(sum(x["net"] for x in got),r["standalone"]["net"],abs_tol=1e-9)
            for event,alt,r in zip([e for e in b["events"] if e["ok"]],policy["nearer_basis"],policy["arms"]["candidate"]["events"],strict=True):
                if alt["status"]!="modeled":continue
                t=event["t"]
                for s,q in event["anchors"].items():
                    bottom=min(D(str(tape[v]["MARK:"+s][k][3])) for k in range(t,t+600,60))
                    top=max(D(str(tape[v]["MARK:"+s][k][2])) for k in range(t,t+600,60))
                    hit=(top>=D(q["basis"])) if q["side"]>0 else (bottom<=D(q["basis"]))
                    assert hit==alt["touch"][s] and not hit
                assert isclose(alt["net"],r["standalone"]["net"],abs_tol=1e-9)
    return dict(named_origin_pairs=origins,protected_leg_checks=protected, gated_anchor_mark_touches_and_coverage=gating_marks)


if __name__=="__main__":print(verify())
