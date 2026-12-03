"""Enumerate and corroborate public lending events. No portfolio data or model outcomes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path
import time

import requests

from lending_liquidation_capture import Chain
from lending_liquidation_checks import ASSETS, MEV, POOL, TOPIC, canonical, hashof, identity, padded, rpc
from seasonal_room import save

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"event_lending_chain.json.gz"
CACHE=Path("F:/Trade-research-scratch/event-lending-source")
INDEX="https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api"
DRPC="https://eth.drpc.org"
SPEC="d9c05e7deab86bd14cde0737aa46a9f7710a3b4f57032483a8483f975ddf6e66"
PERIODS=(("september","2026-09-01","2026-10-01"),("october","2026-10-01","2026-11-01"))
ADDRESS_TOPICS={padded(ASSETS[s]):s for s in ("USDC","USDT")}


def stamp(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())


def query_index(a,b):
    args={"module":"logs","action":"getLogs","fromBlock":a,"toBlock":b,"address":POOL,"topic0":TOPIC,"page":1,"offset":1000}
    key=hashof([INDEX,args]);path=CACHE/(key+".json")
    if path.exists():return json.loads(path.read_bytes())
    for retry in range(4):
        try:
            response=requests.get(INDEX,params=args,timeout=15);response.raise_for_status()
            doc=response.json();assert doc.get("status") in ("0","1") and isinstance(doc.get("result"),list)
            if not doc["result"]:assert doc.get("message","").lower() in ("ok","no records found","no logs found")
            path.write_bytes(canonical(doc));return doc
        except (ValueError,AssertionError,requests.RequestException):
            if retry==3:raise
            time.sleep(2**retry)


def listing(task):
    source,a,b=task
    query={"address":POOL,"topics":[TOPIC],"fromBlock":hex(a),"toBlock":hex(b)}
    try:
        if source=="mev":
            records=rpc(MEV,"eth_getLogs",[query]);digest=hashof(records)
        else:
            doc=query_index(a,b);records=doc["result"];digest=hashof(doc)
        if len(records)>=1000:
            assert b>a
            mid=(a+b)//2
            return listing((source,a,mid))+listing((source,mid+1,b))
        for l in records:
            assert a<=int(l["blockNumber"],16)<=b and l["address"].lower()==POOL
            assert len(l["topics"])==4 and l["topics"][0]==TOPIC
            if source=="mev":assert l["removed"] is False
        return [(dict(start=a,end=b,count=len(records),sha256=digest),records)]
    except (ValueError,KeyError,AssertionError,requests.RequestException) as e:
        error=type(e).__name__+" "+str(e)[:160]
        (CACHE/("retry_"+hashof([source,a,b])+".json")).write_bytes(canonical(dict(start=a,end=b,source=source,error=error)))
        return [(dict(start=a,end=b,error=error),[])]


def full_listing(source,left,right):
    width=4000 if source=="mev" else 16000
    tasks=[(source,a,min(a+width-1,right)) for a in range(left,right+1,width)]
    # Previously failed wide requests are re-read as four smaller continuous ranges.
    if OUT.exists():
        blocks=json.loads(gzip.decompress(OUT.read_bytes()))["blocks"].values()
        saved,=[v["ranges"][source] for v in blocks if v["first"]["at"]["n"]==left]
        tasks=[(source,p["start"],p["end"]) for p in saved]
    else:
        prior_errors={r["start"] for file in CACHE.glob("*_coverage_gaps.json")
                      for r in json.loads(file.read_bytes()).get(source,[])}
        tasks=[]
        for a in range(left,right+1,width):
            b=min(a+width-1,right)
            stride=1000 if a in prior_errors else width
            tasks.extend((source,x,min(x+stride-1,b)) for x in range(a,b+1,stride))
    with ThreadPoolExecutor(3) as pool:pages=[pair for sub in pool.map(listing,tasks) for pair in sub]
    docs=[p[0] for p in pages];assert docs[0]["start"]==left and docs[-1]["end"]==right
    assert all(a["end"]+1==b["start"] for a,b in zip(docs,docs[1:]))
    mapping={}
    for page,records in pages:
        for r in records:
            k=identity(r);assert k not in mapping;mapping[k]=r
    return docs,mapping


def corroborate(log):
    n,index,tx=identity(log)
    now,later=(rpc(MEV,"eth_getBlockByNumber",[hex(i),False]) for i in (n,n+12))
    assert now["hash"]==log["blockHash"] and int(now["number"],16)==n and int(later["number"],16)==n+12
    origin,confirmation=int(now["timestamp"],16),int(later["timestamp"],16)
    assert confirmation>origin
    receipt=rpc(DRPC,"eth_getTransactionReceipt",[tx]);assert int(receipt["status"],16)==1
    assert receipt["transactionHash"]==tx and receipt["blockHash"]==log["blockHash"] and int(receipt["blockNumber"],16)==n
    e,=[x for x in receipt["logs"] if int(x["logIndex"],16)==index]
    assert e["address"].lower()==POOL and e["removed"] is False and e["topics"]==log["topics"] and e["data"]==log["data"]
    assert e["blockHash"]==log["blockHash"] and e["transactionHash"]==tx
    payload=e["data"][2:];assert len(payload)==256 and int(payload[128:152],16)==0 and int(payload[192:],16) in (0,1)
    for j,h in ((n,now),(n+12,later)):
        independent=rpc(DRPC,"eth_getBlockByNumber",[hex(j),False])
        assert all(h[k]==independent[k] for k in ("number","timestamp","hash","parentHash"))
    return dict(block=n,index=index,block_hash=now["hash"],transaction=tx,at=origin,confirmed=confirmation,
                confirm_hash=later["hash"],asset=ADDRESS_TOPICS[e["topics"][2]],debt=int(payload[:64],16),
                collateral=int(payload[64:128],16),receipt_sha256=hashof(receipt))


def period(name,start,end,bound,final):
    lo,hi=stamp(start),stamp(end)
    prefix=lo-3600
    # Earliest confirmation for an enrolled entry is lo-120. The preceding
    # 900-second sum excludes events at or before lo-1020.
    earliest=lo-1020
    while True:
        first=bound.bound(prefix,final)
        last_omitted=first["before"]
        latest_confirmation=bound.header(last_omitted["n"]+12)
        independent=rpc(MEV,"eth_getBlockByNumber",[hex(latest_confirmation["n"]),False])
        assert independent["hash"]==latest_confirmation["hash"] and int(independent["timestamp"],16)==latest_confirmation["ts"]
        if latest_confirmation["ts"]<=earliest:break
        prefix-=3600
    last=bound.bound(hi,final)
    left,right=first["at"]["n"],last["before"]["n"]
    with ThreadPoolExecutor(2) as pool:
        both=dict(zip(("mev","routescan"),pool.map(lambda s: full_listing(s,left,right),("mev","routescan"))))
    pages={k:v[0] for k,v in both.items()}
    failed={s:[p for p in d if "error" in p] for s,d in pages.items()}
    for s,rs in failed.items():
        if rs:
            (CACHE/(name+"_coverage_gaps.json")).write_bytes(canonical(failed))
            raise ValueError(f"{name} {s} incomplete. Missing pages {rs}")
    raw=both["mev"][1];indexed=both["routescan"][1]
    assert raw.keys()==indexed.keys()
    ids=set()
    for k,l in raw.items():
        assert l["topics"]==indexed[k]["topics"] and l["data"]==indexed[k]["data"]
        m=(l["blockHash"],k[1]);assert m not in ids;ids.add(m)
    selected=[v for k,v in sorted(raw.items()) if v["topics"][1]==padded(ASSETS["WETH"]) and v["topics"][2] in ADDRESS_TOPICS]
    with ThreadPoolExecutor(3) as pool:events=list(pool.map(corroborate,selected))
    for e in events:
        assert prefix<=e["at"]<hi and e["at"]==int(indexed[(e["block"],e["index"],e["transaction"])]["timeStamp"],16)
    result=dict(first=first,last=last,collection_start=prefix,period_start=lo,period_end=hi,
             prefix_proof=dict(last_omitted=last_omitted,latest_omitted_confirmation=latest_confirmation,
                               earliest_relevant_exclusive=earliest),
             ranges=pages,all_logs=len(raw),nonqualifying_assets=len(raw)-len(events),events=events)
    (CACHE/(name+"_verified.json")).write_bytes(canonical(result))
    print(name,"range counts",[(s,len(d)) for s,d in pages.items()],"all events",len(raw),
          "matching assets",len(selected),"debt assets",dict(Counter(e["asset"] for e in events)),flush=True)
    return result


def main():
    spec=ROOT/"event_lending_protocol.md"
    digest=sha256(spec.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert digest==SPEC,"Protocol changed; check enrollment against committed specification"
    CACHE.mkdir(exist_ok=True,parents=True)
    bound=Chain("drpc");final=bound.header("finalized")
    assert rpc(MEV,"eth_chainId",[])==bound.rpc("eth_chainId",[])=="0x1"
    out=dict(protocol=digest,sources={"mev":MEV,"routescan":INDEX,"canonical_receipts":DRPC},
             pool=POOL,signature=TOPIC,token_decimals={"WETH":18,"USDC":6,"USDT":6},blocks={})
    for label,start,end in PERIODS:
        out["blocks"][label]=period(label,start,end,bound,final)
    save(OUT,out)
    verify_manifest()


def verify_manifest():
    """Independently reopen the published source pack and summarize its complete range coverage."""
    source=json.loads(gzip.decompress(OUT.read_bytes()));assert source["protocol"]==SPEC
    summary={}
    for name,_,_ in PERIODS:
        record=source["blocks"][name];lo,hi=record["first"]["at"]["n"],record["last"]["before"]["n"]
        for boundary in ("first","last"):
            prev,nxt=record[boundary]["before"],record[boundary]["at"]
            assert nxt["n"]==prev["n"]+1 and nxt["parent"]==prev["hash"] and prev["ts"]<nxt["ts"]
        for src,pages in record["ranges"].items():
            assert all(a["end"]+1==b["start"] for a,b in zip(pages,pages[1:]))
            assert pages[0]["start"]==lo and pages[-1]["end"]==hi
            assert sum(p["count"] for p in pages)==record["all_logs"]
            assert all(len(p["sha256"])==64 and "error" not in p for p in pages)
        events=record["events"];proof=record["prefix_proof"]
        assert len(events)==len({(e["block_hash"],e["index"]) for e in events})
        assert record["nonqualifying_assets"]+len(events)==record["all_logs"]
        assert all(lo<=e["block"]<=hi and e["confirmed"]>e["at"] and e["asset"] in ("USDC","USDT") for e in events)
        assert proof["last_omitted"]["n"]==lo-1 and proof["latest_omitted_confirmation"]["n"]==lo+11
        headroom=proof["earliest_relevant_exclusive"]-proof["latest_omitted_confirmation"]["ts"];assert headroom>=0
        summary[name]=dict(blocks_inclusive=[lo,hi],range_counts={s:len(v) for s,v in record["ranges"].items()},
                           total_liquidations=record["all_logs"],selected_asset_events=len(events),
                           accounting={s:sum(e["debt"] for e in events if e["asset"]==s) for s in ("USDC","USDT")},
                           receipt_validated_events=len(events),unique_receipts=len({e["transaction"] for e in events}),
                           prefix_clearance_seconds=headroom,coverage_gaps=0,
                           event_sha256=hashof(events),public_range_sha256=hashof(record["ranges"]))
    manifest=dict(protocol_sha256=SPEC,archive_sha256=sha256(OUT.read_bytes()).hexdigest(),sources=source["sources"],blocks=summary)
    target=ROOT/"event_lending_chain_manifest.json";data=json.dumps(manifest,sort_keys=True,indent=2)+"\n"
    if target.exists():assert json.loads(target.read_bytes())==manifest
    else:target.write_text(data,encoding="utf-8")
    print(OUT.name,manifest["archive_sha256"],flush=True)


if __name__=="__main__":
    import sys
    if "--verify" in sys.argv:verify_manifest()
    else:main()
