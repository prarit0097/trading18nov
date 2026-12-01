from bisect import bisect_right
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from heapq import merge
from itertools import groupby
from pathlib import Path
import csv
import gzip
import json

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "archive"
LIMIT = 0.015
MINUTE = 60 * 1_000_000
AGES = (3_000_000, 15_000_000)
WINDOWS = {
    '2019-11-01': ((0, 8, '191101'), (8, 24, '191108')),
    '2019-12-01': ((0, 24, '191206'),),
    '2020-03-01': ((0, 24, '200306'),),
    '2020-04-01': ((0, 24, '200403'),),
}


def epoch(value):
    return int(datetime.fromisoformat(value.replace('Z', '+00:00')).replace(tzinfo=timezone.utc).timestamp() * 1_000_000)


def iso(value):
    return datetime.fromtimestamp(value / 1_000_000, timezone.utc).isoformat(timespec='microseconds')


def trade_rows(path, symbol, venue):
    last = 0
    with gzip.open(path, 'rt', newline='', encoding='ascii') as file:
        for r in csv.DictReader(file):
            rx, ts = int(r['local_timestamp']), int(r['timestamp'])
            assert r['symbol'] == symbol and r['exchange'] == venue
            assert rx >= last and r['side'] in ('buy', 'sell')
            assert float(r['price']) > 0 and float(r['amount']) > 0
            last = rx
            yield rx, venue, ts, float(r['price']), r['id']


def cmc_data(day, start, end):
    doc = json.loads((ARCHIVE / f'{day}-cmc15m.json').read_bytes())
    rows = {}
    for r in doc['data']['quotes']:
        t = epoch(r['timeOpen'])
        q = r['quote']
        if start - 15 * MINUTE <= t < end:
            assert epoch(r['timeClose']) == t + 15 * MINUTE - 1000
            assert 0 < q['low'] <= min(q['open'], q['close']) <= max(q['open'], q['close']) <= q['high']
            assert t not in rows
            rows[t] = q
    assert len(rows) == 97 and all(t in rows for t in range(start - 15 * MINUTE, end, 15 * MINUTE))
    return rows


def witness(time, cash, fut, low, high, bounds):
    return {
        'local_receive_utc': iso(time),
        'spot': {'received': iso(cash[0]), 'event': iso(cash[2]), 'price': cash[3], 'id': cash[4]},
        'future': {'received': iso(fut[0]), 'event': iso(fut[2]), 'price': fut[3], 'id': fut[4]},
        'cmc_low': low, 'cmc_high': high,
        'basis_interval': bounds,
        'required_cmc_below_for_premium': fut[3] / cash[3] / (1 + LIMIT),
        'required_cmc_above_for_discount': fut[3] / cash[3] / (1 - LIMIT),
    }


def scan(day, asset, start, stop, delivery, rows):
    cash_sym, fut_sym = f'{asset}-USDT', f'{asset}-USD-{delivery}'
    cash = trade_rows(ARCHIVE / f'{day}-{cash_sym}-trades.csv.gz', cash_sym, 'okex')
    fut = trade_rows(ARCHIVE / f'{day}-{fut_sym}-trades.csv.gz', fut_sym, 'okex-futures')
    books = {}
    profiles = {age: Counter() for age in AGES}
    extrema = {age: {'largest_possible_abs': None, 'first_possible': None,
                     'first_guaranteed': None, 'first_previous_close': None,
                     'tested_1m_indices': set()} for age in AGES}
    transitions = Counter()
    rx_first = rx_last = None
    for rx, group in groupby(merge(cash, fut, key=lambda x: x[0]), key=lambda x: x[0]):
        if rx >= stop:
            break
        for event in group:
            venue = event[1]
            old = books.get(venue)
            if old and event[2] < old[2]:
                transitions[venue + '_event_timestamp_regressions_ignored'] += 1
            else:
                books[venue] = event
            if rx >= start:
                transitions[venue + '_trades_received'] += 1
        if rx < start:
            continue
        rx_first = rx if rx_first is None else rx_first
        rx_last = rx
        if len(books) != 2:
            continue
        a, b = books['okex'], books['okex-futures']
        max_age = max(rx - a[0], rx - b[0], rx - a[2], rx - b[2])
        if max_age > max(AGES):
            continue
        cmc_ts = rx // (15 * MINUTE) * (15 * MINUTE)
        c, previous = rows[cmc_ts], rows[cmc_ts - 15 * MINUTE]['close']
        ratio = b[3] / a[3]
        bounds = (ratio / c['high'] - 1, ratio / c['low'] - 1)
        low, high = bounds
        retrospective_candidate = low < -LIMIT or high > LIMIT
        guaranteed_in_envelope = high < -LIMIT or low > LIMIT
        prior_close_candidate = abs(ratio / previous - 1) > LIMIT
        for age in AGES:
            if max_age > age:
                continue
            p, e = profiles[age], extrema[age]
            p['joint_fresh_receive_times'] += 1
            p['possible_within_retrospective_bar'] += retrospective_candidate
            p['guaranteed_within_retrospective_bar'] += guaranteed_in_envelope
            p['entry_at_previous_interval_close_assuming_availability'] += prior_close_candidate
            p['close_possible_within_retrospective_bar'] += low <= .001 and high >= -.001
            e['tested_1m_indices'].add(rx // MINUTE)
            amax = max(abs(low), abs(high))
            if e['largest_possible_abs'] is None or amax > e['largest_possible_abs']['abs_basis']:
                e['largest_possible_abs'] = dict(witness(rx, a, b, c['low'], c['high'], bounds), abs_basis=amax)
            if retrospective_candidate and e['first_possible'] is None:
                e['first_possible'] = witness(rx, a, b, c['low'], c['high'], bounds)
            if guaranteed_in_envelope and e['first_guaranteed'] is None:
                e['first_guaranteed'] = witness(rx, a, b, c['low'], c['high'], bounds)
            if prior_close_candidate and e['first_previous_close'] is None:
                prev_basis = ratio / previous - 1
                e['first_previous_close'] = witness(rx, a, b, previous, previous, (prev_basis, prev_basis))
    for e in extrema.values():
        e['observed_1m_buckets'] = len(e.pop('tested_1m_indices'))
    return {
        'spot': cash_sym, 'futures': fut_sym, 'start': iso(start), 'stop_exclusive': iso(stop),
        'receive_first': iso(rx_first), 'receive_last': iso(rx_last),
        'market_counts': dict(transitions),
        'profiles': {f'{age // 1_000_000}s': dict(profiles[age], **extrema[age]) for age in AGES},
    }


if __name__ == '__main__':
    receipts = json.loads((ROOT / 'inputs642.json').read_bytes())
    for name, row in receipts.items():
        assert sha256((ARCHIVE / name).read_bytes()).hexdigest() == row['sha256'], name
    samples = []
    for day, windows in WINDOWS.items():
        start = epoch(day)
        c = cmc_data(day, start, start + 24 * 60 * MINUTE)
        for begin, end, delivery in windows:
            for asset in ('BTC', 'ETH'):
                r = scan(day, asset, start + begin * 60 * MINUTE, start + end * 60 * MINUTE, delivery, c)
                r['legacy_cmc_retired_for_day'] = day >= '2020-03-05'
                samples.append(r)
                for k, p in r['profiles'].items():
                    print(day, delivery, asset, k, p['joint_fresh_receive_times'],
                          p['observed_1m_buckets'], p['possible_within_retrospective_bar'],
                          p['guaranteed_within_retrospective_bar'],
                          p['entry_at_previous_interval_close_assuming_availability'],
                          p['largest_possible_abs']['abs_basis'], flush=True)
    (ROOT / 'market642.json').write_text(json.dumps(samples, indent=2) + '\n', encoding='utf8', newline='\n')

