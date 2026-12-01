from csv import DictReader
from datetime import datetime, timezone
from decimal import Decimal
from gzip import open as gzopen
from hashlib import sha256
from math import gcd
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile
import json

root = Path(__file__).parent
coverage = Path("E:/coding/code/Trade/crypto-trader-skills/research/remaining-backtest-round58-coverage.json")
pinned = next(row for row in json.loads(coverage.read_text(encoding="utf-8"))["disposition"] if row["id"] == 5462)
reference = unquote(pinned["source"].split("/blob/", 1)[1])
document = (root / "5462.md").read_bytes()
with ZipFile("E:/coding/code/.pine-research/fmz.zip") as archive:
    assert archive.read("strategies-" + reference) == document
assert sha256(document).hexdigest() == pinned["pinned_document_sha256"]
(root / "pinned-catalog.json").write_text(json.dumps(pinned, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")

start_us = int(datetime(2022, 8, 1, tzinfo=timezone.utc).timestamp()) * 10**6
cuts = [start_us + offset * 10**6 for offset in (60, 70, 80)]
base = "https://datasets.tardis.dev/v1/binance-futures"
inputs = {"source": pinned, "cuts_local_timestamp_us": cuts, "symbols": {}}
for symbol in ("BTCUSDT", "ETHUSDT"):
    feeds = {}
    for feed in ("quotes", "trades", "book_snapshot_5"):
        path = root / f"{symbol}-{feed}.csv.gz"
        with path.open("rb") as fp:
            from hashlib import file_digest
            digest = file_digest(fp, "sha256").hexdigest()
        samples = []
        previous = None
        previous_time = 0
        num_rows = 0
        amount_gcd = 0
        with gzopen(path, "rt", encoding="utf-8", newline="") as fp:
            for row in DictReader(fp):
                assert row["exchange"] == "binance-futures" and row["symbol"] == symbol
                arrival = int(row["local_timestamp"])
                assert arrival >= previous_time
                assert int(row["timestamp"]) <= arrival
                while len(samples) < len(cuts) and arrival > cuts[len(samples)]:
                    assert previous is not None
                    samples.append(previous)
                if len(samples) == len(cuts):
                    break
                previous = row
                previous_time = arrival
                num_rows += 1
                if feed == "trades":
                    assert row["side"] in {"buy", "sell"} and Decimal(row["amount"]) > 0
                    micro = Decimal(row["amount"]) * 10**9
                    assert micro == micro.to_integral_value()
                    amount_gcd = gcd(amount_gcd, int(micro))
        assert len(samples) == len(cuts) and num_rows
        records = {"feed_url": f"{base}/{feed}/2022/08/01/{symbol}.csv.gz", "sha256": digest, "bytes": path.stat().st_size,
                   "rows_consumed_through_last_cut": num_rows, "rows": samples}
        if feed == "trades":
            records["observed_trade_quantity_gcd"] = str(Decimal(amount_gcd) / 10**9)
        feeds[feed] = records
    assert feeds["trades"]["observed_trade_quantity_gcd"] == "0.001"
    inputs["symbols"][symbol] = feeds
(root / "witness.json").write_text(json.dumps(inputs, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
for symbol, feeds in inputs["symbols"].items():
    print(symbol, [(feed, value["rows_consumed_through_last_cut"]) for feed, value in feeds.items()])
    print([(row["price"], row["side"], row["id"]) for row in feeds["trades"]["rows"]])
