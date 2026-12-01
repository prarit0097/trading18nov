"""Screen a predeclared first-of-month exact inverse KuCoin calendar cohort."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

DATES = [(f"{year}-{month:02d}-01", f"XBTM{code}{year % 100:02d}")
         for year in (2024, 2025, 2026)
         for month, code in ((3, "H"), (6, "M"), (9, "U"), (12, "Z"))
         if (year, month) not in ((2025, 3), (2026, 12))]
HOST = "https://historical-data.kucoin.com/data/futures/daily"
PIN = "d11c115ad0f3f73b210c2882bdd87c694d5f98456b924753a68ec1bd2903f8a1"
DAY_MS = 86_400_000
POLL_MS = 60_000


def fetch(folder, url):
    file = folder / url.rsplit("/", 1)[1]
    if not file.exists():
        try:
            with urlopen(Request(url, headers={"User-Agent": "Historical-research"}), timeout=20) as reply:
                file.write_bytes(reply.read())
        except HTTPError as exc:
            return None, exc.code
        except (URLError, TimeoutError) as exc:
            return None, type(exc).__name__
    return file.read_bytes(), 200


def read_trades(folder, market, day):
    fn = f"{market}-trades-{day}.zip"
    url = f"{HOST}/trades/{market}/{fn}"
    archive, status = fetch(folder, url)
    receipt, check_status = fetch(folder, url + ".CHECKSUM")
    if archive is None or receipt is None:
        return (), {"url": url, "archive_status": status, "checksum_status": check_status}
    md5, actual = receipt.decode("ascii").split()
    assert actual == fn and hashlib.md5(archive).hexdigest() == md5
    with ZipFile(io.BytesIO(archive)) as z:
        assert z.testzip() is None and z.namelist() == [fn.replace(".zip", ".csv")]
        rows = list(csv.DictReader(z.read(z.namelist()[0]).decode("utf-8-sig").splitlines()))
    tape = tuple((int(r["trade_time"]), D(r["price"]), r["side"].lower(), int(r["size"])) for r in rows)
    begin = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1000
    assert all(begin <= ts < begin + DAY_MS and price > 0 and side in ("buy", "sell") and qty > 0
               for ts, price, side, qty in tape)
    assert all(a[0] <= b[0] for a, b in zip(tape, tape[1:]))
    assert len({r["trade_id"] for r in rows}) == len(rows)
    return tape, {"url": url, "published_md5": md5, "sha256": hashlib.sha256(archive).hexdigest(),
                  "rows": len(tape)}


def price_path(a, b, begin, threshold):
    clocks, spreads = [], []
    ia = ib = -1
    opening = closing = None
    for now in range(begin, begin + DAY_MS, POLL_MS):
        while ia + 1 < len(a) and a[ia + 1][0] < now:
            ia += 1
        while ib + 1 < len(b) and b[ib + 1][0] < now:
            ib += 1
        if min(ia, ib) < 0:
            continue
        clock_a, price_a = a[ia][:2]
        clock_b, price_b = b[ib][:2]
        spread = price_a - price_b
        clocks.append(now)
        spreads.append(spread)
        rec = {"poll_ms": now, "trade_ms": [clock_a, clock_b],
               "prices": [str(price_a), str(price_b)], "spread": str(spread)}
        if opening is None:
            if spread < D(35) - threshold:
                opening = rec | {"direction": "long"}
            elif spread > D(35) + threshold:
                opening = rec | {"direction": "short"}
        elif closing is None and (opening["direction"] == "long" and spread > 35
                                    or opening["direction"] == "short" and spread < 35):
            closing = rec
    return {"polls": len(clocks), "first_poll": clocks[0] if clocks else None,
            "last_poll": clocks[-1] if clocks else None, "spread_min": str(min(spreads)) if spreads else None,
            "spread_max": str(max(spreads)) if spreads else None, "opening": opening, "closing": closing}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--prior", type=Path, required=True)
    args = ap.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    pinned = hashlib.sha256((args.prior / "5767.md").read_bytes()).hexdigest()
    assert pinned == PIN
    meta = (args.prior / "tardis-coverage-2026.json").read_bytes()
    sym = {x["id"]: x for x in json.loads(meta)["datasets"]["symbols"]}
    for day, market in DATES:
        assert sym[market]["availableSince"] < day and sym[market]["availableTo"] >= day
        assert "quotes" in sym[market]["dataTypes"] and "quotes" in sym["XBTUSDM"]["dataTypes"]
    with ThreadPoolExecutor(max_workers=6) as pool:
        pairs = {(day, market): pool.submit(read_trades, args.data, market, day)
                 for day, quarter in DATES for market in ("BTCUSDM", quarter)}
        cases = []
        for day, quarter in DATES:
            a, ra = pairs[day, "BTCUSDM"].result()
            b, rb = pairs[day, quarter].result()
            begin = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1000
            case = {"date": day, "quarter": quarter, "venue_trade_receipts": [ra, rb],
                    "main": price_path(a, b, begin, D("14.999")),
                    "zero_threshold": price_path(a, b, begin, D(0))}
            cases.append(case)
            print(day, len(a), len(b), case["main"]["opening"], case["main"]["closing"], flush=True)
    doc = {"strategy_id": 5767, "source_sha256": pinned, "metadata_sha256": hashlib.sha256(meta).hexdigest(),
           "preregistration_sha256": hashlib.sha256((args.data / "preregistration.md").read_bytes()).hexdigest(),
           "cases": cases}
    (args.data / "trade-clock-screen.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
