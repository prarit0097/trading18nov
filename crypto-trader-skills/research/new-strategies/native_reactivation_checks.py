"""Independent reconstruction from bar coordinates, wire digests, rational dollar moves and prior path audit."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from fractions import Fraction as F
import gzip
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import parse_qs,urlparse
import sys

from r6_session_transport_checks import inspect,matched

ROOT=Path(__file__).resolve().parent
SCRATCH=Path("F:/Trade-research-scratch/native-reactivation")
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
Q=dict(zip(SYMS,map(F,(".003",".03","3","3"))))
ALL=set(SYMS)|{"MARK:"+s for s in SYMS}


def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def key(p):return sha256(p.read_bytes()).hexdigest()


def verify_pages(files,venue,expected,raw):
    tape=defaultdict(dict);scope=defaultdict(set)
    for f in files:
        for s in read(f):
            parsed=urlparse(s["url"]);qry=parse_qs(parsed.query);coin=qry["symbol"][0]
            assert parsed.hostname==("api.india.delta.exchange" if venue=="production" else "cdn-ind.testnet.deltaex.org") and parsed.path=="/v2/history/candles"
            assert s["symbol"]==coin and coin in ALL and qry["resolution"]==[s["resolution"]]==["1m"]
            a,b=(int(qry[k][0]) for k in ("start","end"))
            stamps=set(range(a,b+1,60));assert not stamps&scope[coin];scope[coin].update(stamps)
            selected={r[0]:r for r in s["rows"]}
            assert len(selected)==len(s["rows"]) and selected.keys()<=stamps
            if raw:
                data=gzip.decompress((SCRATCH/venue/(sha256(s["url"].encode()).hexdigest()+".gz")).read_bytes())
                assert sha256(data).hexdigest()==s["response_sha256"]
                doc=json.loads(data);assert doc["success"] and len(doc["result"])==s["source_rows"]
                assert selected=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0] for r in doc["result"] if r["time"] in stamps}
            tape[coin].update(selected)
    assert all(scope[s]==expected for s in ALL)
    return tape


def verdict(t,rows):
    order=(t-180,t-120)
    if any(u not in rows[s] for s in SYMS for u in order):return "missing_native_activity",None
    zero={s for s in SYMS if rows[s][order[0]][5]==0}
    if len(zero)<2 or zero.isdisjoint(SYMS[-2:]):return "no_broad_lull",None
    if min(rows[s][order[1]][5] for s in SYMS)<3:return "no_full_resumption",None
    if any(t-240 not in rows["MARK:"+s] for s in SYMS):return "missing_prior_mark",None
    a={s:F(str(rows["MARK:"+s][t-240][4])) for s in SYMS}
    b={s:F(str(rows[s][t-120][4])) for s in SYMS}
    if all(b[s]>a[s] for s in zero):side=1
    elif all(b[s]<a[s] for s in zero):side=-1
    else:return "dormant_signs_disagree_or_flat",None
    A=sum(Q[s]*a[s] for s in SYMS);B=sum(Q[s]*b[s] for s in SYMS)
    dollars=(B-A)*side
    hurdle=(A+B)*F(89,100000)
    if dollars<=hurdle:return "repricing_below_cost",None
    signal=dict(t=t,sides=dict.fromkeys(SYMS,side),silent=[s for s in SYMS if s in zero],moved_dollars=dollars,cost_hurdle=hurdle)
    return ("signal" if t%3600 and t//3600==(t+600)//3600 else "funding_veto"),signal


def main(raw):
    r=ROOT/"native_reactivation_signals.json.gz";reg=read(r)
    out=read(ROOT/"native_reactivation_results.json.gz");meta=read(ROOT/"shock_recovery_inputs.json.gz")
    assert reg["product_sha256"]==key(ROOT/"shock_recovery_inputs.json.gz")
    assert reg["protocol"]==out["protocol"]==sha256((ROOT/"native_reactivation_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert out["orders"]==0 and out["signal_archive_sha256"]==key(r)
    for label,start in (("july","2026-07-11"),("august","2026-08-11"),("november","2026-11-22")):
        epoch=int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp());end=epoch+864000
        block=reg["blocks"][label]
        files=[ROOT/f"native_reactivation_{label}_demo_{j}.json.gz" for j in (1,2)]
        assert {f.name:key(f) for f in files}==block["sources"]
        demo=verify_pages(files,"demo",set(range(epoch,end,60)),raw)
        counts=Counter();found=defaultdict(list)
        for t in range(epoch+240,end-600,60):
            state,signal=verdict(t,demo);counts[state]+=1
            if signal:found[state].append(signal)
        assert counts==block["counts"] and sum(counts.values())==14386
        for state,field in (("funding_veto","funding"),("signal","signals")):
            for row,source in zip(found[state],block[field],strict=True):
                for f,s in source.items():
                    assert row[f]==(F(s) if f in ("moved_dollars","cost_hurdle") else s)
        e=found["signal"];prod=ROOT/f"native_reactivation_{label}_production.json.gz"
        result=out["blocks"][label];assert key(prod)==result["production_archive_sha256"]
        ts={u for row in e for u in range(row["t"]-60,row["t"]+601,60)}
        for venue,data in (("demo",demo),("production",verify_pages([prod],"production",ts,raw))):
            v=result["venues"][venue]
            for walk in (False,True):
                k="chronological" if walk else "standalone"
                pnl={arm:inspect(e,data,meta[venue+"_products"],v["policies"][arm],arm,walk) for arm in ("candidate","reverse","long")}
                for control in ("reverse","long"):matched(pnl["candidate"],pnl[control],v["matched"][k][control])
        print(label,sum(counts.values()),"clocks;",len(e),"classified signals; both execution venues independently replayed")


if __name__=="__main__":main("--raw" in sys.argv)
