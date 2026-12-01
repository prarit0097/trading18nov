"""Select the four fixed legacy-strategy quote and print windows."""
import csv
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
SOURCE = '9289e40e25340ac47c2fe42e7aa57aeefcb16f38ae286c0c0648330534400c0d'
MARKET = {
    'feb-BTCUSDT-quotes.csv.gz': 'd832a2b75b051dd0e0e99eff820caea48f4c280bb0529026fa73fc3376ad4db8',
    'feb-BTCUSDT-trades.csv.gz': '54dd710fd851ff140ecde35ad6b6b078a2547fa40591c9f2e706be477e0fc55e',
}


def extract_source(archive):
    with ZipFile(archive) as bundle:
        [name] = [p for p in bundle.namelist() if p.endswith('-V12.md') and '单点狙击' in p]
        raw = bundle.read(name)
    assert sha256(raw).hexdigest() == SOURCE
    [code] = re.findall(r'```[ \t]*javascript[^\r\n]*\r?\n(.*?)```', raw.decode(), re.S | re.I)
    (ROOT / 'authored1847.js').write_bytes(code.encode())


def stage(market, archive):
    extract_source(archive)
    hours = list(range(10, 14))
    starts = [int(datetime(2020, 12, 1, hour, tzinfo=UTC).timestamp() * 1_000_000) for hour in hours]
    windows = [[] for _ in hours]
    for name, digest in MARKET.items():
        path = market / name
        assert sha256(path.read_bytes()).hexdigest() == digest
        book = 'quotes' in name
        with gzip.open(path, 'rt', encoding='ascii', newline='') as data:
            for row in csv.DictReader(data):
                assert row['symbol'] == 'BTCUSDT' and row['exchange'] == 'binance'
                received, event = int(row['local_timestamp']), int(row['timestamp'])
                assert event <= received
                for start, tape in zip(starts, windows):
                    if not start - 10_000_000 <= received <= start + 601_000_000:
                        continue
                    if book:
                        values = [row[k] for k in ('bid_price', 'ask_price', 'bid_amount', 'ask_amount')]
                    else:
                        values = [row[k] for k in ('id', 'price', 'amount', 'side')]
                    tape.append([received, event, 'book' if book else 'trade', *values])
    package = []
    for hour, start, tape in zip(hours, starts, windows):
        tape.sort(key=lambda row: (row[0], row[2]))
        assert any(row[2] == 'book' and row[0] <= start for row in tape)
        assert any(row[2] == 'trade' and row[0] <= start for row in tape)
        package.append({'hour': hour, 'start': start, 'end': start + 600_000_000, 'tape': tape})
    (ROOT / 'inputs1847.json').write_bytes((json.dumps(package, separators=(',', ':')) + '\n').encode())


if __name__ == '__main__':
    stage(*map(Path, sys.argv[1:]))
