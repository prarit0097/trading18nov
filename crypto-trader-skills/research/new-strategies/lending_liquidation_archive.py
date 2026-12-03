"""Enumerate indexed liquidation logs and verify matching events against canonical RPC receipts."""
import json
import time

import requests

from lending_liquidation_capture import (CACHE, DEBTS, POOL, PROTOCOL, ROOT, SIGNATURE, WETH, Chain,
                                         canonical, digest, topic)
from seasonal_room import read, save
from seasonal_room_checks import grid
from vol_native_history import PERIODS

API = "https://eth.blockscout.com/api"
OUT = ROOT / "lending_liquidation_archive.json.gz"


def listing(start, end):
    params = dict(module="logs",action="getLogs",fromBlock=start,toBlock=end,address=POOL,topic0=SIGNATURE)
    dest = CACHE / "blockscout" / (digest(params) + ".json")
    dest.parent.mkdir(exist_ok=True)
    if dest.exists():
        doc = json.loads(dest.read_bytes())
    else:
        for attempt in range(4):
            try:
                r = requests.get(API,params=params,timeout=16)
                if r.status_code == 429 and attempt < 3:
                    retry = r.headers.get("Retry-After", "")
                    wait = int(retry) if retry.isdigit() else 15 * (attempt + 1)
                    print("Indexer rate limit; retry after", wait, "seconds", flush=True)
                    time.sleep(max(1, wait))
                    continue
                r.raise_for_status()
                doc = r.json()
                assert (doc["status"], doc["message"]) in (("1","OK"),("0","No logs found"))
                assert isinstance(doc["result"],list) and (doc["status"] == "1" or not doc["result"])
                dest.write_bytes(canonical(doc))
                break
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(attempt+1)
    if len(doc["result"]) >= 1000:
        assert end > start
        mid = (start + end) // 2
        return listing(start,mid) + listing(mid+1,end)
    return [(start,end,doc)]


def event(chain, log):
    n = int(log["blockNumber"],16)
    idx = int(log["logIndex"],16)
    assert log["address"].lower() == POOL and len(log["topics"]) == 4 and log["topics"][0] == SIGNATURE
    if log["topics"][1] != topic(WETH) or log["topics"][2] not in {topic(a) for a in DEBTS}:
        return None
    h,confirm = chain.header(n),chain.header(n+12)
    receipt = chain.rpc("eth_getTransactionReceipt",[log["transactionHash"]])
    assert receipt["status"] == "0x1" and receipt["transactionHash"] == log["transactionHash"]
    assert receipt["blockHash"] == h["hash"] and int(receipt["blockNumber"],16) == n
    found, = [r for r in receipt["logs"] if int(r["logIndex"],16)==idx]
    assert found["blockHash"]==h["hash"] and found["transactionHash"]==receipt["transactionHash"]
    assert found["address"].lower()==POOL and found["topics"]==log["topics"] and found["data"]==log["data"]
    assert found["removed"] is False and h["ts"] == int(log["timeStamp"],16) < confirm["ts"]
    data = bytes.fromhex(found["data"][2:])
    assert len(data)==128 and int.from_bytes(data[96:]) in (0,1)
    return dict(block=n,index=idx,block_hash=h["hash"],transaction=receipt["transactionHash"],
                at=h["ts"],confirmed=confirm["ts"],confirm_hash=confirm["hash"],
                asset=DEBTS["0x"+found["topics"][2][-40:]],debt=int.from_bytes(data[:32]),
                collateral=int.from_bytes(data[32:64]))


def capture():
    if OUT.exists():
        assert read(OUT)["protocol"]==PROTOCOL
        return
    chain = Chain("drpc")
    assert chain.rpc("eth_chainId",[])=="0x1"
    final = chain.header("finalized")
    out = dict(protocol=PROTOCOL,source=API,receipt_source=chain.url,finalized=final,
               pool=POOL,signature=SIGNATURE,collateral=WETH,debts=DEBTS,blocks={})
    for label,(_,date) in PERIODS.items():
        times = grid(date)
        first,last = chain.bound(times[0]-1200,final),chain.bound(times[-1]-300,final)
        lo,hi=first["at"]["n"],last["at"]["n"]-1
        pages=[];events=[];identities=set()
        for a,b,doc in listing(lo,hi):
            logs=doc["result"]
            pages.append(dict(start=a,end=b,count=len(logs),sha256=digest(doc)))
            for log in logs:
                key=(int(log["blockNumber"],16),int(log["logIndex"],16))
                assert a<=key[0]<=b and key not in identities
                identities.add(key)
                chosen=event(chain,log)
                if chosen is not None:
                    events.append(chosen)
        assert pages[0]["start"]==lo and pages[-1]["end"]==hi
        assert all(a["end"]+1==b["start"] for a,b in zip(pages,pages[1:]))
        out["blocks"][label]=dict(first=first,last=last,ranges=pages,all_logs=len(identities),
                                 events=sorted(events,key=lambda x:(x["block"],x["index"])))
        print(label,len(identities),len(events),flush=True)
    save(OUT,out)


if __name__=="__main__":
    capture()
