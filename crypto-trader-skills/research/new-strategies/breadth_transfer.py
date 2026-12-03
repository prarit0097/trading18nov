"""Apply the registered breadth escape on November clocks using recorded production 5m features."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

import alt_public_capture as public
from breadth_gap import SPEC,SYMS,classify,endpoint
from calendar_impulse import evaluate,tape
from crosslead_v2 import load
from lag_response import clocks
from peer_public_capture import source_job
from shock_recovery import BLOCKS,ROOT,cut

PROTO="9bf78a29698b4e456bbe0890788102ab9daa579b6e4a3e4a0480d0c3f3253e31"
CACHE=Path("F:/Trade-research-scratch/breadth-transfer")
PACK=ROOT/"breadth_transfer_inputs.json.gz";RESULT=ROOT/"breadth_transfer_results.json.gz"


def hashfile(path):return sha256(path.read_bytes()).hexdigest()


def read(path):return json.loads(gzip.decompress(path.read_bytes()))


def seal(path,doc):
    data=json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if path.exists():assert gzip.decompress(path.read_bytes())==data
    else:path.write_bytes(gzip.compress(data,mtime=0))


def parallel(symbols,resolution,stamps):
    byday=defaultdict(set)
    for t in stamps:byday[t//86400].add(t)
    jobs=[(s,resolution,byday[day]) for day in sorted(byday) for s in symbols]
    with ThreadPoolExecutor(5) as pool:return list(pool.map(source_job,jobs))


def series(receipts):
    rows=defaultdict(list)
    for q in receipts:
        assert "https://api.india.delta.exchange/" in q["url"]
        rows[q["symbol"]].extend(q["rows"])
    return tape(rows)


def labels(features,units,scope):
    return [(t,classify(t,features,units)) for t in clocks(scope)]


def capture():
    public.CACHE=CACHE;CACHE.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    old=read(ROOT/"shock_recovery_inputs.json.gz")
    pack=dict(spec=PROTO,original_spec=SPEC,blocks={},products={v:old[v+"_products"] for v in ("production","demo")},
              production_product_receipts=old["production_product_receipts"])
    units={s:3*Decimal(meta["contract_value"]) for s,meta in pack["products"]["production"].items()}
    for label in BLOCKS:
        registered=clocks(label)
        features=parallel(SYMS,"5m",{t-d for t in registered for d in (600,900,1200)})
        complete=labels(series(features),units,label)
        selected={t for t,r in complete if r["state"]=="signal"}
        print(label,len(registered),"clocks",len(selected),"signals",flush=True)
        keep={u for t in selected for u in range(t-60,t+601,60)}
        names=(*SYMS,*("MARK:"+s for s in SYMS));demo=load(label,manifest)
        prod=parallel(names,"1m",keep)
        pack["blocks"][label]=dict(features=features,demo_manifest=manifest[label],
                                  demo={s:cut(demo[s],keep) for s in names},production=prod)
    seal(PACK,pack)


def replay(pack):
    assert pack["spec"]==PROTO and pack["original_spec"]==SPEC
    units={s:3*Decimal(meta["contract_value"]) for s,meta in pack["products"]["production"].items()}
    assert all(units[s]==3*Decimal(pack["products"]["demo"][s]["contract_value"]) for s in SYMS)
    out={}
    for label,block in pack["blocks"].items():
        choice=labels(series(block["features"]),units,label)
        selected=[(t,r["direction"]) for t,r in choice if r["state"]=="signal"]
        d=dict(choice)
        val=dict(decisions=choice,counts=Counter(r["state"] for _,r in choice),venues={})
        for v,history in (("demo",tape(block["demo"])),("production",series(block["production"]))):
            score=evaluate(selected,history,pack["products"][v]);obs={}
            for t,s in selected:obs[t]=endpoint(t,history,units,d[t]["largest"],s)
            measured=[r for r in obs.values() if r is not None]
            score.update(traded_endpoints=obs,traded_summary=dict(n=len(measured),wins=sum(r["net"]>0 for r in measured),
                leader_caught_up=sum(r["leader_in_predicted_direction"] for r in measured),
                leader_flat=sum(r["leader_flat"] for r in measured),net=sum(r["net"] for r in measured) if measured else None))
            val["venues"][v]=score
            print(label,v,score["standalone"]["candidate"],"sequential",score["account"]["terminal_net"],flush=True)
        out[label]=val
    return dict(protocol=PROTO,input_sha256=hashfile(PACK),blocks=out,orders=0)


if __name__=="__main__":
    for filename,expected in (("breadth_transfer_protocol.md",PROTO),("breadth_gap_protocol.md",SPEC)):
        assert sha256((ROOT/filename).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected
    if "--capture" in sys.argv:capture()
    seal(RESULT,replay(read(PACK)))
