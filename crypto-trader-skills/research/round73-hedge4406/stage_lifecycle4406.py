import csv
import gzip
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ARCHIVES = ROOT.parent.parent / 'round59' / '4406'


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


def visible_marks(path, start, end):
    prior = None
    in_window = []
    with gzip.open(path, 'rt', newline='') as stream:
        for row in csv.DictReader(stream):
            exchange_time = int(row['timestamp'])
            local_time = int(row['local_timestamp'])
            visible_at = max(exchange_time, local_time)
            if visible_at > end:
                break
            if not row['mark_price']:
                continue
            mark = {
                't': visible_at,
                'mark': float(row['mark_price']),
                'funding_timestamp': int(row['funding_timestamp']) if row['funding_timestamp'] else None,
                'funding_rate': row['funding_rate'],
                'exchange_time': exchange_time,
                'local_time': local_time,
            }
            if visible_at <= start:
                prior = mark
            else:
                in_window.append(mark)
    assert prior is not None and start - prior['t'] <= 1_500_000
    records = [prior, *in_window]
    assert all(mark['funding_timestamp'] and mark['funding_timestamp'] > end for mark in records)
    return records


def main():
    report = read_json('execution-screen4406.json')
    original = read_json('fmz-native-round59-4406-okx-binance-swap.json')
    sample = report['chosen']
    start = sample['candidate']['first']['time_us']
    end = sample['orders'][-1]['accepted_us']
    marks = {}
    for venue in ('okx', 'binance'):
        file = report['archives'][venue + '-derivative_ticker']['file']
        marks[venue] = visible_marks(ARCHIVES / file, start, end)
    payload = {**sample, 'policy': report['policy'], 'default_settings': original['source']['defaults'], 'marks': marks}
    (ROOT / 'lifecycle-input4406.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print({venue: len(records) for venue, records in marks.items()})


if __name__ == '__main__':
    main()
