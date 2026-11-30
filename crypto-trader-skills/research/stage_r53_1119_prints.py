import csv
import gzip
import io
import json
import sys
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

dst, archives = map(Path, sys.argv[1:3])
keys = ("BTC-USD-260925", "BTC-USD-260904")
start, end = 1788393601000, 1788479999000
events = {k: [] for k in keys}
with ZipFile(next(archives.glob("*trades*.zip"))) as z, z.open(z.namelist()[0]) as src:
    for r in csv.DictReader(io.TextIOWrapper(src, encoding="utf-8-sig")):
        ms = int(r["created_time"])
        i = r["instrument_name"]
        if i in keys and start <= ms <= end:
            assert r["source"] == "0" and r["side"] in ("buy", "sell")
            events[i].append(
                (
                    ms,
                    int(r["trade_id"]),
                    int(Decimal(r["price"]) * 10),
                    r["side"],
                    int(Decimal(r["size"]) * 10),
                )
            )
for e in events.values():
    e.sort()
    assert len({r[1] for r in e}) == len(e)
(dst / "sandbox" / "prints.json.gz").write_bytes(
    gzip.compress(json.dumps(events, separators=(",", ":")).encode(), mtime=0)
)
