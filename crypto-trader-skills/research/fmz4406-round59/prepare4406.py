"""Select only causal quotes, reconstructed depth and OKX venue caps at 700ms."""
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from stage4406 import ROOT, STEP, MARKETS, digest, source
import csv
import gzip
import json

DAY = "2024-01-01"
STOP = 1_800_000_000
START = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * 1_000_000
SYMBOLS = MARKETS["ETH"]


def rows(file):
    with gzip.open(file, "rt", encoding="ascii", newline="") as input_:
        yield from csv.DictReader(input_)


def raw(item, kind):
    venue, symbol = item
    file = ROOT / f"{DAY}-{venue}-{symbol}-{kind}.csv.gz"
    result = []
    for row in rows(file):
        assert (venue, symbol) == (row["exchange"],row["symbol"])
        t = int(row["local_timestamp"])
        if t >= START+STOP:
            break
        if kind == "derivative_ticker":
            if row["mark_price"]:
                result.append([t, row["mark_price"], row["index_price"], int(row["timestamp"])])
        if kind == "quotes":
            bid, ask = row["bid_price"], row["ask_price"]
            if bid and ask and 0 < float(bid) <= float(ask):
                result.append([t,bid,ask,int(row["timestamp"])])
        if kind == "book_snapshot_5":
            sides = tuple([[row[f"{side}[{i}].price"], row[f"{side}[{i}].amount"]]
                           for i in range(5) if row[f"{side}[{i}].price"]] for side in ("bids","asks"))
            assert sides[0] and sides[1] and float(sides[0][0][0]) < float(sides[1][0][0])
            result.append([t,*sides,int(row["timestamp"])])
    return result


def band_rows():
    for file in sorted(ROOT.glob(f"okx-native-price-limit-{DAY}-*.ndjson.gz")):
        for raw_row in gzip.decompress(file.read_bytes()).splitlines():
            if not raw_row:
                continue
            stamp, body = raw_row.split(b" ",1)
            instant = datetime.fromisoformat(stamp.decode())
            t = int(instant.timestamp()) * 1_000_000 + instant.microsecond
            if stamp[26:-1].strip(b"0"):  # Round any seventh decimal up at a microsecond cut.
                t += 1
            for tick in json.loads(body)["data"]:
                if tick["instId"] == SYMBOLS[0][1]:
                    assert tick["enabled"] is True
                    yield [t,tick["sellLmt"],tick["buyLmt"],int(tick["ts"])]


def picks(tape, clock):
    last, pos = None, 0
    assert tape and sorted(x[0] for x in tape) == [x[0] for x in tape]
    for at in clock:
        while pos < len(tape) and tape[pos][0] <= at:
            last = tape[pos]
            pos += 1
        yield last


def main():
    original, provenance = source()
    quotes = [raw(v,"quotes") for v in SYMBOLS]
    books = [raw(v,"book_snapshot_5") for v in SYMBOLS]
    marks = [raw(v,"derivative_ticker") for v in SYMBOLS]
    bands = list(band_rows())
    clock = range(START,START+STOP,STEP)
    staged = []
    for t, *captures in zip(clock, *(picks(x,clock) for x in (*quotes,*books,*marks,bands)), strict=True):
        if all(captures):
            assert all(x[0] <= t for x in captures)
            staged.append([t,*captures])
        else:
            assert not staged, "Unexpected later data outage"
    book_receipt = json.loads((ROOT / "depth4406.json").read_bytes())
    screen = json.loads((ROOT / "screen4406.json").read_bytes())
    four = [screen["captured_quotes"]["/".join((DAY,*pair,"quotes"))] for pair in SYMBOLS]
    for market in book_receipt["files"].values():
        assert digest(ROOT / market["filename"]) == market["sha256"]
    for market in book_receipt["native_price_limits"]:
        assert digest(ROOT / market["file"]) == market["sha256"]
    for market in four:
        assert digest(ROOT / market["filename"]) == market["sha256"]
    assert 2560 < len(staged) <= 2572
    job = {"source":original,"provenance":provenance,"pairs":SYMBOLS,
           "raw_market_inputs":book_receipt,"raw_quote_inputs":four,"polls":staged}
    out = ROOT / "intent-job4406.json.gz"
    out.write_bytes(gzip.compress(json.dumps(job,ensure_ascii=True,separators=(",",":")).encode(),mtime=0))
    print(len(staged),digest(out))

if __name__ == "__main__":
    main()
