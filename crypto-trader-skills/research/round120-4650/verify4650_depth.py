import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import sys
from decimal import Decimal
from zipfile import ZipFile

base = pathlib.Path(sys.argv[1])
depth_path = base / "BTCUSDT-bookDepth-2023-02-13.zip"
sidecar = depth_path.with_suffix(".zip.CHECKSUM")
tape_path = pathlib.Path(sys.argv[2])
expected = sidecar.read_text().split()[0]
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
assert digest(depth_path) == expected
assert digest(tape_path) == "39ddbb614e350684ef4d39210ea4a9665760d56bd31af2c60ee9120463f4be52"

def rows(z):
    return csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8"))
def to_datetime(ms):
    return dt.datetime.fromtimestamp(int(ms) / 1000, dt.UTC)
def to_snapshot(string):
    return dt.datetime.fromisoformat(string).replace(tzinfo=dt.UTC)

entry = Decimal("21838.20")
quantity = Decimal("2.289")
stop = entry * Decimal("0.98")
cumulative = Decimal(0)
first_eligible = None
first_seller = None
cumulative_event = None
with ZipFile(tape_path) as z:
    for row in rows(z):
        if Decimal(row["price"]) > stop:
            continue
        if first_eligible is None:
            first_eligible = row
        if row["is_buyer_maker"].lower() != "true":
            continue
        if first_seller is None:
            first_seller = row
        cumulative += Decimal(row["quantity"])
        if cumulative >= quantity:
            cumulative_event = row
            break
trigger = to_datetime(first_eligible["transact_time"])
times = {}
with ZipFile(depth_path) as z:
    for row in rows(z):
        assert row["percentage"] in ("-5","-4","-3","-2","-1","1","2","3","4","5")
        ts = to_snapshot(row["timestamp"])
        assert row["percentage"] not in times.setdefault(ts, {})
        times[ts][row["percentage"]] = row
assert all(len(x) == 10 for x in times.values())
prior = max(t for t in times if t <= trigger)
later = min(t for t in times if t > trigger)
summary = {
    "strategy_id": 4650,
    "results": [],
    "coverage": [],
    "input_sources": {
        "depth_and_checksum": "https://data.binance.vision/data/futures/um/daily/bookDepth/BTCUSDT/BTCUSDT-bookDepth-2023-02-13.zip",
        "signed_trades": "https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2023-02-13.zip",
        "depth_definition": "https://github.com/binance/binance-public-data/issues/447"
    },
    "reproduction": "Run python -B verify4650_depth.py SCRATCH SIGNED_TRADE_ZIP with the depth ZIP and its public checksum saved in SCRATCH.",
    "depth_sha256": expected,
    "snapshots": len(times),
    "stop_threshold": str(stop),
    "first_trade_at_or_below_stop": first_eligible,
    "first_seller_aggressor": first_seller,
    "seller_aggressor_full_quantity_witness": cumulative_event,
    "cumulative_seller_aggressor_btc": str(cumulative),
    "trigger_utc": trigger.isoformat(),
    "preceding_snapshot_minus_one_percent": times[prior]["-1"],
    "preceding_snapshot_age_s": (trigger-prior).total_seconds(),
    "following_snapshot_minus_one_percent": times[later]["-1"],
    "following_snapshot_delay_s": (later-trigger).total_seconds(),
    "depth_semantics": "At discrete seconds, archive reports aggregated quantity and notional at a percentage from mid. No individual prices, update sequence, or executable quotes at the trigger. The stale snapshot and future snapshot cannot be joined to create a fill."
}
path = base / "round120-4650-stop-depth-boundary.json"
path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
print(path, digest(path))
print(json.dumps(summary, indent=2))

