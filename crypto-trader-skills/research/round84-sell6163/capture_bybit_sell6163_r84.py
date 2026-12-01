"""Capture public Ethereum histories around 10 UTC on 25–27 September 2021."""
from concurrent.futures import ThreadPoolExecutor
import json
from datetime import datetime, UTC
from pathlib import Path
import requests

DAYS = (25, 26, 27)
FEE_POOLS = {
    500: "0x11b815efb8f581194ae79006d24e0d814b7697f6",
    3000: "0x4e68ccd3e89f51c3074ca5072bbac773960dfa36",
    10000: "0xc5af84701f98fa483ece78af83f11b6c38aca71d",
}
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
BLOCKSCOUT = "https://eth.blockscout.com"
DRPC = "https://eth.drpc.org"

def save(resp, filename):
    resp.raise_for_status()
    body = resp.json()
    Path(filename).write_bytes(resp.content)
    return body

def market(offer):
    day, tier = offer
    nearby = json.loads(Path(f"block-clock-202109{day}.json").read_text())["height"]
    start, stop = nearby - 240, nearby + 2
    args = {"module": "logs", "action": "getLogs", "fromBlock": start, "toBlock": stop,
            "address": FEE_POOLS[tier], "topic0": V3_SWAP}
    response = requests.get(f"{BLOCKSCOUT}/api", params=args, timeout=25)
    doc = save(response, f"blockscout-swaps-{day}-{tier}.json")
    rows = doc["result"]
    assert isinstance(rows, list) and len(rows) < 1_000
    cutoff = int(datetime(2021, 9, day, 10, tzinfo=UTC).timestamp())
    before = [r for r in rows if int(r["timeStamp"], 16) <= cutoff]
    result = ""
    if before:
        terminal = max(before, key=lambda r: (int(r["blockNumber"], 16), int(r["logIndex"], 16)))
        n = int(terminal["blockNumber"], 16)
        filt = {"fromBlock": hex(n), "toBlock": hex(n), "address": FEE_POOLS[tier], "topics": [V3_SWAP]}
        response2 = requests.post(DRPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [filt]}, timeout=25)
        witness = save(response2, f"drpc-witness-{day}-{tier}.json")
        result = f"both {len(witness.get('result', []))} logs latest block {n}"
    return day, tier, len(rows), result

def headers(day):
    nearby = json.loads(Path(f"block-clock-202109{day}.json").read_text())["height"]
    for height in range(nearby - 2, nearby + 3):
        rr = requests.get(f"{BLOCKSCOUT}/api/v2/blocks/{height}", timeout=20)
        save(rr, f"blockscout-block-{height}.json")
    return day, nearby

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        for result in pool.map(market, ((d, t) for d in DAYS for t in FEE_POOLS)):
            print(result, flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(headers, DAYS):
            print("headers", result, flush=True)
