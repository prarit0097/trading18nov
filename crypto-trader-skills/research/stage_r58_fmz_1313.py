"""Recover paired observed limit depth and latest print at each authored poll."""

import csv
import gzip
import hashlib
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import orjson

DAYS = ("2025-04-29", "2025-04-30", "2025-05-01", "2025-05-02")
START = int(datetime(2025, 4, 29, 4, tzinfo=UTC).timestamp() * 1000)
END = int(datetime(2025, 5, 2, 23, 58, tzinfo=UTC).timestamp() * 1000)
INTERVAL = 60_000


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load_prints(folder, symbol):
    inputs = []
    samples = []
    for day in DAYS:
        inquiry = folder / f'{symbol}_{day}.csv.gz'
        total = 0
        with gzip.open(inquiry, 'rt', newline='') as stream:
            for line in csv.DictReader(stream):
                time = int(line['timestamp'])
                if samples:
                    assert time >= samples[-1][0]
                samples.append((time, float(line['price']), int(line['id'])))
                total += 1
        inputs.append({'name':inquiry.name,'records':total,'sha256':sha(inquiry)})
    return iter(samples), inputs


def stage(depth, trades, symbol, output):
    prints, trades_inputs = load_prints(trades, symbol)
    upcoming = next(prints)
    once, segment, price_grid, pointer, depth_clock = [], [], 0, START, None
    sides = ({}, {})
    latest = None
    for day in DAYS:
        archive = depth / f'{day}_{symbol}_ob200.data.zip'
        count, snapshot_count, start_time, end_time = 0, 0, None, None
        with ZipFile(archive) as payload, payload.open(payload.namelist()[0]) as stream:
            for line in stream:
                item = orjson.loads(line)
                timestamp = item['ts']
                assert item['data']['s'] == symbol and item['cts'] <= timestamp
                if start_time is None:
                    assert item['type'] == 'snapshot'
                    start_time = timestamp
                assert depth_clock is None or depth_clock <= timestamp
                end_time = timestamp
                while pointer < min(timestamp, END):
                    while upcoming and upcoming[0] <= pointer:
                        latest, upcoming = upcoming, next(prints, None)
                    bid, ask = (sorted(side.items(), reverse=i == 0) for i, side in enumerate(sides))
                    assert latest and depth_clock <= pointer and bid and ask and bid[0][0] < ask[0][0]
                    once.append([pointer, depth_clock, *latest, bid, ask])
                    for side in (bid, ask):
                        for price, _ in side:
                            price_grid = math.gcd(price_grid, round(price * 10**6))
                    pointer += INTERVAL
                if item['type'] == 'snapshot':
                    for side in sides:
                        side.clear()
                    snapshot_count += 1
                else:
                    assert item['type'] == 'delta'
                for side, key in zip(sides, ('b', 'a'), strict=True):
                    for price, quantity in item['data'][key]:
                        p, q = float(price), float(quantity)
                        if q:
                            side[p] = q
                        else:
                            side.pop(p, None)
                depth_clock = timestamp
                count += 1
        segment.append({'name':archive.name,'records':count,'snapshots':snapshot_count,'sha256':sha(archive),
                        'first_ms':start_time,'last_ms':end_time})
    assert pointer == END and once
    report = {'symbol':symbol,'start':START,'end':END,'interval':INTERVAL,'records':once,'quote_lattice':price_grid / 10**6,
              'depth_inputs':segment,'print_inputs':trades_inputs,'max_trade_age_ms':max(t - last for t, _, last, *_ in once),
              'max_depth_age_ms':max(t - clock for t, clock, *_ in once)}
    output.write_bytes(gzip.compress(orjson.dumps(report), compresslevel=4, mtime=0))
    print(symbol,len(once),report['quote_lattice'],report['max_trade_age_ms'],report['max_depth_age_ms'],flush=True)


if __name__ == '__main__':
    book, tape, symbol, out = sys.argv[1:]
    stage(Path(book), Path(tape), symbol, Path(out))
