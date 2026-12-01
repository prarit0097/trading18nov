"""Check separately selected spot venues without duplicating shared quote files."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import screen39
from screen39 import DATES, SYNTHETIC, fetch, scan, snapshots, source

DIRECT = (
    ("coinbase", "ETH-BTC", "2019-03-30"),
    ("poloniex", "BTC_ETH", "2020-07-01"),
    ("gate-io", "ETH_BTC", "2020-07-01"),
    ("bitstamp", "ETHBTC", "2019-03-30"),
    ("gemini", "ETHBTC", "2019-08-30"),
    ("ftx", "ETH-BTC", "2020-05-14"),
)
ROOT = Path(__file__).parent

def main():
    screen39.PRECISION = 16
    screen39.SCALE = 10 ** screen39.PRECISION
    screen39.THRESHOLD = 7 * 10 ** (screen39.PRECISION - 4)
    manifest = {}
    routes = []
    with ThreadPoolExecutor(max_workers=6) as workers:
        for day in DATES:
            available = tuple((v,s) for v,s,first in DIRECT if day >= first)
            tests = [(day, *pair) for pair in available + tuple(p for syn in SYNTHETIC for p in syn)]
            fetched = list(workers.map(fetch, tests))
            feeds = {}
            for spec, series, details in workers.map(snapshots, zip(tests, fetched, strict=True)):
                manifest["/".join(spec)] = details
                feeds[spec] = series
            history = [scan(day, a, b, c, feeds) for a in available for b, c in SYNTHETIC]
            routes.extend(history)
            print(day, [(r["legs"][0][0],r["legs"][1][0],r.get("threshold_polls"),r.get("fresh_threshold_polls_2s")) for r in history], flush=True)
            data = {"source":source(), "quote_inputs":manifest, "preselected_dates": DATES, "fixed_price_atoms": screen39.SCALE, "routes":routes}
            (ROOT / "supplemental-screen.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf8",newline="\n")

if __name__ == "__main__":
    main()
