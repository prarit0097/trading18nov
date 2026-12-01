from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
from csv import reader
import json
import requests

ROOT = Path(__file__).resolve().parent
TAPE = ROOT / "tape"
URL = "https://data.binance.vision/data/futures/um/daily/aggTrades"
WINDOW_MS = 240_000


def collect(job):
    market, date, times = job
    name = f"{market}-aggTrades-{date}.zip"
    url = f"{URL}/{market}/{name}"
    expected = requests.get(url + ".CHECKSUM", timeout=22)
    expected.raise_for_status()
    want = expected.text.split()[0]
    path = TAPE / name
    if not path.exists() or sha256(path.read_bytes()).hexdigest() != want:
        with requests.get(url, stream=True, timeout=(12, 35)) as response, path.open("wb") as output:
            response.raise_for_status()
            for chunk in response.iter_content(chunk_size=1 << 20):
                output.write(chunk)
    assert sha256(path.read_bytes()).hexdigest() == want, url

    times = sorted(set(times))
    hits = {str(t): [] for t in times}
    index = 0
    with ZipFile(path) as zipped, TextIOWrapper(zipped.open(zipped.namelist()[0])) as handle:
        for row in reader(handle):
            if not row[0].isdigit():
                continue
            trade_id, price, qty, first, last, stamp, maker = row[:7]
            stamp = int(stamp)
            while index < len(times) and times[index] + WINDOW_MS <= stamp:
                index += 1
            if index == len(times):
                break
            if times[index] <= stamp:
                hits[str(times[index])].append((int(trade_id), stamp, price, qty, {"true": True, "false": False}[maker.lower()]))
    assert all(hits.values())
    for hit in hits.values():
        assert all(b[0] > a[0] and b[1] >= a[1] for a, b in zip(hit, hit[1:]))
    return {"market": market, "date_utc": date, "url": url, "zip_sha256": want, "slices": hits}


def main():
    TAPE.mkdir(exist_ok=True)
    payload = json.loads((ROOT / "plan-3281.json").read_bytes())
    grouped = {}
    for market, data in payload.items():
        for order in data["orders"]:
            ms = order["time"]
            date = datetime.fromtimestamp(ms // 1000, timezone.utc).date().isoformat()
            grouped.setdefault((market, date), []).append(ms)
    jobs = [(market, date, times) for (market, date), times in sorted(grouped.items())]
    with ThreadPoolExecutor(max_workers=5) as pool:
        items = list(pool.map(collect, jobs))
    (ROOT / "tape3281.json").write_bytes((json.dumps({"max_window_ms": WINDOW_MS, "files": items}, separators=(",", ":")) + "\n").encode("utf-8"))
    print("Official per-order signed prints:", len(items), "archives", sum(len(d["slices"]) for d in items), "candidate orders")


if __name__ == "__main__":
    main()
