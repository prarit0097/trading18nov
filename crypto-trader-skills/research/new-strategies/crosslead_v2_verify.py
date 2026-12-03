"""Build portable decision evidence and independently check every registered forecast."""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from math import isclose
from statistics import median

from crosslead_v2 import BLOCKS, ROOT, SYMBOLS, FEE, DRAG, load
from crosslead_v2_capture import PROTOCOL, freeze_ok

BUNDLE=ROOT/"crosslead_v2_evidence.json.gz"
RESULT=ROOT/"crosslead_v2_results.json"


def build():
    manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    saved=json.loads(RESULT.read_bytes())
    blocks={}
    for k,(a,b) in BLOCKS.items():
        tape=load(k,manifest)
        triggers={r["t"] for r in saved["blocks"][k]["events"]}
        rows=[]
        for t in range(a,b-600,60):
            if t%3600 not in (300,1200,2100): continue
            grouped={}
            for s in SYMBOLS:
                blocks5=[]
                for left in range(t-2160,t-60,300):
                    bars=[tape["BIN:"+s].get(u) for u in range(left,left+300,60)]
                    if any(r is None for r in bars):
                        blocks5.append(None);continue
                    assert all(left<=r[0]<left+300 and r[0]+60<=t-60 for r in bars)
                    blocks5.append([bars[0][1],bars[-1][2],sum(r[3] for r in bars),sum(r[4] for r in bars)])
                grouped[s]=blocks5
            item=dict(t=t,external_5m=grouped)
            if t in triggers:
                item["delta"]={p+s:[tape[p+s][u] for u in range(t-60,t+601,60) if u in tape[p+s]]
                               for p in ("","MARK:") for s in SYMBOLS}
            rows.append(item)
        blocks[k]=rows
    payload=dict(protocol=PROTOCOL,blocks=blocks)
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if BUNDLE.exists() and gzip.decompress(BUNDLE.read_bytes())!=raw:
        raise ValueError("Portable evidence differs")
    if not BUNDLE.exists(): BUNDLE.write_bytes(gzip.compress(raw,mtime=0))


def validate():
    freeze_ok()
    saved=json.loads(RESULT.read_bytes())
    portable=json.loads(gzip.decompress(BUNDLE.read_bytes()))
    assert portable["protocol"]==saved["protocol_sha256"]==PROTOCOL
    for name,rows in portable["blocks"].items():
        recorded=saved["blocks"][name]
        events={r["t"]:r for r in recorded["events"]}
        matches=Counter()
        for row in rows:
            t=row["t"];expected={}; absorbed=set()
            for s,periods in row["external_5m"].items():
                if None in periods or any(v[2]<=0 for v in periods):break
                o,c,q,b=periods[-1]
                ratios=[abs(2*v[3]/v[2]-1) for v in periods[:-1]]
                ratio=2*b/q-1
                expected[s]= 1 if ratio<0 else -1 if ratio>0 else 0
                if abs(ratio)>=max(.10,median(ratios)) and q>=median(v[2] for v in periods[:-1]) and (c-o)*ratio<=0:
                    absorbed.add(s)
            qualifies=(len(expected)==4 and 0 not in expected.values() and len(absorbed)>=2
                       and bool(absorbed.intersection({"SOLUSD","BTCUSD"})))
            assert (t in events)==qualifies
            if not qualifies:continue
            event=events[t];matches["signals"]+=1
            assert expected==event["sides"]
            if event["status"]!="settled":continue
            values=[]
            for s,leg in event["candidate"]["legs"].items():
                assert leg["status"]=="modeled" and t<leg["exit_evidence_clock"]<=t+600
                live=[x for x in row["delta"][s] if x["time"]==t and x["volume"]>0]
                assert len(live)==1 and live[0]["open"]==leg["entry"]
                qty={"BTCUSD":.003,"ETHUSD":.03,"SOLUSD":3,"XRPUSD":3}[s]
                dollars=(leg["exit"]-leg["entry"])*qty*expected[s]
                cost=(leg["exit"]+leg["entry"])*qty*float(FEE+DRAG)
                assert isclose(dollars-cost,leg["net"],abs_tol=1e-9)
                values.append(dollars-cost)
            net=sum(values); assert isclose(net,event["candidate"]["net"],abs_tol=1e-9)
            matches["settled"]+=1;matches["wins"]+=int(net>0)
        assert len(rows)==recorded["counts"]["scheduled"] and len(events)==matches["signals"]
        assert matches["settled"]==recorded["known_settled"]["settled"] and matches["wins"]==recorded["known_settled"]["wins"]
        print(name,len(rows),"decisions;",dict(matches))
    print("Portable evidence SHA256",sha256(BUNDLE.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("action",choices=("build","check"))
    if parser.parse_args().action=="build":build()
    validate()
