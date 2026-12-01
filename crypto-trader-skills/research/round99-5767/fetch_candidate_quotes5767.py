from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import sys
from urllib.request import Request, urlopen

data = Path(sys.argv[1])
screen = json.loads((data / "trade-clock-screen.json").read_text(encoding="utf-8"))
pairs = [(r["date"], r["quarter"]) for r in screen["cases"]
         if any(r[q]["closing"] is not None for q in ("main", "zero_threshold"))]

def query(case):
    day, asset = case
    year, month, date = day.split("-")
    url = f"https://datasets.tardis.dev/v1/kucoin-futures/quotes/{year}/{month}/{date}/{asset}.csv.gz"
    result = data / f"{day}-{asset}-quotes.csv.gz"
    if not result.exists():
        tmp = result.with_suffix(".part")
        try:
            with urlopen(Request(url, headers={"User-Agent": "Historical-research"}), timeout=30) as r, tmp.open("wb") as f:
                shutil.copyfileobj(r, f)
            tmp.replace(result)
        except (OSError, TimeoutError) as e:
            print(day, asset, type(e).__name__, str(e), flush=True)
            return
    print(day, asset, result.stat().st_size, hashlib.file_digest(result.open("rb"), "sha256").hexdigest(), flush=True)

with ThreadPoolExecutor(max_workers=5) as pool:
    list(pool.map(query, ((day, coin) for day, market in pairs for coin in ("XBTUSDM", market))))
