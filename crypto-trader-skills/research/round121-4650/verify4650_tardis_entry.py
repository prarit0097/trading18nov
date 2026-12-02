from datetime import datetime, UTC
from decimal import Decimal
from pathlib import Path
import csv
import gzip
import hashlib
import json

folder = Path(__file__).parent
path = folder / "tardis-binance-futures-quotes-2023-05-01-BTCUSDT.csv.gz"
anchors = {"signal_start":1682899200000000,"entry_witness":1682968540689000}
samples = {label:{"prior_by_receipt":None,"next_by_receipt":None} for label in anchors}
previous = 0
with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
    for row in csv.DictReader(f):
        assert (row["exchange"],row["symbol"]) == ("binance-futures","BTCUSDT")
        local = int(row["local_timestamp"])
        assert local >= previous
        previous=local
        for label, target in anchors.items():
            if local <= target and int(row["timestamp"]) <= target:
                samples[label]["prior_by_receipt"] = row
            if local > target and samples[label]["next_by_receipt"] is None:
                samples[label]["next_by_receipt"] = row
        if samples["entry_witness"]["next_by_receipt"] is not None:
            break

for label, target in anchors.items():
    for timing in samples[label]:
        row = samples[label][timing]
        if row:
            row["exchange_utc"] = datetime.fromtimestamp(int(row["timestamp"])/1_000_000,UTC).isoformat()
            row["receipt_utc"] = datetime.fromtimestamp(int(row["local_timestamp"])/1_000_000,UTC).isoformat()
            row["receipt_offset_from_anchor_us"] = int(row["local_timestamp"])-target
assert Decimal(samples["signal_start"]["next_by_receipt"]["ask_price"]) > Decimal("27837.30")
with path.open("rb") as f:
    digest = hashlib.file_digest(f, "sha256").hexdigest()
report = {
    "url":"https://datasets.tardis.dev/v1/binance-futures/quotes/2023/05/01/BTCUSDT.csv.gz",
    "archive_sha256":digest,
    "archives_are_sampled_day_partition_utc":True,
    "samples":samples,
    "qualification":"Entry is a passive maker limit activated far below the first available ask. Entry execution witness is the Binance signed sell-through print, not a claim that this limit appeared on historical market bids. No May 3 quote was used for the passive take."
}
out = folder / "round121-4650-tardis-entry-quote.json"
out.write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8",newline="\n")
print(hashlib.sha256(out.read_bytes()).hexdigest())
print(json.dumps(report,indent=2))

