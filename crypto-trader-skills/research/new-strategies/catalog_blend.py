"""Reconstruct two source strategies and simulate their frozen cross-sectional allocation."""
from collections import Counter,defaultdict,deque
from decimal import Decimal as D
from hashlib import sha256
import json

from account_edge_replay import modeled,units_of
from basket_replay import CASH,PRODUCTS,plan,reserve
from crosslead_v2 import endpoints
from crosslead_v2_capture import BLOCKS,listed
from family_transfer import ROOT,merged

SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
FIXED=dict(BTCUSD=-1,ETHUSD=-1,SOLUSD=1,XRPUSD=1)
PROTOCOL="8fd6b3583475de3a61b1672f238c6bc2d7c61d919d66a3a67857ca0c2f0a8575"


def freeze():
    assert sha256((ROOT/"catalog_blend_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL


def selection():
    group={}
    for name,count in (("fmz-round3-liquid-30m.json",46),("delta-pine-liquid-replay.json",338)):
        raw=(ROOT.parent/name).read_bytes(); byid=defaultdict(list)
        for r in json.loads(raw)["results"]:
            if r.get("interval")=="30m" and r["market"] in ("BTCUSDT","ETHUSDT"):
                byid[r["id"]].append(r)
        assert len(byid)==count
        chosen={i:rows for i,rows in byid.items() if len(rows)==4 and len({(r["market"],r["period"]) for r in rows})==4 and all(r["net"]>0 for r in rows)}
        assert set(chosen)==({3506} if count==46 else {3874})
        group[name]=dict(sha256=sha256(raw).hexdigest(),population=count,selected={i:[{k:r[k] for k in
                          ("id","market","period","trades","unsettled","net","source","source_sha256")} for r in rows] for i,rows in chosen.items()})
    return group


def bars30(tapes,prefix):
    output={}
    for s in SYMS:
        hist=tapes[prefix+s];stream={}
        for t in sorted(x for x in hist if x%1800==0):
            rr=[hist.get(u) for u in range(t,t+1800,60)]
            if any(q is None for q in rr):continue
            vol=sum(q["volume"] for q in rr)
            if not prefix and vol<=0:continue
            stream[t]=[rr[0]["open"],max(q["high"] for q in rr),min(q["low"] for q in rr),rr[-1]["close"],vol]
        output[s]=stream
    return output


def bear_score(bar,prior):
    o,h,l,c=bar[:4]
    if c<o:return h-l
    if c>o:return max((prior if prior>o else o)-l,h-c)
    upper=h-c;lower=c-l
    if upper>lower:return max(prior-o,h-l) if prior>o else h-l
    if upper<lower:return o-l
    return max(o-l,h-c) if prior<o else h-l


def states(stream):
    history=deque(maxlen=13);out={};last=None
    for t,bar in sorted(stream.items()):
        if t!=last:
            history.clear();bear=band=0;armed={d:[False]*5 for d in (-1,1)}
        last=t+1800;o,h,l,c=bar[:4]
        if history:
            value=bear_score(bar,history[-1][3])
            if value>10:bear=-1
            elif value<=1:bear=1
        history.append(bar)
        if len(history)<13:continue
        hist=list(history)
        tr=sum(max(n[1],p[3])-min(n[2],p[3]) for p,n in zip(hist,hist[1:]))/12
        base=sum(b[3] for b in hist[1:])/12
        if tr<=0:continue
        for side in (1,-1):
            for j,scale in enumerate((1,.236,.382,.5,.618)):
                threshold=base-side*tr*(.72*12*scale)
                if not armed[side][j]:
                    if side*(threshold-c)>0:band=side;armed[side][j]=True
                elif (l>base if side==1 else h<base):armed[side][j]=False
        if bear and band:out[t]=dict(bear=bear,band=band,rank=(base-c)/tr)
    return out


def propose(st,t):
    start=t-2100
    vote={s:st[s].get(start) for s in SYMS}
    if any(x is None for x in vote.values()):return "source_state_unavailable",None,None
    score={s:(q["bear"]+q["band"],q["rank"]) for s,q in vote.items()}
    order=sorted(score,key=score.get,reverse=True)
    if score[order[1]]==score[order[2]]:return "middle_tie",None,vote
    return "signal",{s:(1 if s in order[:2] else -1) for s in SYMS},vote


def sides(ds):
    return {"candidate":ds,"long":dict.fromkeys(SYMS,1),"mirror":{s:-v for s,v in ds.items()},"fixed":FIXED}


def trial(tapes,t,ds,products,cash,loss):
    history={s:[tapes[s].get(t-60)] for s in SYMS}
    if any(not x[0] or x[0]["volume"]<=0 for x in history.values()):return dict(status="inactive_planning_minute")
    p=plan(history,ds,t,products,cash,loss)
    if p is None:return dict(status="planning_veto")
    if any(t not in tapes[s] or tapes[s][t]["volume"]<3 for s in SYMS):return dict(status="insufficient_entry_minute")
    px={s:D(str(tapes[s][t]["open"])) for s in SYMS}
    bk=reserve(p[0],px,ds,products,cash,loss)
    if bk is None:return dict(status="opening_reserve_veto")
    models={name:modeled(tapes,products,t,vector) for name,vector in sides(ds).items()}
    return dict(status="modeled" if models["candidate"]["net"] is not None else "unresolved_exit",reserve=bk,models=models)


def metrics(rows,field):
    counts=Counter(r[field]["status"] for r in rows)
    closed=[r[field]["models"] for r in rows if r[field]["status"]=="modeled"]
    values={k:sum(m["candidate"][k] for m in closed) if closed else None for k in ("net","gross","fee","drag","stress")}
    paired={}
    for c in ("long","mirror","fixed"):
        subset=[m for m in closed if m[c]["net"] is not None]
        paired[c]=dict(n=len(subset),candidate=sum(v["candidate"]["net"] for v in subset) if subset else None,
                       control=sum(v[c]["net"] for v in subset) if subset else None)
    return dict(counts=counts,closed=len(closed),wins=sum(m["candidate"]["net"]>0 for m in closed),known=values,paired=paired)


def evaluate(tapes,start,end,prefix):
    products=json.loads(PRODUCTS.read_bytes())["products"]
    st={s:states(series) for s,series in bars30(tapes,prefix).items()}
    counts=Counter();groups=Counter();records=[];cash=CASH;loss=defaultdict(D);unknown=False
    for t in range(start,end-600,300):
        if t%3600 not in (300,2100):continue
        why,ds,f=propose(st,t);counts["scheduled"]+=1;counts[why]+=1
        if not ds:continue
        groups[",".join(s for s,d in ds.items() if d>0)]+=1
        independent=trial(tapes,t,ds,products,CASH,D(0));date=listed(t+19800)
        if unknown:acct=dict(status="suspended")
        else:
            acct=independent if cash==CASH and loss[date]==0 else trial(tapes,t,ds,products,cash,loss[date])
            if acct["status"]=="unresolved_exit":unknown=True
            elif acct["status"]=="modeled":
                m=acct["models"]["candidate"];cash+=D(str(m["net"]))
                for v in m["legs"].values():loss[listed(v["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(v["net"])))
        mark={k:endpoints(tapes,products,t,d) for k,d in sides(ds).items()}
        records.append(dict(t=t,ds=ds,source=f,mark=mark,standalone=independent,account=acct))
    marks={}
    for k in ("candidate","long","mirror","fixed"):
        vals=[r["mark"][k] for r in records if r["mark"][k] is not None]
        marks[k]=dict(n=len(vals),wins=sum(v>0 for v in vals),net=sum(vals) if vals else None)
    return dict(counts=counts,vectors=groups,marks=marks,account=metrics(records,"account"),standalone=metrics(records,"standalone"),
                terminal_account_net=None if unknown else float(cash-CASH),events=records)


def run():
    freeze();out=dict(protocol=PROTOCOL,selection=selection(),by_block={},orders=0)
    for label in ("nov11_20","nov22_dec01"):
        tapes=merged(label);out["by_block"][label]={}
        for key,pre in (("trade",""),("mark","MARK:")):
            res=evaluate(tapes,*BLOCKS[label],pre);out["by_block"][label][key]=res
            print(label,key,res["counts"],res["vectors"],res["account"],res["standalone"],flush=True)
    return out


if __name__=="__main__":
    import gzip
    buf=json.dumps(run(),allow_nan=False,separators=(",",":"),sort_keys=True).encode()
    (ROOT/"catalog_blend_results.json.gz").write_bytes(gzip.compress(buf,mtime=0))
