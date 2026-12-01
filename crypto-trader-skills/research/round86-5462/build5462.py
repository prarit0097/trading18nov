import csv
import gzip
import hashlib
import io
import json
import struct
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R62 = HERE.parents[1] / 'round62' / '5462'
SYMBOLS = ('BTCUSDT', 'ETHUSDT')
TYPES = {
    'quotes': ('local_timestamp', 'timestamp', 'bid_price', 'bid_amount', 'ask_price', 'ask_amount'),
    'trades': ('local_timestamp', 'timestamp', 'id', 'price', 'amount', 'side'),
    'derivative_ticker': ('local_timestamp', 'timestamp', 'funding_timestamp', 'funding_rate', 'mark_price'),
}


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def convert(source, target, keys):
    shape = struct.Struct('<' + 'd' * len(keys))
    count = 0
    last = 0
    with gzip.open(source, 'rt', newline='') as stream, target.open('wb') as binary:
        for row in csv.DictReader(stream):
            if any(not row[k] for k in keys):
                continue
            items = [float(row[key]) if key != 'side' else (1 if row[key] == 'buy' else -1)
                     for key in keys]
            assert items[0] >= last, (source, items[0], last)
            last = items[0]
            binary.write(shape.pack(*items))
            count += 1
    return count


inputs, funding = {}, {}
for symbol in SYMBOLS:
    inputs[symbol] = {}
    for kind, keys in TYPES.items():
        original = (HERE if kind == 'derivative_ticker' else R62) / f'{symbol}-{kind}.csv.gz'
        dst = HERE / f'{symbol}-{kind}.bin'
        rows = convert(original, dst, keys)
        inputs[symbol][kind] = {'bytes': original.stat().st_size, 'sha256': sha(original),
                                'binary_sha256': sha(dst), 'rows': rows,
                                'url': f'https://datasets.tardis.dev/v1/binance-futures/{kind}/2022/08/01/{symbol}.csv.gz'}
    archive = HERE / f'{symbol}-2022-08-funding.zip'
    with zipfile.ZipFile(archive) as zipped:
        data = zipped.read(zipped.namelist()[0]).decode()
        rows = list(csv.DictReader(io.StringIO(data)))
    funding[symbol] = {'source_sha256': sha(archive), 'all_rows': len(rows),
                       'rows': [r for r in rows if 1659312000000 <= int(r['calc_time']) <= 1659398400000],
                       'url': f'https://data.binance.vision/data/futures/um/monthly/fundingRate/{symbol}/{symbol}-fundingRate-2022-08.zip'}
(HERE / 'inputs.json').write_text(json.dumps({'feeds': inputs, 'funding': funding}, indent=2) + '\n')
