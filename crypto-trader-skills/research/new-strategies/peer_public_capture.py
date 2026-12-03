"""Build public-production observations for the original passive extension's fixed legs."""
import gzip
import hashlib
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import alt_public_capture
import passive_quotes
import passive_replay
from passive_extension import BLOCKS
from collect import utc
from round2 import PAIRS

ROOT=Path(__file__).resolve().parent
PROTO="c36c7794cd461fb55505da52351fd98383f7bbb73ca72dfbbe05d7c2a68d598b"
PACK=ROOT/"peer_public_inputs.json.gz"
CACHE=Path("F:/Trade-research-scratch/peer_public")


def digest(buf):
    return hashlib.sha256(buf).hexdigest()


def samples():
    saved=json.loads((ROOT/"passive_extension.json").read_bytes())
    archive=(ROOT/"delta-r3-extension.json.gz").read_bytes()
    assert digest(archive)==saved["source"]["sha256"]
    history=json.loads(gzip.decompress(archive));records=[]
    original_quote,original_exit=passive_quotes.quotes,passive_replay.outcome
    def isolated(*bars):return {"peer_dip_bid":original_quote(*bars)["peer_dip_bid"]}
    for n,a,b in BLOCKS:
        base=saved["blocks"][n];peer=base["rules"]["peer_dip_bid"]
        tape={s:{v['time']:v for v in vv} for s,vv in history[n].items()}
        names={id(rows):s for s,rows in tape.items()};unknown=[]
        def trace(rows,t,side,limit,tick):
            result=original_exit(rows,t,side,limit,tick)
            if result is None:unknown.append(dict(entry=t,decision=t-60,symbol=names[id(rows)],side=side,entry_price=limit))
            return result
        with patch.object(passive_quotes,"quotes",isolated),patch.object(passive_replay,"outcome",trace):
            replay=passive_replay.screen(tape,utc(a),utc(b))["peer_dip_bid"]
        assert replay["fills"]==peer["fills"] and len(unknown)==peer["counters"]["unresolved_exit"]
        for group,items in (("closed",peer["fills"]),("unresolved",unknown)):
            for row in items:
                s=row["symbol"];t=row["decision"];prior=tape[s][t-60]
                assert row["entry"]==t+60 and row["side"]==1
                records.append(dict(original=group,block=n,reference=prior["close"],reference_volume=prior["volume"],**row))
    assert len(records)==126
    return records


def source_job(job):
    symbol,resolution,stamps=job;start,end=min(stamps),max(stamps)
    assert (end-start)/(5 if resolution=="5s" else 60)<1440
    data,receipt=alt_public_capture.fetch("history/candles?"+urlencode(dict(symbol=symbol,resolution=resolution,start=start,end=end)))
    out=[]
    for q in data:
        if q["time"] not in stamps:continue
        assert 0<q["low"]<=min(q["open"],q["close"])<=max(q["open"],q["close"])<=q["high"]
        v=q.get("volume")
        if not symbol.startswith("MARK:"):assert v is not None and int(v)==v and v>=0
        out.append([q[k] for k in ("time","open","high","low","close")]+[v or 0])
    assert len(out)==len({v[0] for v in out})
    return dict(receipt,symbol=symbol,resolution=resolution,source_rows=len(data),rows=sorted(out))


def run():
    assert digest((ROOT/"peer_public_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTO
    CACHE.mkdir(exist_ok=True,parents=True)
    alt_public_capture.CACHE=CACHE
    sample_file=CACHE/"sample.json"
    if sample_file.exists():events=json.loads(sample_file.read_bytes())
    else:
        events=samples();sample_file.write_text(json.dumps(events),encoding="utf8")
    fields=("symbol","contract_type","contract_unit_currency","contract_value","notional_type","tick_size","underlying_asset","settling_asset","quoting_asset")
    products={};receipts={}
    for s in PAIRS:
        obj,receipt=alt_public_capture.fetch("products/"+s)
        products[s]={k:(obj[k]["symbol"] if isinstance(obj[k],dict) else obj[k]) for k in fields}
        receipts[s]=receipt
    grouped=defaultdict(set)
    for e in events:
        t=e["entry"];s=e["symbol"]
        for m in (s,"MARK:"+s):
            grouped[m,"1m",t//86400].update(range(t-120,t+601,60))
        if s in ("BTCUSD","ETHUSD"):
            grouped[s,"5s",t].update(range(t,t+60,5))
    jobs=[(s,r,t) for (s,r,_),t in grouped.items()]
    with ThreadPoolExecutor(6) as pool:obs=list(pool.map(source_job,jobs))
    out=dict(protocol=PROTO,source_results=digest((ROOT/"passive_extension.json").read_bytes().replace(b"\r\n",b"\n")),
             products=products,product_receipts=receipts,events=events,observations=obs)
    buf=gzip.compress(json.dumps(out,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if PACK.exists():assert PACK.read_bytes()==buf
    else:PACK.write_bytes(buf)
    print(len(events),len(obs),len(buf),digest(buf),flush=True)


if __name__=="__main__":run()
