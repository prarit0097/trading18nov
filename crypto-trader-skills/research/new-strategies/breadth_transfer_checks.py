"""Reclassify all November clocks with exact ratios and audit original public candle receipts."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from fractions import Fraction as F
from hashlib import sha256
import gzip
import json
from pathlib import Path

from btc_print_check_replay import match
from calendar_cash_checks import calc,compare
from crosslead_v2 import load

ROOT=Path(__file__).resolve().parent;CACHE=Path("F:/Trade-research-scratch/breadth-transfer")
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")


def rebuild(receipts,keys,resolution,original):
    data=defaultdict(dict)
    for entry in receipts:
        k=entry["symbol"];values={r[0]:r for r in entry["rows"]}
        assert len(values)==len(entry["rows"]) and set(values)<=keys and entry["resolution"]==resolution
        if original:
            raw=gzip.decompress((CACHE/(sha256(entry["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(raw).hexdigest()==entry["response_sha256"]
            source=json.loads(raw)["result"];assert len(source)==entry["source_rows"]
            kept={r["time"]:[r[p] for p in ("time","open","high","low","close")]+[r.get("volume") or 0] for r in source if r["time"] in keys}
            assert kept==values
        assert not values.keys()&data[k].keys();data[k].update(values)
    return data


def decision(t,feat,unit):
    changes={};dollars={}
    for s in SYMS:
        history=[feat[s].get(t-u) for u in (1200,900,600)]
        if any(r is None for r in history):return "missing",None,None
        if any(r[5]<3 for r in history):return "insufficient_volume",None,None
        old,cur=F(str(history[0][4])),F(str(history[2][4]))
        changes[s]=(cur-old)/old;dollars[s]=unit[s]*cur
    maximum=max(dollars.values());largest=[s for s in SYMS if dollars[s]==maximum]
    if len(largest)!=1:return "tied_largest",None,None
    big=largest[0];others=sorted(v for s,v in changes.items() if s!=big)
    if others[0]>0 and changes[big]<0:sign=1
    elif others[-1]<0 and changes[big]>0:sign=-1
    else:return "no_disagreement",big,None
    even=F(178,100000)*sum(dollars.values())
    return ("signal" if abs(others[1]-changes[big])*dollars[big]>even else "below_cost"),big,sign


def main(original=True):
    read=lambda n:json.loads(gzip.decompress((ROOT/n).read_bytes()))
    pack=read("breadth_transfer_inputs.json.gz");result=read("breadth_transfer_results.json.gz")
    assert sha256((ROOT/"breadth_transfer_inputs.json.gz").read_bytes()).hexdigest()==result["input_sha256"]
    assert pack["spec"]==result["protocol"]==sha256((ROOT/"breadth_transfer_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    units={s:3*F(pack["products"]["production"][s]["contract_value"]) for s in SYMS};summary={}
    for b,start in (("nov11_20","2026-11-11"),("nov22_dec01","2026-11-22")):
        p=pack["blocks"][b];official=result["blocks"][b];dt=int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
        times=[h+x for h in range(dt,dt+864000,3600) for x in (300,1200,2100)]
        required={t-z for t in times for z in (1200,900,600)}
        feat=rebuild(p["features"],required,"5m",original)
        assert set(feat)==set(SYMS)
        records=[];selected=[];counts=Counter()
        for t,archived in official["decisions"]:
            why,leader,sd=decision(t,feat,units);counts[why]+=1;records.append(t)
            assert why==archived["state"] and leader==archived.get("largest") and sd==archived.get("direction")
            if why=="signal":selected.append((t,sd))
        assert records==times and dict(counts)==official["counts"]
        wanted={u for t,sd in selected for u in range(t-60,t+601,60)}
        production=rebuild(p["production"],wanted,"1m",original)
        demo={s:{r[0]:r for r in rs} for s,rs in p["demo"].items()}
        if original:
            source=load(b,{b:p["demo_manifest"]})
            for s,rows in demo.items():
                assert set(rows)==wanted&source[s].keys()
                for t,r in rows.items():assert r==[source[s][t][k] for k in ("time","open","high","low","close","volume")]
        for venue,table in (("demo",demo),("production",production)):
            ref=official["venues"][venue];meta=pack["products"][venue];cap=Decimal("136.80")
            for model in ("candidate","long","reverse","account"):
                walking=model=="account"
                expected,settled,_=calc(selected,table,meta,cap,"candidate" if walking else model,walking)
                compare(expected,ref["account"] if walking else ref["standalone"][model])
            for t,sd in selected:
                outs=ref["traded_endpoints"][str(t)];pred=next(r for tt,r in official["decisions"] if tt==t)
                if any(u not in table[s] or table[s][u][5]<3 for s in SYMS for u in (t,t+600)):
                    assert outs is None;continue
                signed={s:sd*units[s]*(F(str(table[s][t+600][1]))-F(str(table[s][t][1]))) for s in SYMS}
                costs=F(89,100000)*sum(units[s]*(F(str(table[s][t+600][1]))+F(str(table[s][t][1]))) for s in SYMS)
                match(outs["net"],float(sum(signed.values())-costs))
                leader=signed[pred["largest"]];assert outs["leader_in_predicted_direction"]==(leader>0) and outs["leader_flat"]==(leader==0)
        summary[b]=dict(clocks=len(times),signals=len(selected),five_minute_source_pages=len(p["features"]),
               one_minute_production_pages=len(p["production"]),original_demo_archives=len(p["demo_manifest"]),
               five_minute_rows=sum(len(x) for x in feat.values()))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    import sys
    main("--portable" not in sys.argv)
