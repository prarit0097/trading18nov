"""Collect July threshold-window top-five data and historical OKX caps."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import depth4406
from stage4406 import MARKETS, fetch

ROOT = Path(__file__).parent
DAY = "2024-07-01"
SLICES = (130,)
WINDOW = [7800, 8400]

def main():
    books = [(DAY, *venue, kind) for markets in MARKETS.values() for venue in markets
             for kind in ("book_snapshot_5", "derivative_ticker")]
    depth4406.DAY = DAY
    with ThreadPoolExecutor(5) as work:
        collected = list(work.map(fetch, books))
        bands = list(work.map(depth4406.band, SLICES))
    manifest = {"day": DAY, "files": {"/".join(k):v for k,_,v in collected},
                "native_price_limits": bands, "window_from_to_seconds": WINDOW}
    assert all(v[2]["status"] == 200 for v in collected)
    (ROOT / "depth-july4406.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf8",newline="\n")
    print("July evidence",len(collected), "files",sum(x["count"] for x in bands),"raw limits",flush=True)

if __name__ == "__main__":
    main()
