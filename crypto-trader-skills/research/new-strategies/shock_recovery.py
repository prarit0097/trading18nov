"""Test a four-coin common shock followed by cross-sectional recovery."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from pathlib import Path
from statistics import median
import gzip
import json
import sys

import alt_public_capture as public
from alt_anchor import CASH,date
from basket_replay import SYMBOLS
from crosslead_v2 import load,endpoints
from lag_response import clocks,trial
from peer_public_capture import source_job

ROOT=Path(__file__).resolve().parent
PACK=ROOT/"shock_recovery_inputs.json.gz"
PROTOCOL="ba7a07e71213d65f9a47f34c56a3dc57aff425bbb2ff798c21cde80aa4564a34"
BLOCKS=("nov11_20","nov22_dec01")
KEYS=("time","open","high","low","close","volume")


def classify(t,marks):
    ret={};ranks={}
    for s in SYMBOLS:
        series=marks["MARK:"+s]
        rows=[series.get(z) for z in range(t-1260,t-60,60)]
        if not all(rows):return "missing_input",None
        d=lambda r,k:D(str(r[k]))
        ret[s]=d(rows[14],"close")/d(rows[0],"open")-1
        lo=min(d(x,"low") for x in rows[15:]);hi=max(d(x,"high") for x in rows[15:])
        if hi==lo:return "flat_range",None
        ranks[s]=(d(rows[-1],"close")-lo)/(hi-lo)
    signs={s:(1 if x>D(".5") else -1) for s,x in ranks.items()}
    if any(x==D(".5") for x in ranks.values()) or sum(signs.values())!=0:return "unbalanced",None
    same=min(ret.values())>0 or max(ret.values())<0
    passed=same and median(abs(v) for v in ret.values())>D(".00178")
    return ("candidate" if passed else "no_shock"),signs


def indexed(raw):
    out=defaultdict(dict)
    for name,rows in raw.items():
        for a in rows:out[name][a[0]]=dict(zip(KEYS,a))
    return out


def cut(tape,minutes):return [[row[k] for k in KEYS] for u in sorted(minutes) if (row:=tape.get(u)) is not None]


def capture():
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    public.CACHE=Path("F:/Trade-research-scratch/shock_recovery")
    public.CACHE.mkdir(parents=True,exist_ok=True)
    demo=json.loads((ROOT/"rotation_five_receipts.json").read_bytes())["current_products"]
    prod={};product_refs={}
    for s in SYMBOLS:
        q,r=public.fetch("products/"+s)
        p={k:({"symbol":q[k]["symbol"]} if isinstance(demo[s][k],dict) else q[k]) for k in demo[s]}
        for k in ("symbol","contract_type","contract_value","notional_type","quoting_asset","underlying_asset","settling_asset"):
            assert p[k]==demo[s][k],(s,k)
        assert D(p["tick_size"])>0 and D(demo[s]["tick_size"])>0
        prod[s]=p;product_refs[s]=r
    periods={};names=(*SYMBOLS,*("MARK:"+s for s in SYMBOLS))
    for label in BLOCKS:
        tape=load(label,manifest);schedule=clocks(label);testmarks=set();delta_mins=set();days=defaultdict(set)
        for t in schedule:
            testmarks.update(range(t-1260,t-60,60))
            state,_=classify(t,tape)
            if state in ("candidate","no_shock"):testmarks.update((t,t+600))
            if state!="candidate":continue
            dates=range(t-60,t+601,60)
            delta_mins.update(dates);days[t//86400].update(dates)
        demo_series={s:cut(tape[s],delta_mins|testmarks if s.startswith("MARK:") else delta_mins) for s in names}
        tasks=[(s,"1m",vv) for vv in days.values() for s in names]
        with ThreadPoolExecutor(6) as pool:raw=list(pool.map(source_job,tasks))
        periods[label]=dict(schedule=schedule,demo=demo_series,production=raw,demo_manifest=manifest[label])
    doc=dict(protocol=PROTOCOL,demo_products={s:demo[s] for s in SYMBOLS},production_products=prod,
             production_product_receipts=product_refs,periods=periods)
    buf=gzip.compress(json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if PACK.exists():assert PACK.read_bytes()==buf
    else:PACK.write_bytes(buf)
    print(len(buf),public.digest(buf))


def summary(models):
    for k in ("gross","fee","drag","net","stress"):
        yield k,sum(row[k] for row in models) if models else None


def agg(events,field):
    rows=[r[field] for r in events];eligible=[r["models"] for r in rows if r["status"]=="settled"]
    reference={}
    for name in ("long","mirror"):
        paired=[r for r in eligible if r[name]["net"] is not None]
        reference[name]=dict(n=len(paired),candidate=sum(r["candidate"]["net"] for r in paired) if paired else None,
                             control=sum(r[name]["net"] for r in paired) if paired else None)
    vals=[r["candidate"] for r in eligible]
    return dict(counts=Counter(r["status"] for r in rows),n=len(vals),wins=sum(q["net"]>0 for q in vals),
                totals=dict(summary(vals)),paired=reference)


def endpoint_summary(values):
    priced=[v for v in values if v is not None]
    return dict(n=len(priced),wins=sum(q>0 for q in priced),net=sum(priced) if priced else None,mean=sum(priced)/len(priced) if priced else None)


def evaluate(tape,products,candidates):
    cash=peak=CASH;dd=D(0);loss=defaultdict(D);suspended=False;events=[]
    for t,side in candidates:
        ds=dict(candidate=side,long=dict.fromkeys(SYMBOLS,1),mirror={s:-sd for s,sd in side.items()})
        marks={k:endpoints(tape,products,t,v) for k,v in ds.items()}
        ref=trial(t,tape,products,side,CASH,D(0))
        account=dict(status="suspended") if suspended else trial(t,tape,products,side,cash,loss[date(t+19800)])
        if account["status"]=="unknown_exit":suspended=True
        if account["status"]=="settled":
            q=account["models"]["candidate"];cash+=D(str(q["net"]));peak=max(peak,cash);dd=max(dd,peak-cash)
            for leg in q["legs"].values():
                loss[date(leg["exit_evidence_clock"]+19800)]+=max(D(0),-D(str(leg["net"])))
        events.append(dict(t=t,sides=side,marks=marks,standalone=ref,account=account))
    account=agg(events,"account");account.update(terminal_net=None if suspended else float(cash-CASH),
        terminal_dd=None if suspended else float(dd),observed_dd=float(dd) if account["n"] else None)
    return dict(events=events,marks={k:endpoint_summary([e["marks"][k] for e in events]) for k in ("candidate","long","mirror")},
                standalone=agg(events,"standalone"),account=account)


def run():
    assert public.digest((ROOT/"shock_recovery_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTOCOL
    if "--capture" in sys.argv:capture()
    buf=PACK.read_bytes();doc=json.loads(gzip.decompress(buf));assert doc["protocol"]==PROTOCOL
    result=dict(sha256=public.digest(buf),protocol=PROTOCOL,blocks={},orders=0)
    for name,block in doc["periods"].items():
        a=indexed(block["demo"]);combined=defaultdict(list)
        for receipt in block["production"]:combined[receipt["symbol"]].extend(receipt["rows"])
        b=indexed(combined);events=[];reasons=Counter();baseline=[]
        for t in block["schedule"]:
            state,sides=classify(t,a);reasons[state]+=1
            if state=="candidate":events.append((t,sides))
            if state=="no_shock":baseline.append(endpoints(a,doc["demo_products"],t,sides))
        block_result=dict(reasons=reasons,no_shock_testnet_marks=endpoint_summary(baseline))
        for venue,tape in (("demo",a),("production",b)):
            s=evaluate(tape,doc[venue+"_products"],events);block_result[venue]=s
            print(name,venue,reasons,s["standalone"],s["marks"],s["account"]["counts"],block_result["no_shock_testnet_marks"])
        result["blocks"][name]=block_result
    (ROOT/"shock_recovery_results.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")


if __name__=="__main__":run()
