"""Independent Aave mainnet receipt, time coverage and Delta portfolio checks."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import time

import requests

from r6_session_transport_checks import inspect, matched
from seasonal_room_checks import SYMS, grid, raw_table, read
from vol_native_history_checks import PERIODS

ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/lending-liquidation")
AUDIT = Path("F:/Trade-research-scratch/lending-liquidation-audit")
RPC = "https://rpc.flashbots.net"
PUBLIC = "https://ethereum-rpc.publicnode.com"
MEV = "https://rpc.mevblocker.io"
POOL = "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"
ASSETS = {"WETH":"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
          "USDC":"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
          "USDT":"0xdac17f958d2ee523a2206206994597c13d831ec7"}
ABI = "LiquidationCall(address,address,address,uint256,uint256,address,bool)"
TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
REGISTRY = "https://raw.githubusercontent.com/aave-dao/aave-address-book/main/src/AaveV3Ethereum.sol"
INTERFACE = "https://raw.githubusercontent.com/aave/aave-v3-core/master/contracts/interfaces/IPool.sol"


def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":")).encode()


def hashof(v):
    return sha256(canonical(v)).hexdigest()


def rpc(url, method, params):
    key=hashof([url,method,params])
    path=AUDIT/(key+".json")
    if path.exists():return json.loads(path.read_bytes())
    for attempt in range(3):
        try:
            resp=requests.post(url,json={"jsonrpc":"2.0","id":1,"method":method,"params":params},timeout=15)
            resp.raise_for_status();out=resp.json()
            if "error" in out:raise ValueError(out["error"])
            value=out["result"]
            if value is None:raise ValueError("missing response")
            path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(canonical(value))
            return value
        except (ValueError,requests.RequestException):
            if attempt==2:raise
            time.sleep(2**attempt)


def registry():
    headers=requests.get(REGISTRY,timeout=15);headers.raise_for_status()
    interface=requests.get(INTERFACE,timeout=15);interface.raise_for_status()
    assert re.search(r"IPool\s+internal constant POOL\s*=\s*IPool\("+POOL+r"\)",headers.text,re.I)
    for symbol,address in ASSETS.items():
        assert re.search(r"\b"+symbol+"_UNDERLYING\\s*=\\s*"+address+";",headers.text,re.I)
        dec=int(re.search(r"\b"+symbol+"_DECIMALS\\s*=\\s*(\\d+);",headers.text).group(1))
        assert dec==(18 if symbol=="WETH" else 6)
        # A present finalized-block check independently corroborates the registry's declared units.
        result=rpc(PUBLIC,"eth_call",[{"to":address,"data":"0x313ce567"},"finalized"])
        assert int(result,16)==dec
    declaration=re.search(r"event\s+LiquidationCall\s*\((.*?)\);",interface.text,re.S).group(1)
    arguments=[x.strip().split() for x in declaration.split(",")]
    assert "LiquidationCall("+",".join(x[0] for x in arguments)+")"==ABI
    assert [k for k,x in enumerate(arguments) if "indexed" in x]==[0,1,2]
    assert rpc(PUBLIC,"web3_sha3",["0x"+ABI.encode().hex()])==TOPIC
    print("Official registry, interface, on-chain decimals 18/6/6 and event topic verified;",
          sha256(headers.content).hexdigest(),sha256(interface.content).hexdigest())


def padded(addr):
    return "0x"+addr[2:].rjust(64,"0")


def stored(provider,method,args):
    return json.loads((CACHE/provider/(hashof([method,args])+".json")).read_bytes())


def block_header(provider,n):
    h=stored(provider,"eth_getBlockByNumber",[hex(n),False])
    assert n==int(h["number"],16)
    return h


def raw_range(provider,page,with_receipts):
    filt={"fromBlock":hex(page["start"]),"toBlock":hex(page["end"]),"address":POOL,
          "topics":[TOPIC,padded(ASSETS["WETH"]),[padded(ASSETS[s]) for s in ("USDC","USDT")]]}
    logs=stored(provider,"eth_getLogs",[filt]);assert hashof(logs)==page["raw_sha256"]
    rebuilt=[]
    for entry in logs:
        block=int(entry["blockNumber"],16);index=int(entry["logIndex"],16)
        origin=block_header(provider,block);confirm=block_header(provider,block+12)
        assert page["start"]<=block<=page["end"] and entry["blockHash"]==origin["hash"]
        topic=entry["topics"];assert len(topic)==4 and topic[:2]==[TOPIC,padded(ASSETS["WETH"])]
        assert re.fullmatch(r"0x0{24}[0-9a-f]{40}",topic[3]) and entry["removed"] is False
        assert entry["address"].lower()==POOL
        symbol,=[s for s in ("USDT","USDC") if topic[2]==padded(ASSETS[s])]
        encoded=entry["data"][2:]
        assert len(encoded)==256 and int(encoded[128:152],16)==0 and int(encoded[192:],16) in (0,1)
        debt,collateral=(int(encoded[i:i+64],16) for i in (0,64))
        rebuilt.append(dict(block=block,index=index,block_hash=entry["blockHash"],at=int(origin["timestamp"],16),
                   confirmed=int(confirm["timestamp"],16),confirm_hash=confirm["hash"],asset=symbol,debt=debt,collateral=collateral))
        if with_receipts:
            receipt=rpc(RPC,"eth_getTransactionReceipt",[entry["transactionHash"]])
            assert int(receipt["status"],16)==1 and receipt["blockHash"]==entry["blockHash"]
            match,=[l for l in receipt["logs"] if int(l["logIndex"],16)==index]
            assert all(match[k]==entry[k] for k in ("data","topics","blockHash","transactionHash"))
            assert match["address"].lower()==POOL
    assert sorted(rebuilt,key=lambda v:(v["block"],v["index"]))==page["logs"]


def audit_events(pack,raw,with_receipts):
    assert pack["pool"]==POOL and pack["signature"]==TOPIC
    assert pack["protocol"]==sha256((ROOT/"lending_liquidation_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    per={}
    for label,_,date in PERIODS:
        clocks=grid(date);periods={}
        for name,provider in pack["receipts"].items():
            if label not in provider.get("blocks",{}):continue
            period=provider["blocks"][label]; pages=period["ranges"]
            for edge,epoch in (("first",clocks[0]-1200),("last",clocks[-1]-300)):
                l,r=period[edge]["before"],period[edge]["at"]
                assert r["n"]-l["n"]==1 and l["hash"]==r["parent"] and l["ts"]<epoch<=r["ts"]
            good=[p for p in pages if "error" not in p]
            blocks=[(p["start"],p["end"]) for p in good]
            complete=bool(blocks) and blocks[0][0]==period["first"]["at"]["n"] and blocks[-1][1]==period["last"]["before"]["n"] and all(l[1]+1==r[0] for l,r in zip(blocks,blocks[1:]))
            assert complete != period["incomplete"]
            logs=[l for p in good for l in p["logs"]]
            ids=[(e["block_hash"],e["index"]) for e in logs];assert len(ids)==len(set(ids))
            for page in good:
                if raw:raw_range(name,page,with_receipts)
            if complete:periods[name]=sorted(logs,key=lambda x:(x["block"],x["index"]))
        if len(periods)>1:
            assert all(e==next(iter(periods.values())) for e in periods.values())
        per[label]=(clocks,periods)
        print(label,"complete providers",list(periods),"events",len(next(iter(periods.values()),[])))
    return per


def range_snapshot(first_route):
    """Fetch a full, address-only/single-event-topic range, including non-WETH liquidations."""
    boundaries=first_route["receipts"]["drpc"]["blocks"]
    result={}
    for label,_,date in PERIODS:
        e=boundaries[label];left=e["first"]["at"]["n"];right=e["last"]["before"]["n"]
        pages=[(n,min(n+3999,right)) for n in range(left,right+1,4000)]
        def get(pair):
            a,b=pair
            query={"address":POOL,"topics":[TOPIC],"fromBlock":hex(a),"toBlock":hex(b)}
            rows=rpc(MEV,"eth_getLogs",[query])
            assert isinstance(rows,list) and len(rows)<1000
            for obs in rows:
                assert a<=int(obs["blockNumber"],16)<=b and obs["topics"][0]==TOPIC
                assert obs["address"].lower()==POOL and obs["removed"] is False
            return dict(start=a,end=b,count=len(rows),body_sha256=hashof(rows))
        with ThreadPoolExecutor(3) as pool:
            result[label]=list(pool.map(get,pages))
        print(label,"independent complete address+topic pages",len(pages),
              "all liquidations",sum(p["count"] for p in result[label]),flush=True)
    out=AUDIT/"independent_ranges.json";out.write_bytes(canonical(dict(url=MEV,blocks=result)))
    print("Independent full ranges fingerprint",sha256(out.read_bytes()).hexdigest(),flush=True)
    return result


def identity(e):
    return int(e["blockNumber"],16),int(e["logIndex"],16),e["transactionHash"].lower()


def audited_range_logs(label,first,archive,network):
    source=archive["blocks"][label]
    l,r=source["first"],source["last"]
    assert first["receipts"]["drpc"]["blocks"][label]["first"]==l
    assert first["receipts"]["drpc"]["blocks"][label]["last"]==r
    pages=source["ranges"];assert pages[0]["start"]==l["at"]["n"] and pages[-1]["end"]==r["before"]["n"]
    assert all(x["end"]+1==y["start"] for x,y in zip(pages,pages[1:]))
    listed={}
    for page in pages:
        a,b=page["start"],page["end"]
        query=dict(module="logs",action="getLogs",fromBlock=a,toBlock=b,address=POOL,topic0=TOPIC)
        page_raw=json.loads((CACHE/"blockscout"/(hashof(query)+".json")).read_bytes())
        assert hashof(page_raw)==page["sha256"] and len(page_raw["result"])==page["count"]<1000
        assert page_raw["status"]==("1" if page["count"] else "0")
        for log in page_raw["result"]:
            k=identity(log);assert k not in listed and a<=k[0]<=b;listed[k]=log
    assert len(listed)==source["all_logs"]
    obtained={}
    manifest=json.loads((AUDIT/"independent_ranges.json").read_bytes())
    assert manifest["url"]==MEV
    other=manifest["blocks"][label]
    assert other[0]["start"]==pages[0]["start"] and other[-1]["end"]==pages[-1]["end"]
    assert all(x["end"]+1==y["start"] for x,y in zip(other,other[1:]))
    for page in other:
        query={"address":POOL,"topics":[TOPIC],"fromBlock":hex(page["start"]),"toBlock":hex(page["end"])}
        p=AUDIT/(hashof([MEV,"eth_getLogs",[query]])+".json")
        rows=json.loads(p.read_bytes());assert hashof(rows)==page["body_sha256"] and len(rows)==page["count"]
        for log in rows:
            k=identity(log)
            assert k not in obtained and page["start"]<=k[0]<=page["end"] and log["removed"] is False
            obtained[k]=log
    assert obtained.keys()==listed.keys()
    chosen=[]
    for k,log in sorted(obtained.items()):
        indexed=log["topics"]
        assert indexed==listed[k]["topics"] and log["data"]==listed[k]["data"]
        assert indexed[0]==TOPIC and len(indexed)==4
        if indexed[1]!=padded(ASSETS["WETH"]) or indexed[2] not in (padded(ASSETS["USDC"]),padded(ASSETS["USDT"])):continue
        n,idx,tx=k
        now=block_header("drpc",n);twelfth=block_header("drpc",n+12)
        assert now["hash"]==log["blockHash"] and int(now["timestamp"],16)==int(listed[k]["timeStamp"],16)
        receipt=stored("drpc","eth_getTransactionReceipt",[tx])
        assert int(receipt["status"],16)==1 and receipt["blockHash"]==log["blockHash"] and int(receipt["blockNumber"],16)==n
        receipt_log,=[l for l in receipt["logs"] if identity(l)==k]
        assert receipt_log["removed"] is False and receipt_log["address"].lower()==POOL
        assert receipt_log["topics"]==indexed and receipt_log["data"]==log["data"]
        payload=log["data"][2:];assert len(payload)==256 and int(payload[192:],16) in (0,1) and int(payload[128:152],16)==0
        if network:
            # An independent canonical origin and twelfth subsequent header, by height.
            for height,header in ((n,now),(n+12,twelfth)):
                other_header=rpc(MEV,"eth_getBlockByNumber",[hex(height),False])
                assert all(header[key]==other_header[key] for key in ("hash","number","timestamp","parentHash"))
        chosen.append(dict(block=n,index=idx,block_hash=now["hash"],transaction=tx,at=int(now["timestamp"],16),
               confirmed=int(twelfth["timestamp"],16),confirm_hash=twelfth["hash"],
               asset="USDC" if indexed[2]==padded(ASSETS["USDC"]) else "USDT",
               debt=int(payload[:64],16),collateral=int(payload[64:128],16)))
    assert chosen==source["events"]
    print(label,"matched every event from two complete independent ranges",len(listed),
          "plus full dRPC transaction receipts for",len(chosen),"eligible asset events",flush=True)
    return chosen


def qualify(clock,events):
    in_window=[e for e in events if clock-1200<=e["at"]<clock-300]
    confirmed=[e for e in in_window if e["confirmed"]<=clock-60]
    assert len(confirmed)==len({(e["block_hash"],e["index"]) for e in confirmed})
    amount=sum(e["debt"] for e in confirmed)
    return amount>=100_000*10**6,amount,len(confirmed)


def export_independent(first):
    manifest=json.loads((AUDIT/"independent_ranges.json").read_bytes())
    portable={"protocol":first["protocol"],"source":MEV,"pool":POOL,"signature":TOPIC,"blocks":{}}
    for label,_,date in PERIODS:
        all_ids=set();events=[];pages=manifest["blocks"][label]
        boundary=first["receipts"]["drpc"]["blocks"][label]
        for pg in pages:
            q={"address":POOL,"topics":[TOPIC],"fromBlock":hex(pg["start"]),"toBlock":hex(pg["end"])}
            ls=rpc(MEV,"eth_getLogs",[q]);assert len(ls)==pg["count"] and hashof(ls)==pg["body_sha256"]
            for l in ls:
                n,idx,tx=identity(l);identity_key=(l["blockHash"],idx)
                assert identity_key not in all_ids and l["removed"] is False
                all_ids.add(identity_key)
                topics=l["topics"];assert len(topics)==4 and topics[0]==TOPIC and l["address"].lower()==POOL
                if topics[1]!=padded(ASSETS["WETH"]) or topics[2] not in [padded(ASSETS[s]) for s in ("USDC","USDT")]:continue
                payload=l["data"][2:];assert len(payload)==256 and int(payload[192:],16) in (0,1)
                h=rpc(MEV,"eth_getBlockByNumber",[hex(n),False]);confirm=rpc(MEV,"eth_getBlockByNumber",[hex(n+12),False])
                assert h["hash"]==l["blockHash"] and int(confirm["number"],16)==n+12
                events.append(dict(block=n,index=idx,block_hash=h["hash"],transaction=tx,
                      at=int(h["timestamp"],16),confirmed=int(confirm["timestamp"],16),confirm_hash=confirm["hash"],
                      asset="USDC" if topics[2]==padded(ASSETS["USDC"]) else "USDT",debt=int(payload[:64],16),collateral=int(payload[64:128],16)))
        portable["blocks"][label]=dict(first=boundary["first"],last=boundary["last"],all_logs=len(all_ids),
                         events=sorted(events,key=lambda x:(x["block"],x["index"])),ranges=pages)
    path=AUDIT/"portable.json";path.write_bytes(canonical(portable));print("Portable SHA-256",sha256(path.read_bytes()).hexdigest())
    return portable


def second_index(portable):
    url="https://api.routescan.io/v2/network/mainnet/evm/1/etherscan/api"
    proof={"source":url,"blocks":{}}
    for name,_,date in PERIODS:
        period=portable["blocks"][name];left=period["first"]["at"]["n"];right=period["last"]["before"]["n"]
        expected={}
        for p in period["ranges"]:
            q={"address":POOL,"topics":[TOPIC],"fromBlock":hex(p["start"]),"toBlock":hex(p["end"])}
            for e in rpc(MEV,"eth_getLogs",[q]):expected[identity(e)]=e
        ranges=[]; observed={}
        for a in range(left,right+1,16000):
            b=min(a+15999,right)
            params={"module":"logs","action":"getLogs","fromBlock":a,"toBlock":b,"address":POOL,"topic0":TOPIC,
                    "page":1,"offset":1000}
            cached=AUDIT/(hashof([url,params])+".json")
            if cached.exists():doc=json.loads(cached.read_bytes())
            else:
                response=requests.get(url,params=params,timeout=15);response.raise_for_status()
                doc=response.json()
                assert doc.get("status") in ("0","1") and isinstance(doc.get("result"),list), str(doc)[:140]
                if not doc["result"]:assert doc.get("message","").lower() in ("ok","no records found","no logs found")
                cached.write_bytes(canonical(doc))
            assert len(doc["result"])<1000
            for e in doc["result"]:
                key=identity(e); assert key not in observed and a<=key[0]<=b
                assert e["topics"]==expected[key]["topics"] and e["data"]==expected[key]["data"]
                assert e["address"].lower()==POOL
                observed[key]=e
            ranges.append(dict(start=a,end=b,count=len(doc["result"]),sha256=hashof(doc)))
        assert observed.keys()==expected.keys()
        proof["blocks"][name]=dict(ranges=ranges,all_logs=len(observed))
        print(name,"Routescan full enumeration matched",len(observed),"MEV logs",flush=True)
    p=AUDIT/"second_ranges.json";p.write_bytes(canonical(proof));print("Routescan proof SHA",sha256(p.read_bytes()).hexdigest())
    return proof


def independent_receipts(portable):
    provider="https://eth.drpc.org"
    def check(e):
        receipt=rpc(provider,"eth_getTransactionReceipt",[e["transaction"]])
        assert int(receipt["status"],16)==1 and receipt["transactionHash"]==e["transaction"]
        assert receipt["blockHash"]==e["block_hash"] and int(receipt["blockNumber"],16)==e["block"]
        l,=[l for l in receipt["logs"] if int(l["logIndex"],16)==e["index"]]
        assert l["removed"] is False and l["address"].lower()==POOL and l["blockHash"]==e["block_hash"]
        assert l["topics"][:3]==[TOPIC,padded(ASSETS["WETH"]),padded(ASSETS[e["asset"]])]
        assert len(l["topics"])==4 and re.fullmatch(r"0x0{24}[a-f0-9]{40}",l["topics"][3])
        data=l["data"][2:];assert len(data)==256 and int(data[128:152],16)==0 and int(data[192:],16) in (0,1)
        assert (int(data[:64],16),int(data[64:128],16))==(e["debt"],e["collateral"])
        for n,hash_,ts in ((e["block"],e["block_hash"],e["at"]),(e["block"]+12,e["confirm_hash"],e["confirmed"])):
            h=rpc(provider,"eth_getBlockByNumber",[hex(n),False])
            assert h["hash"]==hash_ and int(h["number"],16)==n and int(h["timestamp"],16)==ts
        return {"block":e["block"],"index":e["index"],"transaction":e["transaction"],"receipt_sha256":hashof(receipt)}
    proof={"source":provider,"blocks":{}}
    for label,_,_ in PERIODS:
        events=portable["blocks"][label]["events"]
        with ThreadPoolExecutor(3) as pool:proof["blocks"][label]=list(pool.map(check,events))
        print(label,"independent full receipt/header pairs",len(events),flush=True)
    p=AUDIT/"signed_receipts.json";p.write_bytes(canonical(proof))
    print("EVM receipts proof SHA",sha256(p.read_bytes()).hexdigest())
    return proof


def portfolios(portable,raw):
    out=read("lending_liquidation_results.json.gz")
    assert out["orders"]==0 and out["protocol"]==portable["protocol"]
    assert sha256((ROOT/"lending_liquidation_chain.json.gz").read_bytes()).hexdigest()==out["archive_sha256"]
    assert sha256((ROOT/"shock_recovery_inputs.json.gz").read_bytes()).hexdigest()==out["products_sha256"]
    meta=read("shock_recovery_inputs.json.gz")
    for label,prefix,date in PERIODS:
        result=out["blocks"][label];archive=portable["blocks"][label]
        events=archive["events"]
        epochs=grid(date);decisions=result["decisions"]
        assert [r["t"] for r in decisions]==epochs
        assert archive["first"]["before"]["ts"]<epochs[0]-1200<=archive["first"]["at"]["ts"]
        assert archive["last"]["before"]["ts"]<epochs[-1]-300<=archive["last"]["at"]["ts"]
        assert len(events)==len({(e["block_hash"],e["index"]) for e in events})
        for row in decisions:
            t=row["t"];yes,amount,n=qualify(t,events)
            ids=[[x["block"],x["index"]] for x in events if t-1200<=x["at"]<t-300 and x["confirmed"]<=t-60]
            assert row["selected"]==yes and row["debt"]==amount and len(row["events"])==n and row["events"]==ids
        picked=[dict(t=r["t"],sides=dict.fromkeys(SYMS,-1)) for r in decisions if r["selected"]]
        times={k for t in epochs for k in range(t-60,t+601,60)}
        demo=read(f"seasonal_room_{prefix}demo.json.gz")["series"]
        market={"demo":{s:{r[0]:r for r in data} for s,data in demo.items()},
                "production":raw_table(prefix+"production","production","1m",times,raw)}
        for venue,tape in market.items():
            assert sha256((ROOT/f"seasonal_room_{prefix}{venue}.json.gz").read_bytes()).hexdigest()==result["sources"][venue]
            report=result["venues"][venue];assert report["reverse_equals"]=="long"
            for acct in (False,True):
                scope="chronological" if acct else "standalone"
                sides={side:inspect(picked,tape,meta[venue+"_products"],report["policies"][side],side,acct)
                       for side in ("candidate","long")}
                matched(sides["candidate"],sides["long"],report["matched"][scope])
            q=report["policies"]["candidate"]["summary"]["standalone"]
            print(label,venue,len(picked),"offers",q["settled"],"priced",q["wins"],"wins",q["net"],"net",flush=True)
    print("2,160 classifications, 24 portfolio paths and 12 matched-control comparisons independently checked")


def main():
    parser=argparse.ArgumentParser(description=__doc__,epilog=(
        "Default verifies portable data, decisions and portfolio arithmetic. --raw verifies native "
        "public production candles and the sealed F: Ethereum raw cache. --network reproduces the "
        "54 MEV Blocker ranges, complete Routescan comparison and 23 full dRPC receipts; these "
        "public calls use the persistent F: cache. --blockscout optionally checks the original indexer archive."))
    parser.add_argument("--network",action="store_true");parser.add_argument("--raw",action="store_true")
    parser.add_argument("--blockscout",action="store_true")
    args=parser.parse_args()
    initial=read("lending_liquidation_events.json.gz")
    audit_events(initial,args.raw,False)
    chain=read("lending_liquidation_chain.json.gz")
    assert hashof(chain)=="800ec16e8e333250379d81a9f1cd44275757a12cb82f3c2b8642203e3c689b08"
    assert chain["source"]==MEV
    if args.network or args.raw:
        if args.network:registry()
        range_snapshot(initial);rebuilt=export_independent(initial);assert rebuilt==chain
        assert hashof(second_index(chain))=="891d7cf7780642ff5bc7035eb1fb6f84a8ebae45d588240e2c9da5fb9ec0a87d"
        assert hashof(independent_receipts(chain))=="d282703f17cb4a44177a60fb483e83aa1fd6a0dd90474a33be949890df20b312"
    if args.blockscout:
        archive=read("lending_liquidation_archive.json.gz")
        for label,_,date in PERIODS:
            assert audited_range_logs(label,initial,archive,args.network)==chain["blocks"][label]["events"]
    portfolios(chain,args.raw)


if __name__=="__main__":
    main()
