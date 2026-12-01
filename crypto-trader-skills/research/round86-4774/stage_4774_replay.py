"""Stage the native chart-hour and alternative weekly input clocks for #4774."""
import csv
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile


HOUR = 3_600_000
QUARTER = HOUR // 4
DAY = HOUR * 24
WEEK = DAY * 7
ACTIVE = int(datetime(2023, 12, 31, 16, tzinfo=UTC).timestamp() * 1_000)
END = int(datetime(2024, 1, 31, 16, tzinfo=UTC).timestamp() * 1_000)


def read(root, symbol, month):
    core = f'{symbol}-15m-{month}.zip'
    path = root / core
    digest, file = path.with_suffix('.zip.CHECKSUM').read_text().split()
    assert file == core and sha256(path.read_bytes()).hexdigest() == digest
    with ZipFile(path) as bundle:
        [member] = bundle.namelist()
        with io.TextIOWrapper(bundle.open(member), encoding='ascii') as data:
            bars = [(int(row[0]), *map(Decimal, row[1:6])) for row in csv.reader(data) if row[0].isdigit()]
    assert len(bars) == 31 * DAY // QUARTER
    return bars, {'file':core,'sha256':digest,'count':len(bars)}


def group(rows, step, shift=0):
    buckets = {}
    for candle in rows:
        time = shift + (candle[0]-shift)//step*step
        buckets.setdefault(time, []).append(candle)
    return [[clock, p[0][1], max(x[2] for x in p), min(x[3] for x in p), p[-1][4], sum(x[5] for x in p)]
            for clock,p in buckets.items() if len(p)*QUARTER==step]


def gate_counts(candles, weeks):
    opened = {row[0]+WEEK: (row[2],row[3]) for row in weeks}
    anchor = weeks[0][0]
    signals = {}
    prior_levels = None
    for prior, current in zip(candles, candles[1:]):
        t = current[0]
        levels = opened.get(anchor+(t-anchor)//WEEK*WEEK)
        if t >= ACTIVE and levels and prior_levels:
            high,low = levels
            signals[t] = (prior[2] < high and high == prior_levels[0],
                          prior[3] > low and low == prior_levels[1])
        prior_levels = levels
    return signals


def stage(root, output):
    evidence = {}
    for symbol in ('BTCUSDT', 'ETHUSDT'):
        dec, dmeta = read(root,symbol,'2023-12')
        jan, jmeta = read(root,symbol,'2024-01')
        all_rows = dec + jan
        assert all(a[0]+QUARTER==b[0] for a,b in zip(all_rows,all_rows[1:]))
        elapsed = [row for row in all_rows if row[0] < END]
        chart = group(elapsed,HOUR*6)
        assert chart[-1][0] == END-HOUR*10
        weeks = {'thursday_utc':group(elapsed,WEEK), 'monday_utc':group(elapsed,WEEK,DAY*4)}
        candidate = {key:gate_counts(chart,v) for key,v in weeks.items()}
        union = candidate['thursday_utc'].keys() | candidate['monday_utc'].keys()
        differing = sum(candidate['thursday_utc'].get(t) != candidate['monday_utc'].get(t) for t in union)
        counts = {name:{'long':sum(x[0] for x in rows.values()),'short':sum(x[1] for x in rows.values())}
                  for name,rows in candidate.items()}
        chart_end = chart[-1][0] + HOUR*6
        evidence[symbol] = {'chart_6h':chart,'weekly':weeks,'archives':[dmeta,jmeta],
                            'quarter_bars':[row for row in elapsed if row[0] < chart_end],
                            'gates_pre_position_filter':counts,'different_candidate_bars':differing}
        print(symbol, counts, 'differing', differing)
    output.write_text(json.dumps({'active_from':ACTIVE,'cutoff':END,'markets':evidence},default=str)+'\n',
                      encoding='utf-8',newline='\n')


if __name__=='__main__':
    stage(*map(Path,sys.argv[1:]))
