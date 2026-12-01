from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path
from itertools import islice
import csv
import gzip
import hashlib
import json

report = json.loads(Path("fmz-native-round62-5462-grid-failure.json").read_text(encoding="utf-8"))
assert not report["results"] and all(v is None for v in report["metrics"].values())
assert report["source"]["pinned_document_sha256"] == hashlib.sha256(Path("5462.md").read_bytes()).hexdigest()
windows = [int(datetime.fromisoformat(t).timestamp()) * 10**6 for t in report["run_windows_utc"]]
for name, kind in (("BTCUSDT", "defaultBTC"), ("ETHUSDT", "defaultETH")):
    first_run = report["cases"][kind]
    assert first_run["prices"][0]["price"] == float(report["market_inputs"][name]["trades"]["rows"][0]["price"])
    for table, reference in report["market_inputs"][name].items():
        file = Path(f"{name}-{table}.csv.gz")
        with file.open("rb") as fp:
            assert hashlib.file_digest(fp, "sha256").hexdigest() == reference["sha256"]
        with gzip.open(file, "rt", newline="", encoding="utf-8") as fp:
            rows = list(islice(csv.DictReader(fp), reference["rows_consumed_through_last_cut"] + 1))
        for cut, expected in zip(windows, reference["rows"], strict=True):
            witnesses = [row for row in rows if int(row["local_timestamp"]) <= cut]
            assert witnesses[-1] == expected
    first_price = Decimal(report["market_inputs"][name]["trades"]["rows"][0]["price"])
    expected = (Decimal(100) / first_price).quantize(Decimal("0.001"), rounding=ROUND_DOWN)
    assert Decimal(str(first_run["state"]["n1"])) == expected
    assert all(err["message"] == "uuid is not defined" for err in first_run["errors"])
    assert not any(call["method"] == "POST" for call in first_run["io"])
print("Pinned source, six raw archive hashes, 18 no-lookahead market rows, BTC/ETH sizing, and null result metrics verified.")
