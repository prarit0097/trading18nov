"""Reprice the 62 registered testnet-selected signals on production and native candles."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

import alt_public_capture as public
from basket_replay import SYMBOLS
from crosslead_v2 import endpoints
from lag_response import trial
from peer_public_capture import source_job
from shock_recovery import indexed

ROOT=Path(__file__).resolve().parent;CASH=D("136.80")
PROTOCOL="e673b5026af95c4e1ec35cd720748dd959d2dda796c7783be4d1b5448253ca21"
NATIVE_PACK=ROOT/"r6_clock_history_inputs.json.gz";NATIVE_OUT=ROOT/"r6_clock_history_results.json"
MARKET=ROOT/"r6_session_transport_inputs.json.gz";OUT=ROOT/"r6_session_transport_results.json.gz"
CACHE=Path("F:/Trade-research-scratch/r6-session-transport");NAMES=(*SYMBOLS,*("MARK:"+s for s in SYMBOLS))


def digest(p):return sha256(p.read_bytes()).hexdigest()


def load(path):
    b=path.read_bytes()
    return json.loads(gzip.decompress(b) if path.suffix==".gz" else b)


def write(path,doc):
    buf=json.dumps(doc,allow_nan=False,sort_keys=True,separators=(",",":")).encode()
    if path.exists():assert gzip.decompress(path.read_bytes())==buf
    else:path.write_bytes(gzip.compress(buf,mtime=0))


def signals():
    assert digest(NATIVE_OUT)=="3f515698c90de7f11c451a87c7c903e7d44f70988230f9c4aec5cf7ef28da3bf"
    assert digest(NATIVE_PACK)=="85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e"
    assert sha256((ROOT/"r6_session_transport_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    picked=load(NATIVE_OUT)["signals"]
    assert len(picked)==62 and [r["t"] for r in picked]==sorted({r["t"] for r in picked})
    return picked


def capture(picked):
    CACHE.mkdir(parents=True,exist_ok=True);public.CACHE=CACHE
    stamps=defaultdict(set)
    for e in picked:
        for ts in range(e["t"]-60,e["t"]+601,60):stamps[ts//86400].add(ts)
    jobs=[(s,"1m",stamps[day]) for day in sorted(stamps) for s in NAMES]
    with ThreadPoolExecutor(6) as pool:pro=list(pool.map(source_job,jobs))
    specs=load(ROOT/"shock_recovery_inputs.json.gz")
    write(MARKET,dict(protocol=PROTOCOL,native_pack_sha256=digest(NATIVE_PACK),registry_sha256=digest(NATIVE_OUT),
                production_products=specs["production_products"],product_receipts=specs["production_product_receipts"],production=pro))


def attempt(t,sides,history,products,cash,loss):
    out=trial(t,history,products,sides,cash,loss)
    if "models" in out:out["model"]=out.pop("models")["candidate"]
    return out


def summarize(events):
    complete=[e["model"] for e in events if e["status"]=="settled"]
    return dict(offers=len(events),statuses=Counter(e["status"] for e in events),settled=len(complete),
       wins=sum(r["net"]>0 for r in complete),
       **{k:sum(r[k] for r in complete) if complete else None for k in ("gross","fee","drag","net","stress")})


def pairing(left,right):
    rows=[(a["model"]["net"],b["model"]["net"]) for a,b in zip(left,right) if a["status"]==b["status"]=="settled"]
    return dict(matched=len(rows),left_net=sum(v[0] for v in rows) if rows else None,right_net=sum(v[1] for v in rows) if rows else None,
                left_wins=sum(v[0]>0 for v in rows),right_wins=sum(v[1]>0 for v in rows))


def model(picked,history,meta,policy):
    cash=peak=CASH;daily=defaultdict(D);dd=D(0);suspended=False;end=0
    always=[];walk=[];marks=[]
    for event in picked:
        t=event["t"];sides=event["sides"]
        direction={"candidate":sides,"reverse":{s:-v for s,v in sides.items()},"long":dict.fromkeys(SYMBOLS,1)}[policy]
        marks.append(endpoints(history,meta,t,direction))
        a=attempt(t,direction,history,meta,CASH,D(0));always.append(a)
        prior=daily[(t+19800)//86400]
        if suspended:b=dict(status="suspended")
        elif t<end:b=dict(status="overlap")
        else:b=a if cash==CASH and not prior else attempt(t,direction,history,meta,cash,prior)
        walk.append(b)
        if b["status"]=="unknown_exit":suspended=True
        if b["status"]=="settled":
            q=b["model"];cash+=D(str(q["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            end=max(r["exit_evidence_clock"] for r in q["legs"].values())
            for r in q["legs"].values():
                daily[(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
    money=summarize(walk);money.update(terminal_net=None if suspended else float(cash-CASH),terminal_dd=None if suspended else float(dd),
                                      observed_dd=float(dd) if money["settled"] else None)
    xs=[x for x in marks if x is not None]
    return dict(standalone=always,chronological=walk,mark_endpoints=marks,
                summary=dict(standalone=summarize(always),chronological=money,mark_endpoints=dict(known=len(xs),wins=sum(x>0 for x in xs),
                             net=sum(xs) if xs else None)))


def run():
    picked=signals()
    if "--capture" in sys.argv:capture(picked)
    packed=load(MARKET);native=load(NATIVE_PACK)
    assert packed["protocol"]==PROTOCOL and packed["registry_sha256"]==digest(NATIVE_OUT) and packed["native_pack_sha256"]==digest(NATIVE_PACK)
    p=defaultdict(list);n=defaultdict(list)
    for src in packed["production"]:p[src["symbol"]].extend(src["rows"])
    for d in native["dates"].values():
        for s,rr in d["minute"].items():n[s].extend(rr)
    out=dict(protocol=PROTOCOL,market_sha256=digest(MARKET),signals=[{k:r[k] for k in ("t","day","session","sides")} for r in picked],venues={},orders=0)
    for venue,raw,meta in (("demo",n,native["products"]),("production",p,packed["production_products"])):
        assert all(len(rs)==len({r[0] for r in rs}) for rs in raw.values())
        history=indexed(raw);policy={k:model(picked,history,meta,k) for k in ("candidate","reverse","long")}
        if venue=="demo":
            for e,q in zip(picked,policy["candidate"]["standalone"]):
                assert e["standalone"]["status"]==q["status"]
                if q["status"]=="settled":assert q["model"]==e["standalone"]["models"]["candidate"]
        controls={period:{k:pairing(policy["candidate"][period],policy[k][period]) for k in ("reverse","long")} for period in ("standalone","chronological")}
        out["venues"][venue]=dict(policies=policy,paired_controls=controls)
        print(venue,policy["candidate"]["summary"],flush=True)
    out["matched_across_venues"]={key:pairing(out["venues"]["production"]["policies"]["candidate"][key],out["venues"]["demo"]["policies"]["candidate"][key]) for key in ("standalone","chronological")}
    write(OUT,out)


if __name__=="__main__":run()
