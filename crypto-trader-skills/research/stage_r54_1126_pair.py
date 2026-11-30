"""Prepare market quote/size updates from the official dated OKX L2 and trade archives."""

import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

base, previous, archives = map(Path, sys.argv[1:4])
source = (base / "1126.md").read_bytes()
form = (base / "publisher1126.body").read_bytes()
book = next(previous.glob("*.tar.gz"))
trades = next(archives.glob("*trades*.zip"))
members = ("BTC-USD-260925", "BTC-USD-260904")
day = 1788393600000
start, end = day + 1000, day + 1000 + 3600000
sha = lambda raw: hashlib.sha256(raw).hexdigest()
checksums = {
    "document": sha(source),
    "publisher": sha(form),
    "depth": sha(book.read_bytes()),
    "trades": sha(trades.read_bytes()),
}
assert (
    checksums["document"]
    == "16d9c40ed80b1e6120b960956fc02f18e215fa6a0f82ff174bbf34361f2aa724"
)
assert (
    checksums["depth"]
    == "006847cbfb2ea44bbcee190df6956d751ee0971f2921df5bb03788de8316e833"
)
assert (
    checksums["trades"]
    == "bcff25ee007aa36b8abf30cf66ba892c943fbc2ae7e627e43a0aac20f47060d2"
)
script = re.search(r"``` javascript\r?\n(.*?)\r?\n```", source.decode(), re.DOTALL)[1]
params = {}
for arg in ("_Begin", "_Add", "_Profit", "_Count", "_ContractNum"):
    m = re.search(
        f'for="scriptArgList_{arg}".*?aria-valuenow="([0-9]+)"',
        form.decode(),
        re.DOTALL,
    )
    params[arg] = int(m[1])
assert list(params.values()) == [1, 1, 1, 10, 1]
form_defaults = {}
for arg, desired in zip(
    ("_Instrument_id_A", "_Instrument_id_B"), ("LTC-USD-190628", "LTC-USD-190426")
):
    at = form.index(f'for="scriptArgList_{arg}"'.encode())
    assert desired.encode() in form[at : at + 4000]
    form_defaults[arg] = desired
params.update(dict(zip(form_defaults, members)))

records = defaultdict(list)
with ZipFile(trades) as z, z.open(z.namelist()[0]) as rows:
    for r in csv.DictReader(io.TextIOWrapper(rows, encoding="utf-8-sig")):
        instrument = r["instrument_name"]
        if instrument not in members:
            continue
        t = int(r["created_time"])
        if day - 86400000 <= t <= end:
            assert r["source"] == "0" and r["side"] in ("buy", "sell")
            records[instrument].append(
                [
                    t,
                    int(r["trade_id"]),
                    int(Decimal(r["price"]) * 10),
                    r["side"],
                    int(Decimal(r["size"]) * 10),
                ]
            )
for r in records.values():
    r.sort()
    assert len(r) == len({i[1] for i in r})


def rebuild_changes(f, instrument):
    quotes = []
    snapshots = 0
    events = 0
    state = [{}, {}]
    last_ts = -1

    def update():
        bid = sorted(state[0].items(), reverse=True)[:16]
        ask = sorted(state[1].items())[:16]
        assert bid and ask and bid[0][0] < ask[0][0], (last_ts, bid[0], ask[0])
        if not quotes or quotes[-1][1:] != [bid, ask]:
            quotes.append([last_ts, bid, ask])

    for raw in f:
        obj = json.loads(raw)
        t = int(obj["ts"])
        assert obj["instId"] == instrument and t >= last_ts
        if last_ts != -1 and t > last_ts:
            update()
        if t > end:
            break
        if obj["action"] == "snapshot":
            state = [{}, {}]
            snapshots += 1
        else:
            assert obj["action"] == "update" and snapshots
        for k, levels in zip(("bids", "asks"), state):
            for p, q, _ in obj[k]:
                px, size = round(float(p) * 10), round(float(q) * 10)
                if size:
                    levels[px] = size
                else:
                    levels.pop(px, None)
        last_ts = t
        events += 1
    assert quotes and snapshots and quotes[0][0] <= start < end
    return quotes, {
        "snapshots": snapshots,
        "raw_events": events,
        "depth_states": len(quotes),
    }


quotes, counts = {}, {}
with tarfile.open(book, mode="r|gz") as archive:
    for member in archive:
        instrument = member.name.split("-L2")[0]
        if instrument in members:
            quotes[instrument], counts[instrument] = rebuild_changes(
                archive.extractfile(member), instrument
            )
            print(instrument, counts[instrument], flush=True)
        if len(quotes) == len(members):
            break
assert set(quotes) == set(members)
job = {
    "start": start,
    "end": end,
    "books": quotes,
    "prints": records,
    "derived_data": counts,
    "source": script,
    "params": params,
    "default_instrument_ids": form_defaults,
    "hashes": checksums,
}
out = gzip.compress(json.dumps(job, separators=(",", ":")).encode(), mtime=0)
(base / "sandbox" / "study.json.gz").write_bytes(out)
print(sha(out), flush=True)
