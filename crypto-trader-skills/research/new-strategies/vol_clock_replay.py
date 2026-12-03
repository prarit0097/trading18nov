"""Independent slot replay of stored UDP samples, callback populations and coverage counts."""
import argparse
from collections import Counter
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
NSEC=10**9
MILLI=10**6
EPOCH=2208988800


def load(p):
    content=p.read_bytes()
    return json.loads(gzip.decompress(content) if p.suffix==".gz" else content)


def clock_bounds(record):
    try: rows=record["samples"]
    except KeyError:return None
    assert [s["server"] for s in rows]==["time.google.com","time.windows.com"]
    bounds=[]
    for sample in rows:
        if "reply" not in sample:return None
        raw=bytes.fromhex(sample["reply"]);assert len(raw)==48 and sha256(raw).hexdigest()==sample["response_sha256"]
        if raw[0]&7!=4 or (raw[0]>>3)&7 not in (3,4) or raw[0]>>6==3 or not 1<=raw[1]<=15:return None
        assert sample["origin"]==raw[24:32].hex()
        def seconds(i):return F(int.from_bytes(raw[i:i+8],"big"),2**32)-EPOCH
        sent=seconds(24);received=F.from_float(sample["received"])
        inbound,outbound=seconds(32),seconds(40)
        assert seconds(16)<=outbound and inbound<=outbound and outbound-inbound<=received-sent
        assert abs(received-sent-F.from_float(sample["elapsed"]))<=F(1,100)
        extra=(max(F(0),F(int.from_bytes(raw[4:8],"big",signed=True),131072))+
               F(int.from_bytes(raw[8:12],"big"),65536))
        bounds.append(((outbound-received-extra)*1000,(inbound-sent+extra)*1000))
    low=max(q[0] for q in bounds);high=min(q[1] for q in bounds)
    return None if low>high else (low,high)


def packet_status(r,win,bb):
    if bb is None or win is None:return "unknown"
    host=r["received_ms"];utc=r["publish_us"];one=F(1)
    dist=max(abs(F(e[0],MILLI)-host) for e in [win["begin"],win["finish"]])
    pad=one+(dist+one)/1999
    if F(utc,1000)-host<=bb[0]-pad:return "proven_order"
    if F(utc,1000)-host>bb[1]+pad+one:return "publication_after_callback"
    return "ambiguous_order"


def compare(slot,replacement):
    prefix="vol_clock_replacement" if replacement else "vol_clock"
    report=load(ROOT/f"{prefix}_{slot}_coverage.json")
    for name,d in report["inputs"].items():assert sha256((ROOT/name).read_bytes()).hexdigest()==d
    src=next(ROOT/n for n in report["inputs"] if n.endswith("_probes.json"))
    mark=next(ROOT/n for n in report["inputs"] if n.endswith("_marks.json.gz"))
    result=next(ROOT/n for n in report["inputs"] if "_path_" in n and n.endswith("_results.json.gz"))
    rest=set(report["inputs"])-{src.name,mark.name,result.name}
    assert len(rest)==1
    book=load(ROOT/rest.pop());feed=load(mark)["marks"];path=load(result);n=load(src)
    baseline=book["run"]["probes"]["entry"];bb=clock_bounds(baseline)
    schedule=n["source"]["schedule"][str(slot)]
    assert schedule==list(range(slot+15,slot+616,60))
    fresh={t:(q,clock_bounds(q)) for t in schedule if (q:=n["rounds"].get(str(t)))}
    beats=n["heartbeats"];anchor=book["run"]["start"]
    assert all(b[0]>a[0] and b[1]>a[1] for a,b in zip(beats,beats[1:]))
    def update(r):
        ms=r["received_ms"];t=ms*MILLI
        if n["terminal"]!="fixed_deadline" and t>=n["finish"][0]:return "unknown"
        eligible=[z for z in fresh if fresh[z][0]["finish"][0]<t]
        if not eligible:return "unknown"
        target=max(eligible);q,ranges=fresh[target]
        if not ranges:return "unknown"
        a,b=q["begin"],q["finish"]
        if not target*NSEC<=a[0]<=(target+2)*NSEC:return "unknown"
        if abs((a[0]-anchor[0])-(a[1]-anchor[1]))>2_000_000+abs(a[1]-anchor[1])/2000:return "unknown"
        neighborhood=[s for s in beats if a[0]<=s[0]<t]
        earlier=next((s for s in reversed(beats) if s[0]<t),None)
        if not earlier or t-earlier[0]>=3*NSEC:return "unknown"
        check=sorted([a,b,*neighborhood])
        for x,y in zip(check,check[1:]):
            wall=y[0]-x[0];mon=y[1]-x[1]
            if not (0<=mon<=3*NSEC and abs(mon-wall)<=2_000_000+mon/2000):return "unknown"
        return packet_status(r,q,ranges)
    for coin,summary in report["fixed"].items():
        rows=[r for r in feed if r["symbol"]==coin]
        slices={"fixed":[r for r in rows if slot*1000+30000<=r["received_ms"]<slot*1000+641000]}
        leg=path.get("legs",{}).get(coin,{})
        if leg.get("initial") and leg.get("final"):
            slices["protected"]=[r for r in rows if min(leg["initial"])<=r["observation_seq"]<=max(leg["final"])]
        else:assert report["protected"][coin] is None
        for scope,ss in slices.items():
            out=report[scope][coin]
            counts=Counter();base=Counter();minute=Counter()
            for r in ss:
                a=packet_status(r,baseline,bb) if baseline["finish"][0]<r["received_ms"]*MILLI else "unknown"
                b=update(r);base[a]+=1;minute[b]+=1;counts[a+" -> "+b]+=1
            assert (out["received"],out["entry_only"],out["minute_prior"],out["transition"])==(len(ss),base,minute,counts)
    print(slot, prefix, "verified original wire bounds and all packet classification transitions")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("slot",type=int);p.add_argument("--replacement",action="store_true")
    a=p.parse_args();compare(a.slot,a.replacement)
