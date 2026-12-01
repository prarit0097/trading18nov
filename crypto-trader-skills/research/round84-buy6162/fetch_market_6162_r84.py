from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import json
import requests

ROOT = Path(__file__).resolve().parent
A = ROOT / "public"
A.mkdir(exist_ok=True)
RANGES = {
    "2026-06-18": ("07:28:00", "08:02:00"),
    "2024-07-09": ("07:28:00", "08:02:00"),
    "2025-10-07": ("07:28:00", "08:02:00"),
    "2026-10-31": ("07:28:00", "08:02:00"),
}
ARCHIVES = ["2026-06-18", "2024-07-09", "2025-10-07", "2026-10-31", "2025-11-04"]
SOURCES = {}
for day, (a, b) in RANGES.items():
    for endpoint in ("api.bybit.com", "api.bybitglobal.com"):
        from_time, to_time = [
            int(datetime.fromisoformat(day + "T" + t + "+00:00").timestamp()) * 1000 for t in (a, b)
        ]
        p = {"category": "spot", "symbol": "BTCUSDT", "interval": "1",
             "start": from_time, "end": to_time - 1, "limit": 50}
        SOURCES[f"window-{day}-{endpoint}.json"] = f"https://{endpoint}/v5/market/kline?" + urlencode(p)
for date in ARCHIVES:
    symbol = "MNTUSDT" if date == "2025-11-04" else "BTCUSDT"
    part = f"{symbol}_{date}.csv.gz"
    SOURCES[part] = "https://public.bybit.com/spot/" + symbol + "/" + part
for host in ("api.bybit.com", "api.bybitglobal.com"):
    date, a, b = "2025-10-06", "07:59:00", "08:12:00"
    start, end = [int(datetime.fromisoformat(date+"T"+x+"+00:00").timestamp()) * 1000 for x in (a, b)]
    p = {"category": "spot", "symbol": "BTCUSDT", "interval": "1", "start": start, "end": end-1, "limit": 50}
    SOURCES[f"entry-{date}-{host}.json"] = f"https://{host}/v5/market/kline?" + urlencode(p)

for endpoint in ("api.bybit.com", "api.bybitglobal.com"):
    for tag, start, end in (("expiry", "07:28:00", "08:02:00"), ("capture", "02:38:00", "02:41:00")):
        date = "2026-06-18"
        a, b = [int(datetime.fromisoformat(date+"T"+x+"+00:00").timestamp()) * 1000 for x in (start, end)]
        params = {"category": "linear", "symbol": "BTCUSDT", "interval": "1", "start": a, "end": b-1, "limit": 50}
        SOURCES[f"index-{tag}-{endpoint}.json"] = f"https://{endpoint}/v5/market/index-price-kline?" + urlencode(params)
        if tag == "capture":
            params["category"] = "spot"
            SOURCES[f"spot-{tag}-{endpoint}.json"] = f"https://{endpoint}/v5/market/kline?" + urlencode(params)

def stage(task):
    label, uri = task
    path = A / label
    n = 0
    h = sha256()
    with requests.get(uri, timeout=(12, 55), stream=True) as resp:
        resp.raise_for_status()
        with path.open("wb") as output:
            for block in resp.iter_content(1024 * 1024):
                assert n + len(block) < 200_000_000
                n += len(block)
                h.update(block)
                output.write(block)
        row = {"source": uri, "bytes": n, "sha256": h.hexdigest(), "status": resp.status_code,
               "last_modified": resp.headers.get("last-modified"), "etag": resp.headers.get("etag")}
        if label.endswith(".json"):
            data = json.loads(path.read_bytes())
            assert data["retCode"] == 0
            row["data_rows"] = len(data["result"]["list"])
        else:
            with path.open("rb") as source:
                assert source.read(2) == b"\x1f\x8b"
        return label, row

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = dict(pool.map(stage, SOURCES.items()))
    (ROOT / "market-archive6162.json").write_text(json.dumps(rows, indent=2)+"\n", encoding="utf8")
    for k, v in rows.items():
        print(k, v["bytes"], v.get("data_rows"), v["sha256"])
