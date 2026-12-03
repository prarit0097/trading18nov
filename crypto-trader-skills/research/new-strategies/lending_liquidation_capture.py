"""Archive public Aave liquidation windows for the fixed Delta basket schedule."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import time

import requests

from seasonal_room import save
from seasonal_room_checks import grid
from vol_native_history import PERIODS

ROOT = Path(__file__).resolve().parent
CACHE = Path("F:/Trade-research-scratch/lending-liquidation")
PROTOCOL = "07647f114de9d14922328e0b2d5adf73d8457dfe04a5ab23b736f7cc6b35922f"
PROVIDERS = {"publicnode": "https://ethereum-rpc.publicnode.com", "drpc": "https://eth.drpc.org"}
POOL = "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"
SIGNATURE = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
DEBTS = {"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": "USDC", "0xdac17f958d2ee523a2206206994597c13d831ec7": "USDT"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return sha256(canonical(value)).hexdigest()


def topic(address):
    return "0x" + address[2:].rjust(64, "0")


class Chain:
    def __init__(self, name):
        self.name = name
        self.url = PROVIDERS[name]
        self.directory = CACHE / name
        self.directory.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()

    def rpc(self, method, params):
        path = self.directory / (digest([method,params]) + ".json")
        if path.exists():
            return json.loads(path.read_bytes())
        for attempt in range(3):
            out = {}
            try:
                response = self.session.post(self.url, json=dict(jsonrpc="2.0",id=1,method=method,params=params),timeout=12)
                response.raise_for_status()
                out = response.json()
                if "error" in out:
                    raise ValueError(str(out["error"])[:300])
                value = out["result"]
                if value is None:
                    raise ValueError("Null archive response")
                if method == "eth_getBlockByNumber":
                    value = {k:value[k] for k in ("timestamp","number","hash","parentHash")}
                if params != ["finalized",False]:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(canonical(value))
                    tmp.replace(path)
                return value
            except (requests.RequestException,ValueError) as exc:
                if attempt == 2 or (isinstance(exc,ValueError) and "error" in out and out["error"].get("code") in (-32601,35)):
                    raise
                time.sleep(attempt + 1)

    def header(self, n):
        value = self.rpc("eth_getBlockByNumber",[hex(n) if isinstance(n,int) else n,False])
        return dict(n=int(value["number"],16),ts=int(value["timestamp"],16),hash=value["hash"],parent=value["parentHash"])

    def bound(self, target, end):
        a = max(0,end["n"] - max(100,(end["ts"]-target)//10+100))
        lo,hi = self.header(a),end
        assert lo["ts"] < target <= hi["ts"]
        while hi["n"]-lo["n"] > 1:
            mid = lo["n"] + (target-lo["ts"])*(hi["n"]-lo["n"])//(hi["ts"]-lo["ts"])
            h = self.header(max(lo["n"]+1,min(hi["n"]-1,mid)))
            if h["ts"] < target:
                lo = h
            else:
                hi = h
        assert lo["hash"] == hi["parent"]
        return {"before":lo,"at":hi}

    def chunk(self, start, end):
        filt = dict(address=POOL,fromBlock=hex(start),toBlock=hex(end),
                    topics=[SIGNATURE,topic(WETH),[topic(a) for a in DEBTS]])
        logs = self.rpc("eth_getLogs",[filt])
        assert isinstance(logs,list)
        compact = []
        for log in logs:
            n,idx = int(log["blockNumber"],16),int(log["logIndex"],16)
            ts = log["topics"]
            assert start <= n <= end and log["removed"] is False and log["address"].lower() == POOL
            assert len(ts)==4 and ts[:2]==[SIGNATURE,topic(WETH)] and ts[2] in [topic(a) for a in DEBTS]
            data = bytes.fromhex(log["data"][2:])
            assert len(data)==128 and int.from_bytes(data[96:]) in (0,1)
            origin,confirm = self.header(n),self.header(n+12)
            assert origin["hash"]==log["blockHash"] and confirm["ts"]>origin["ts"]
            compact.append(dict(block=n,index=idx,block_hash=origin["hash"],at=origin["ts"],
                confirmed=confirm["ts"],confirm_hash=confirm["hash"],asset=DEBTS["0x"+ts[2][-40:]],
                debt=int.from_bytes(data[:32]),collateral=int.from_bytes(data[32:64])))
        compact.sort(key=lambda e:(e["block"],e["index"]))
        assert len(compact)==len({(e["block"],e["index"]) for e in compact})
        return dict(start=start,end=end,raw_sha256=digest(logs),logs=compact)

    def scan(self):
        assert self.rpc("eth_chainId",[]) == "0x1"
        final = self.header("finalized")
        periods = {}
        for label,(_,date) in PERIODS.items():
            times = grid(date)
            first,last = self.bound(times[0]-1200,final),self.bound(times[-1]-300,final)
            rows=[]
            for start in range(first["at"]["n"],last["at"]["n"],4000):
                end = min(start+3999,last["at"]["n"]-1)
                try:
                    page = self.chunk(start,end)
                except (requests.RequestException,ValueError) as exc:
                    page = dict(start=start,end=end,error=str(exc)[:300])
                    if not rows and "plan" in str(exc).lower():
                        periods[label] = dict(first=first,last=last,ranges=[page],incomplete=True)
                        break
                rows.append(page)
            else:
                periods[label] = dict(first=first,last=last,ranges=rows,incomplete=any("error" in p for p in rows))
            print(self.name,label,len(rows),"ranges",flush=True)
        return dict(url=self.url,finalized=final,blocks=periods)


def scan(name):
    try:
        return Chain(name).scan()
    except (requests.RequestException,ValueError) as exc:
        return dict(url=PROVIDERS[name],error=str(exc)[:300])


if __name__ == "__main__":
    assert sha256((ROOT/"lending_liquidation_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL
    archive = ROOT / "lending_liquidation_events.json.gz"
    if archive.exists():
        from seasonal_room import read
        assert read(archive)["protocol"] == PROTOCOL
        print("Original RPC ranges already saved")
        raise SystemExit(0)
    with ThreadPoolExecutor(2) as pool:
        receipts=dict(zip(PROVIDERS,pool.map(scan,PROVIDERS)))
    out=dict(protocol=PROTOCOL,pool=POOL,signature=SIGNATURE,receipts=receipts)
    save(archive,out)
