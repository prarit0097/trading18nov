"""Causal native reopening rule and two-venue protected path replay. No order calls."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import shutil

import alt_public_capture as transport
from basket_replay import SYMBOLS
from event_lending_model import clusters,utc_day
from peer_public_capture import source_job
from r6_session_transport import load,model,pairing
from seasonal_room import save
from shock_recovery import indexed

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/native-reactivation")
SPEC="ec1d2b65bcab450f8c91cf8311c51fda8030474118ef71f32acdbd5fc7c52169"
DAYS={"july":"2026-07-11","august":"2026-08-11","november":"2026-11-22"}
API={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
NAMES=(*SYMBOLS,*("MARK:"+s for s in SYMBOLS))
META=ROOT/"shock_recovery_inputs.json.gz"
DAY=86400
REG=ROOT/"native_reactivation_signals.json.gz"
OUT=ROOT/"native_reactivation_results.json.gz"


def digest(p):return sha256(p.read_bytes()).hexdigest()


def day0(k):return int(datetime.fromisoformat(DAYS[k]).replace(tzinfo=timezone.utc).timestamp())


def clocks(k):
    first=day0(k)
    return range(first+240,first+10*DAY-600,60)


def setup(venue):
    transport.CACHE=CACHE/venue;transport.CACHE.mkdir(exist_ok=True,parents=True);transport.API=API[venue]


def page(job):
    s,res,stamps=job
    key=transport.API+"history/candles?"+urlencode(dict(symbol=s,resolution=res,start=min(stamps),end=max(stamps)))
    filename=sha256(key.encode()).hexdigest()+".gz";dst=transport.CACHE/filename
    if not dst.exists():
        for alt in (CACHE.parent/"seasonal-room"/transport.CACHE.name,CACHE.parent/"event-lending-market"/transport.CACHE.name):
            f=alt/filename
            if f.is_file():shutil.copyfile(f,dst);break
    return source_job(job)


def collect(venue,groups):
    setup(venue)
    with ThreadPoolExecutor(5) as workers:
        return list(workers.map(page,[(s,"1m",g) for g in groups for s in NAMES]))


def source_files(period):
    return [ROOT/f"native_reactivation_{period}_demo_{j}.json.gz" for j in (1,2)]


def prepare():
    for k in DAYS:
        first=day0(k)
        for j,f in enumerate(source_files(k)):
            if f.exists():continue
            groups=[range(t,t+DAY,60) for t in range(first+5*j*DAY,first+(5*j+5)*DAY,DAY)]
            save(f,collect("demo",groups))
            print("sealed",f.name,f.stat().st_size,flush=True)


def dictionary(pages):
    raw=defaultdict(dict)
    for p in pages:
        rows={v[0]:v for v in p["rows"]};assert len(rows)==len(p["rows"])
        assert not raw[p["symbol"]].keys()&rows.keys()
        raw[p["symbol"]].update(rows)
    return raw


def classify(t,bars,units):
    before={s:bars[s].get(t-180) for s in SYMBOLS};after={s:bars[s].get(t-120) for s in SYMBOLS}
    if any(r is None for r in (*before.values(),*after.values())):return "missing_native_activity",None
    silent=[s for s in SYMBOLS if before[s][5]==0]
    if len(silent)<2 or not {"SOLUSD","XRPUSD"}.intersection(silent):return "no_broad_lull",None
    if any(r[5]<3 for r in after.values()):return "no_full_resumption",None
    ref={s:bars["MARK:"+s].get(t-240) for s in SYMBOLS}
    if any(r is None for r in ref.values()):return "missing_prior_mark",None
    new={s:D(str(r[4])) for s,r in after.items()};old={s:D(str(r[4])) for s,r in ref.items()}
    delta={s:new[s]-old[s] for s in SYMBOLS};signs={(d>0)-(d<0) for s,d in delta.items() if s in silent}
    if len(signs)!=1 or 0 in signs:return "dormant_signs_disagree_or_flat",None
    side=signs.pop()
    move=sum(side*units[s]*d for s,d in delta.items())
    fee=D(".00089")*sum(units[s]*(new[s]+old[s]) for s in SYMBOLS)
    if move<=fee:return "repricing_below_cost",None
    event=dict(t=t,sides=dict.fromkeys(SYMBOLS,side),silent=silent,moved_dollars=str(move),cost_hurdle=str(fee))
    if not 0<t%3600<3000:return "funding_veto",event
    return "signal",event


def enroll():
    meta=load(META)["demo_products"]
    units={s:3*D(meta[s]["contract_value"]) for s in SYMBOLS}
    result=dict(protocol=SPEC,product_sha256=digest(META),blocks={})
    for k in DAYS:
        files=source_files(k);bars=dictionary([p for f in files for p in load(f)])
        counts=Counter();signals=[];funding=[]
        for t in clocks(k):
            state,ev=classify(t,bars,units);counts[state]+=1
            if state=="signal":signals.append(ev)
            elif state=="funding_veto":funding.append(ev)
        result["blocks"][k]=dict(sources={f.name:digest(f) for f in files},counts=counts,signals=signals,funding=funding)
        print(k,counts,flush=True)
    save(REG,result)
    return result


def evaluate(reg,fetch):
    meta=load(META);out=dict(protocol=SPEC,signal_archive_sha256=digest(REG),blocks={},orders=0)
    for k,info in reg["blocks"].items():
        events=info["signals"]
        minutes={u for e in events for u in range(e["t"]-60,e["t"]+601,60)}
        prod=ROOT/f"native_reactivation_{k}_production.json.gz"
        if fetch and not prod.exists():save(prod,collect("production",clusters(minutes)))
        result=dict(offered_dates=sorted({utc_day(e["t"]) for e in events}),production_archive_sha256=digest(prod),venues={})
        out["blocks"][k]=result
        for v,files in (("demo",source_files(k)),("production",[prod])):
            rows=dictionary([p for f in files for p in load(f)])
            history=indexed({s:[bar for t,bar in vals.items() if t in minutes] for s,vals in rows.items()})
            p={a:model(events,history,meta[v+"_products"],a) for a in ("candidate","reverse","long")}
            result["venues"][v]=dict(policies=p,matched={m:{s:pairing(p["candidate"][m],p[s][m]) for s in ("reverse","long")} for m in ("standalone","chronological")})
            print(k,v,p["candidate"]["summary"],flush=True)
    save(OUT,out)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--capture",action="store_true");args=p.parse_args()
    assert sha256((ROOT/"native_reactivation_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if args.capture:prepare()
    evaluate(enroll(),args.capture)
