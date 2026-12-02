import argparse
import csv
import gzip
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

CAPTURES = {
    "20211014214606": "before",
    "20211113214732": "after",
}
ENDPOINT = "https://fapi.binance.com/fapi/v1/exchangeInfo"
MARK_ARCHIVE = (
    "https://data.binance.vision/data/futures/um/daily/markPriceKlines/"
    "ETHUSDT/1m/ETHUSDT-1m-2021-11-01.zip"
)
TRACE_SHA256 = "978383a9b16434d73b9e105eb7d9157f5565d51f2ba21fcdff607e8680f33ab6"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def archive_bytes(path, url, fetch):
    if fetch:
        with urlopen(url, timeout=25) as response:
            assert response.url == url
            path.write_bytes(response.read())
    return path.read_bytes()


def market_metadata(root, fetch):
    records, subsets = [], []
    for capture, side in CAPTURES.items():
        url = f"https://web.archive.org/web/{capture}id_/{ENDPOINT}"
        raw = archive_bytes(root / f"exchangeInfo-{capture}.body", url, fetch)
        content = gzip.decompress(raw) if raw.startswith(bytes.fromhex("1f8b")) else raw
        snapshot = json.loads(content)
        assert snapshot["futuresType"] == "U_MARGINED"
        product, = (s for s in snapshot["symbols"] if s["symbol"] == "ETHUSDT")
        assert product["contractType"] == "PERPETUAL" and product["status"] == "TRADING"
        assert "IOC" in product["timeInForce"] and "LIMIT" in product["orderTypes"]
        records.append({
            "url": url,
            "relation_to_replay": side,
            "capture_utc": datetime.strptime(capture, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc).isoformat(),
            "server_time_utc": datetime.fromtimestamp(snapshot["serverTime"] / 1000, tz=timezone.utc).isoformat(),
            "raw_sha256": sha(raw),
            "decoded_sha256": sha(content),
            "ETHUSDT": product,
        })
        subsets.append({r["filterType"]: r for r in product["filters"]})
    assert subsets[0] == subsets[1]
    return records, subsets[0]


def minute_marks(root, fetch):
    name = MARK_ARCHIVE.rsplit("/", 1)[1]
    archive = root / name
    expected, checksum_name = archive_bytes(root / (name + ".CHECKSUM"), MARK_ARCHIVE + ".CHECKSUM", fetch).decode().split()
    assert checksum_name == name and sha(archive_bytes(archive, MARK_ARCHIVE, fetch)) == expected.lower()
    records = {}
    with ZipFile(archive) as zipped:
        assert zipped.testzip() is None
        csvfile, = zipped.namelist()
        for row in csv.reader(zipped.read(csvfile).decode().splitlines()):
            t = int(row[0])
            high, low = map(Decimal, row[2:4])
            assert t % 60000 == 0 and t not in records and int(row[6]) == t + 59999 and 0 < low <= high
            records[t] = high, low
    assert len(records) == 1440 and max(records) - min(records) == 1439 * 60000
    return records, expected.lower()


def check_orders(trace, filters, marks):
    price = filters["PRICE_FILTER"]
    qty = filters["LOT_SIZE"]
    width = filters["PERCENT_PRICE"]
    mark_up, mark_down = map(Decimal, (width["multiplierUp"], width["multiplierDown"]))
    min_price, max_price, tick = map(Decimal, (price["minPrice"], price["maxPrice"], price["tickSize"]))
    min_qty, max_qty, step = map(Decimal, (qty["minQty"], qty["maxQty"], qty["stepSize"]))
    min_notional = Decimal(filters["MIN_NOTIONAL"]["notional"])
    records = []
    for run in trace["runs"]:
        for order in run["attempts"]:
            limit, quantity = map(Decimal, (order["limit"], order["quantity"]))
            assert min_price <= limit <= max_price and (limit - min_price) % tick == 0
            assert min_qty <= quantity <= max_qty and (quantity - min_qty) % step == 0
            assert limit * quantity >= min_notional
            minute = int(datetime.fromisoformat(order["arrive_on_relay_utc"]).timestamp()) // 60 * 60000
            high, low = marks[minute]
            side = order["side"]
            assert side in {"BUY", "SELL"}
            # Use the entire minute's worst mark so the condition holds throughout it.
            slack = low * mark_up - limit if side == "BUY" else limit - high * mark_down
            assert slack > 0
            records.append({
                "delay_ms": run["delay_ms"],
                "decision_utc": order["utc"],
                "modeled_arrival_utc": order["arrive_on_relay_utc"],
                "side": side,
                "limit": str(limit),
                "quantity": str(quantity),
                "notional_usdt": str(limit * quantity),
                "mark_high": str(high),
                "mark_low": str(low),
                "minimum_percent_filter_slack_usdt": str(slack),
                "modeled_fill_status": order["status"],
            })
    assert records
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    raw = args.trace.read_bytes()
    assert sha(raw) == TRACE_SHA256
    trace = json.loads(raw)
    assert trace["strategy_id"] == 4629 and not trace["results"]
    markets, filters = market_metadata(args.scratch, args.fetch)
    marks, mark_sha = minute_marks(args.scratch, args.fetch)
    orders = check_orders(trace, filters, marks)
    assert len(orders) == 28
    report = {
        "strategy_id": 4629,
        "results": [],
        "coverage": [[4629, "Pending · Modeled ETH closes pass dated public instrument filters",
                      "Two automatic ETH round trips at four modeled delays pass price, quantity and notional checks across matching October and November Binance snapshots. All 28 IOC intents also pass the checksummed mark-price envelope. The original FMZ signed timestamp, account state and accepted fills remain unverified."]],
        "trace_sha256": TRACE_SHA256,
        "captures": markets,
        "mark_archive": {"url": MARK_ARCHIVE, "sha256": mark_sha, "complete_minute_count": len(marks)},
        "filter_rules": "https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/#percent_price",
        "scope": (
            "Bracketing public snapshots agree. Price and quantity grid, notional and side-specific mark-price bounds "
            "pass on all 28 modeled intents. Minute high/low are post-hoc bounds used only for validation. "
            "Intraperiod rule changes, exact FMZ signed-wire fields, account state and execution remain unverified."
        ),
        "orders": orders,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Verified {len(orders)} IOC intents against both captured rule sets and the checksummed daily mark archive.")


if __name__ == "__main__":
    main()

