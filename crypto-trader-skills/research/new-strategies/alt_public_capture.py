"""Capture unauthenticated production India candles only at prespecified signal windows."""
import gzip
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from alt_anchor_capture import COINS, ROOT

API = "https://api.india.delta.exchange/v2/"
CACHE = Path("F:/Trade-research-scratch/alt_public")
PROTOCOL = "0d451f317fa30caeaf7e73acbd094d085485a58adbeb30dfba0f66c21dec1cb8"
SIGNALS = "44841f03c33046158180d1ed9380a5e87cd39b54127cf07db56ef05c5739fa5e"
PACK = ROOT / "alt_public_inputs.json.gz"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def freeze():
    for path, checksum in (("alt_public_protocol.md", PROTOCOL), ("alt_anchor_results.json", SIGNALS)):
        assert digest((ROOT / path).read_bytes().replace(b"\r\n", b"\n")) == checksum
    return json.loads((ROOT / "alt_anchor_results.json").read_bytes())["blocks"]


def fetch(suffix):
    url = API + suffix
    cache = CACHE / (digest(url.encode()) + ".gz")
    if not cache.exists():
        for attempt in range(3):
            try:
                with urlopen(url, timeout=15) as response:
                    raw = response.read()
                assert json.loads(raw)["success"]
                cache.write_bytes(gzip.compress(raw, mtime=0))
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
    raw = gzip.decompress(cache.read_bytes())
    return json.loads(raw)["result"], {"url": url, "response_sha256": digest(raw)}


def candle_job(job):
    name, symbol, minutes = job
    start, end = min(minutes), max(minutes)
    assert end-start < 1440*60
    rows, receipt = fetch("history/candles?" + urlencode(dict(symbol=symbol, resolution="1m", start=start, end=end)))
    subset = []
    for raw in rows:
        t = raw["time"]
        if t not in minutes:
            continue
        o, h, low, c, v = [raw.get(k) for k in ("open", "high", "low", "close", "volume")]
        assert 0 < low <= min(o,c) <= max(o,c) <= h and t%60 == 0
        if not symbol.startswith("MARK:"):
            assert v is not None and v >= 0 and int(v)==v
        subset.append([t,o,h,low,c,0 if v is None else v])
    assert len(subset) == len({r[0] for r in subset})
    return name, dict(receipt,symbol=symbol, rows=sorted(subset),source_rows=len(rows))


def run():
    blocks = freeze()
    CACHE.mkdir(parents=True,exist_ok=True)
    reference = json.loads((ROOT / "rotation_five_receipts.json").read_bytes())["current_products"]
    products, receipts, mismatches = {}, {}, {}
    for s in COINS:
        product, receipt = fetch("products/" + s)
        fields = {k:product[k] for k in reference[s]}
        for field in ("underlying_asset","quoting_asset","settling_asset"):
            fields[field] = {"symbol":fields[field]["symbol"]}
        products[s], receipts[s] = fields, dict(receipt,launch_time=product["launch_time"])
        comparable = ("symbol","contract_type","notional_type","is_quanto","tick_size","contract_value","contract_unit_currency","quoting_asset","settling_asset","underlying_asset")
        mismatches[s] = [k for k in comparable if fields[k]!=reference[s][k]]
    jobs = []
    for name, block in blocks.items():
        days = {}
        for event in block["events"]:
            t = event["t"]
            days.setdefault(t//86400,set()).update(range(t-60,t+601,60))
        jobs.extend((name,s,m) for m in days.values() for s in (*COINS,*("MARK:"+s for s in COINS)))
    series = {name:[] for name in blocks}
    with ThreadPoolExecutor(6) as pool:
        for name, data in pool.map(candle_job,jobs):
            series[name].append(data)
    doc = dict(protocol=PROTOCOL,signals=SIGNALS,products=products,product_receipts=receipts,
               mismatches=mismatches,series=series)
    buf = gzip.compress(json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if PACK.exists():
        assert PACK.read_bytes() == buf
    else:
        PACK.write_bytes(buf)
    print(len(jobs),len(buf),digest(buf),mismatches)


if __name__=="__main__":
    run()
