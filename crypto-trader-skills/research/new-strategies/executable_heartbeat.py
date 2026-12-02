"""Matched-clock sensitivity using sealed native Delta ob_l1 publications only.

Source: https://docs.delta.exchange/#ob_l1 . Delta's documented maximum publish
interval for unchanged L1 data is five seconds. This diagnostic uses the
archived lts (last book update), ts (publication) and local receipt separately.
"""
import argparse
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

from executable_ceiling import AGE, HOLD, US, SYMBOLS, PRODUCTS, Archive, Tape, grid, score, summarize

REF=Path(__file__).with_name("executable_ceiling.json")
PUBLIC=Path("F:/Trade-research-scratch/triad-forward/microtape")
DOC="https://docs.delta.exchange/#ob_l1"


def last_use(row, prior, high_update, high_pub, end):
    """A quote may age across the 3s update threshold only with prior corroboration."""
    r,e,p,_,bid,bs,ask,az=row
    fields=tuple(D(str(x)) for x in (bid,bs,ask,az))
    ordered=high_update<=e<=p<=r and high_pub<p
    valid=ordered and r-p<=AGE and r-e<=15*US and 0<fields[0]<=fields[2] and min(fields[1],fields[3])>=3
    if not valid:
        return r-1,None
    strict=min(r+AGE,e+AGE,p+AGE,end)
    extended=strict
    if prior is not None:
        rr,old_e,pp,previous=prior
        if rr<r and old_e<=e and pp<p and fields==previous:
            # Both messages must still meet the publication and local receipt
            # budget at the *decision*, independently of any future message.
            extended=max(strict,min(r+AGE,p+AGE,e+15*US,rr+AGE,pp+AGE,old_e+15*US,end))
    return extended,(r,e,p,fields)


def load_native(root,reference):
    strict,confirmed=Tape(),Tape()
    manifest={};records=Counter();cover=[]
    for run,chunks in sorted(reference["sources"].items()):
        if not run.startswith("run-"):continue
        directory=root/run
        h=json.loads((directory/"status.json").read_bytes())
        if h["source"]!="wss://socket-ind-pub.testnet.deltaex.org":raise ValueError("Wrong venue")
        ar=Archive(directory)
        if ar.chunks[:len(chunks)]!=chunks or not chunks:raise ValueError("Prior sealed capture mismatch")
        top=ar.ranges[len(chunks)-1][1]
        manifest[run]=chunks
        cover.append((ar,top))
        for s in SYMBOLS:
            prev=None;session=None;high_e=high_p=0
            for idx,row in enumerate(ar.books[s]):
                r,e,p,_,b,bs,a,az=row
                if r>=top:break
                current=next((z for z in ar.sessions["ob_l1",s] if z[0]<=r<=z[1]),None)
                if current!=session:
                    session=current;prev=None;high_e=high_p=0
                end=min(current[1],top-1) if current else r-1
                strict.add(s,r,e,p,b,a,bs,az,run,end)
                confirmed.add(s,r,e,p,b,a,bs,az,run,end)
                collision=((idx>0 and ar.books[s][idx-1][0]==r) or
                    (idx+1<len(ar.books[s]) and ar.books[s][idx+1][0]==r))
                if collision or not current:
                    valid_to,prev=r-1,None
                else:
                    if prev and ar.coverage(s,"ob_l1",prev[0],r):
                        prev=None
                    valid_to,prev=last_use(row,prev,high_e,high_p,end)
                old=confirmed.books[s][r]
                confirmed.books[s][r]=(*old[:6],valid_to)
                if e<=p<=r:high_e,high_p=max(e,high_e),max(p,high_p)
                records["native_frames"]+=1
                records["older_frames_usable_on_receipt"]+=int(r-e>AGE and valid_to>=r)
            strict.seal();confirmed.seal()
    return strict,confirmed,cover,manifest,dict(records)


def uninterrupted(cover,t):
    return any(t+HOLD<top and all(not ar.coverage(s,"ob_l1",t,t+HOLD) for s in SYMBOLS)
               for ar,top in cover)


def selection(tape,clocks,products):
    if not clocks:return {"clocks":0}
    net={k:[] for k in ("LLLL","SSSS","oracle")}
    adverse_mid=[]
    for t in clocks:
        entry,exit_=tape.at(t),tape.at(t+HOLD)
        metrics=score(entry,exit_,products)
        for k in net:net[k].append(max(v[0] for v in metrics.values()) if k=="oracle" else metrics[k][0])
        # Movement against a fixed long leg, measured at the recorded deadline.
        adverse_mid.append(sum(max(D(0),(sum(entry[s])-sum(exit_[s]))/2)
                               *3*D(products[s]["contract_value"]) for s in SYMBOLS))
    return dict(clocks=len(clocks),mean_long_adverse_mid_usd=float(sum(adverse_mid)/len(clocks)),
                benchmarks={k:dict(positive=sum(x>0 for x in v),mean_net_usd=float(sum(v)/len(v)))
                            for k,v in net.items()})


def run(root,reference):
    baseline=json.loads(reference.read_bytes())
    products=json.loads(PRODUCTS.read_bytes())["products"]
    if sha256(PRODUCTS.read_bytes()).hexdigest()!=baseline["products_sha256"]:raise ValueError("Product terms changed")
    strict,heartbeat,cover,man,rec=load_native(root,baseline)
    results={}
    for name,step in [("utc_5m",300),("nonoverlap_utc_10m",600),("overlapping_utc_1s",1)]:
        ts=grid(strict,step*US)
        clocks=[t for t in ts if uninterrupted(cover,t)]
        def paired(tape):
            return {t for t in clocks if t%(3600*US) and t//(3600*US)==(t+HOLD)//(3600*US)
                    and tape.at(t) and tape.at(t+HOLD)}
        a,b=paired(strict),paired(heartbeat)
        results[name]=dict(strict=summarize(strict,clocks,products,name=="utc_5m"),
            confirmed_publication=summarize(heartbeat,clocks,products,name=="utc_5m"),
            same_cohort=selection(heartbeat,sorted(a&b),products),
            added=selection(heartbeat,sorted(b-a),products),strict_only=selection(strict,sorted(a-b),products))
    return dict(source=DOC,archive=man,records=rec,results=results,fee_per_side=baseline["fee_per_side"],
        older_update_cap_seconds=15,latest_and_previous_receipt_and_publication_age_cap_seconds=3,
        quantities="Three contracts per asset, both BBO sides, unchanged price and size",
        limitations="Displayed quotes at fixed clocks. No measured order, fill, latency, realized cost, intrahold drawdown or private execution. Overlapping seconds describe a single short capture.")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--archive",type=Path,default=PUBLIC)
    ap.add_argument("--reference",type=Path,default=REF);ap.add_argument("--out",type=Path)
    args=ap.parse_args();text=json.dumps(run(args.archive,args.reference),sort_keys=True,indent=2,allow_nan=False)
    if args.out:args.out.write_text(text+"\n",encoding="utf-8")
    else:print(text)
