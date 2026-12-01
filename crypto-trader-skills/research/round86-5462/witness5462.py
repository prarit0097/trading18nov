import csv
import gzip
import hashlib
import io
import json
import sys
import zipfile
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
R62 = HERE.parents[1] / 'round62' / '5462'


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def witness(run):
    symbol = run['symbol']
    zip_path = HERE / f'{symbol}-aggTrades-2022-08-01.zip'
    checksum = (HERE / (zip_path.name + '.CHECKSUM')).read_text().split()[0]
    assert sha(zip_path) == checksum
    order_prints = [o['previous_print'] for o in run['orders']]
    reference = {}
    with zipfile.ZipFile(zip_path) as package:
        with package.open(package.namelist()[0]) as uncompressed:
            for row in csv.reader(io.TextIOWrapper(uncompressed)):
                try:
                    official_time = int(row[5])
                except ValueError:
                    continue
                for _, ts, trade_id, price, size, direction in order_prints:
                    key = int(trade_id)
                    if key in reference or abs(official_time * 1000 - int(ts)) > 100_000:
                        continue
                    if (int(row[3]) <= key <= int(row[4]) and D(row[1]) == D(str(price))
                            and D(row[2]) >= D(str(size)) and (row[6] == 'false') == (direction == 1)):
                        reference[key] = row
                if len(reference) == len({int(r[2]) for r in order_prints}):
                    break
    assert len(reference) == len({int(r[2]) for r in order_prints}), (symbol, len(reference), len(order_prints))
    snapshot_path = R62 / f'{symbol}-book_snapshot_5.csv.gz'
    snapshot_seen = [None for _ in run['orders']]
    with gzip.open(snapshot_path, 'rt', newline='') as book:
        for row in csv.DictReader(book):
            if not snapshot_seen:
                break
            receipt = int(row['local_timestamp'])
            for i, item in enumerate(run['orders']):
                if snapshot_seen[i] is not None:
                    continue
                if abs(receipt - item['quote'][0]) > 1_000_000:
                    continue
                side = 'asks' if item['direction'] == 'buy' else 'bids'
                recorded_price = D(row[f'{side}[0].price'])
                recorded_size = D(row[f'{side}[0].amount'])
                if recorded_price == D(str(item['price'])) and recorded_size >= D(str(item['quantity'])):
                    snapshot_seen[i] = [receipt, int(row['timestamp']), str(recorded_price), str(recorded_size)]
            if all(snapshot_seen) or receipt > run['orders'][-1]['quote'][0] + 1_000_000:
                break
    for item in run['orders']:
        assert item['intent_us'] >= item['previous_print'][0] >= item['previous_print'][1]
        assert item['intent_us'] >= item['decision_mark'][0] >= item['decision_mark'][1]
        assert item['quote'][0] >= item['intent_us'] + 100_000
        assert item['quote'][0] >= item['quote'][1]
        assert item['depth'] >= item['quantity']
        minimum_current = 50 if symbol == 'BTCUSDT' else 20
        assert D(str(item['quantity'])) * D(str(item['price'])) >= minimum_current
    individual = [{
        'native_raw_trade_id': int(item['previous_print'][2]),
        'official_aggregated_trade_including_native_id': reference[int(item['previous_print'][2])],
        'nearby_separate_l5_confirmation': snapshot_seen[i],
    } for i, item in enumerate(run['orders'])]
    return {'official_binance_zip_sha256': checksum, 'tardis_l5_sha256': sha(snapshot_path),
            'signed_prior_trade_coverage': len(individual), 'l5_within_one_second': sum(x is not None for x in snapshot_seen),
            'order_evidence': individual}


for name in sys.argv[1:]:
    p = HERE / name
    r = json.loads(p.read_text(encoding='utf-8'))
    assert not r['errors'] and not r['hostError'], (r['errors'],r['hostError'])
    assert r['orders'] and not r['candleReads']
    check = witness(r)
    print(name, check['signed_prior_trade_coverage'], check['l5_within_one_second'])
    (HERE/(p.stem+'-witness.json')).write_text(json.dumps(check, indent=2)+'\n')
