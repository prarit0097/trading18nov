"""Freeze public input reductions and replay the predeclared cross-coin return study."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import median
import gzip
import json

from account_edge_replay import alternatives, modeled
from basket_replay import CASH, PRODUCTS, SYMBOLS, plan, reserve
from crosslead_v2 import endpoints, load
from crosslead_v2_capture import BLOCKS, ROOT, listed

SPEC = "1fb135317f56c88f592249869fc6ba309cb0b033f02efcf54bd69d890f8b6e63"
INPUTS = ROOT / "lag_response_inputs.json.gz"
OUTPUT = ROOT / "lag_response_results.json"
KEYS = ("time", "open", "high", "low", "close", "volume")


def clocks(label):
    a,b=BLOCKS[label]
    return [t for t in range(a,b-600,300) if t%3600 in (300,1200,2100)]


def prediction(bars):
    if any(v is None for v in bars):
        return "missing_inputs", None
    residuals=[]
    for bar in bars:
        values=[log(c/o) for o,c in bar]
        center=sum(values)/4
        residuals.append([v-center for v in values])
    energy=lambda row:sum(v*v for v in row)/4
    denominator=sum(energy(r) for r in residuals[:10])
    if not denominator:
        return "zero_variance",None
    slope=sum(sum(x*y for x,y in zip(left,right))/4 for left,right in zip(residuals[:10],residuals[1:11]))/denominator
    forecasts=[slope*r for r in residuals[-1]]
    ordered=sorted(range(4),key=lambda i:forecasts[i])
    if slope==0 or forecasts[ordered[1]]==forecasts[ordered[2]]:
        return "rank_tie",None
    if energy(residuals[-1]) <= median(energy(r) for r in residuals[:-1]):
        return "dispersion",None
    return "signal",{s:(1 if i in ordered[-2:] else -1) for i,s in enumerate(SYMBOLS)}


def capture():
    manifest_path=ROOT/"crosslead_v2_manifest.json"
    manifest=json.loads(manifest_path.read_bytes())
    archive={"manifest_sha256":sha256(manifest_path.read_bytes()).hexdigest(),"blocks":{}}
    for label in ("nov11_20","nov22_dec01"):
        tape=load(label,manifest)
        groups={}
        for t in clocks(label):
            for a in range(t-3660,t-60,300):
                if a in groups:
                    continue
                ohlc=[]
                for s in SYMBOLS:
                    rows=[tape["BIN:"+s].get(k) for k in range(a,a+300,60)]
                    if any(r is None or min(r[1:4])<=0 for r in rows):
                        break
                    ohlc.append([rows[0][1],rows[-1][2]])
                groups[a]=ohlc if len(ohlc)==4 else None
        needed=set()
        for t in clocks(label):
            if prediction([groups[k] for k in range(t-3660,t-60,300)])[1] is not None:
                needed.update(range(t-60,t+660,60))
        series={s:[[tape[s][k][column] for column in KEYS] for k in sorted(needed) if k in tape[s]]
                for s in (*SYMBOLS,*("MARK:"+s for s in SYMBOLS))}
        archive["blocks"][label]={"external":groups,"delta":series}
    raw=json.dumps(archive,separators=(",",":"),allow_nan=False).encode()
    encoded=gzip.compress(raw,mtime=0)
    if INPUTS.exists() and gzip.decompress(INPUTS.read_bytes())!=raw:
        raise ValueError("Existing observations differ")
    if not INPUTS.exists(): INPUTS.write_bytes(encoded)


def trial(t,tape,products,sides,cash,used):
    previous={s:[tape[s].get(t-60)] for s in SYMBOLS}
    if any(not v[0] or v[0]["volume"]<=0 for v in previous.values()):
        return {"status":"inactive_prior"}
    proposal=plan(previous,sides,t,products,cash,used)
    if not proposal: return {"status":"planning_veto"}
    if any(not tape[s].get(t) or tape[s][t]["volume"]<3 for s in SYMBOLS):
        return {"status":"entry_insufficient"}
    px={s:Decimal(str(tape[s][t]["open"])) for s in SYMBOLS}
    margin=reserve(proposal[0],px,sides,products,cash,used)
    if margin is None: return {"status":"reserve_veto"}
    models={k:modeled(tape,products,t,ds) for k,ds in alternatives(sides).items()}
    status="settled" if models["candidate"]["net"] is not None else "unknown_exit"
    return {"status":status,"reserve":margin,"models":models}


def stats(values):
    known=[x for x in values if x is not None]
    return {"priced":len(known),"wins":sum(x>0 for x in known),"net":sum(known) if known else None}


def replay(label,source,products):
    groups={int(k):v for k,v in source["external"].items()}
    tape={s:{r[0]:dict(zip(KEYS,r)) for r in rows} for s,rows in source["delta"].items()}
    decisions=Counter(); events=[]; cash=CASH; loss=defaultdict(Decimal); suspended=False
    for t in clocks(label):
        status,ds=prediction([groups[k] for k in range(t-3660,t-60,300)])
        decisions[status]+=1
        if ds is None: continue
        marks={k:endpoints(tape,products,t,v) for k,v in alternatives(ds).items()}
        standalone=trial(t,tape,products,ds,CASH,Decimal(0))
        day=listed(t+19800)
        account={"status":"suspended"} if suspended else trial(t,tape,products,ds,cash,loss[day])
        if account["status"]=="unknown_exit": suspended=True
        if account["status"]=="settled":
            model=account["models"]["candidate"]
            cash+=Decimal(str(model["net"]))
            for leg in model["legs"].values():
                loss[listed(leg["exit_evidence_clock"]+19800)]+=max(Decimal(0),-Decimal(str(leg["net"])))
        events.append(dict(t=t,sides=ds,marks=marks,standalone=standalone,account=account))
    summary={}
    for key in ("account","standalone"):
        settlements=[r[key]["models"] for r in events if r[key]["status"]=="settled"]
        primary=[v["candidate"] for v in settlements]
        known=stats([v["net"] for v in primary])
        for k in ("gross","fee","drag","stress"):
            known[k]=sum(v[k] for v in primary) if primary else None
        pairs={}
        for k in ("long","mirror"):
            paired=[v for v in settlements if v[k]["net"] is not None]
            pairs[k]={p:stats([v[p]["net"] for v in paired]) for p in ("candidate",k)}
        summary[key]=dict(counts=Counter(r[key]["status"] for r in events),known=known,paired=pairs)
    summary["marks"]={k:stats([r["marks"][k] for r in events]) for k in ("candidate","long","mirror")}
    return dict(decisions=decisions,summary=summary,account_net=None if suspended else float(cash-CASH),events=events)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture",action="store_true")
    args=parser.parse_args()
    assert sha256((ROOT/"lag_response_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if args.capture: capture()
    raw=INPUTS.read_bytes()
    blocks=json.loads(gzip.decompress(raw))["blocks"]
    products=json.loads(PRODUCTS.read_bytes())["products"]
    output=dict(protocol=SPEC,source_sha256=sha256(raw).hexdigest(),orders=0,
                blocks={label:replay(label,data,products) for label,data in blocks.items()})
    OUTPUT.write_text(json.dumps(output,separators=(",",":"),allow_nan=False)+"\n",encoding="utf-8")
    for k,b in output["blocks"].items():
        print(k,b["decisions"],b["summary"])
