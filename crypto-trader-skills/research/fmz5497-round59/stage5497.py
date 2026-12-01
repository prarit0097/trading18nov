"""Stage exact #5497 source and Binance BTCUSDT spot trade/book data."""

import ast
import csv
import gzip
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = 'https://datasets.tardis.dev/v1/binance'
DAY = '2022/12/01'
START_DAY = int(datetime(2022, 12, 1, tzinfo=UTC).timestamp()) * 1_000_000
BEGIN = START_DAY + 900_000_000
END = BEGIN + 14_400_000_000
WARM = BEGIN - 120_000_000
DOC_HASH = 'cffcd8e3c0acdbba2db2628f980a4a98ddfda6a2b6a66a5dd3850fed6fbfeefa'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def scaled(value, factor):
    scaled_value = Decimal(value) * factor
    assert int(scaled_value) == scaled_value
    return int(scaled_value)


def source():
    raw = (ROOT.parent / 'triage' / '5497.md').read_bytes()
    assert sha(raw) == DOC_HASH
    body = raw.decode().replace('\r\n', '\n').split('``` python\n', 1)[1].split('\n```', 1)[0].rstrip()
    publisher = (ROOT / 'author-202935.html').read_bytes()
    html = publisher.decode()
    marker = 'window.__reactRouterContext.streamController.enqueue('
    where = html.rfind(marker, 0, html.rfind('class qushi_class'))
    assert where >= 0
    envelope = json.loads(json.JSONDecoder().raw_decode(html[where + len(marker):])[0])
    assert envelope[envelope.index('source') + 1].replace('\r\n', '\n').rstrip() == body
    args = {r[0]: r[3] for r in json.loads(envelope[envelope.index('args') + 1])}
    assert {k: json.loads(v) for k, v in args.items()} == {
        'PRICE_PRECISION': {'BTC_USDT': 4, 'LTC_USDT': 6},
        'AMOUNT_PRECISION': {'BTC_USDT': 4, 'LTC_USDT': 6},
        'HANDS': {'BTC_USDT': 4, 'LTC_USDT': 6},
        'CAN_SELL_PRICE': {'BTC_USDT': [5000, 6000], 'LTC_USDT': [50, 60]},
        'CAN_BUY_PRICE': {'BTC_USDT': [4000, 5000], 'LTC_USDT': [40, 50]},
    }
    walk = list(ast.walk(ast.parse(body)))
    assert [a.name for i in walk if isinstance(i, ast.Import) for a in i.names] == ['numpy', 'json']
    assert not any(isinstance(n, ast.ImportFrom) for n in walk)
    assert not any(isinstance(n, ast.Name) and n.id == 'np' for n in walk)
    info = {'url': 'https://www.fmz.com/strategy/202935', 'pinned_document_sha256': DOC_HASH,
            'publisher_sha256': sha(publisher), 'body_sha256': sha(body.encode())}
    return body, args, info


def market(channel):
    path = ROOT / (channel + '.csv.gz')
    result = []
    excluded = last_receipt = 0
    with gzip.open(path, 'rt', newline='') as data:
        rows = csv.reader(data)
        assert next(rows)[:4] == ['exchange', 'symbol', 'timestamp', 'local_timestamp']
        for venue, instrument, timestamp, local_timestamp, *fields in rows:
            assert (venue, instrument) == ('binance', 'BTCUSDT')
            event, received = int(timestamp), int(local_timestamp)
            assert received >= last_receipt
            last_receipt = received
            available = max(event, received)
            if received >= END:
                break
            if not WARM <= available < END:
                continue
            if channel == 'trades':
                trade_id, side, price, amount = fields
                assert side in ('buy', 'sell')
                values = [int(trade_id), int(side == 'buy'), scaled(price, 100), scaled(amount, 100_000_000)]
                assert values[2] > 0 and values[3] > 0 and values[3] % 1000 == 0
            else:
                if channel == 'quotes':
                    ask_amount, ask, bid, bid_amount = fields
                    fields = [ask, ask_amount, bid, bid_amount]
                values = [scaled(v, 100 if i % 2 == 0 else 100_000_000) if v else 0 for i, v in enumerate(fields)]
                if min(values[:4]) <= 0 or values[0] <= values[2]:
                    excluded += 1
                    continue
                asks, bids = values[0::4], values[2::4]
                assert all(x < y for x, y in zip(asks, asks[1:]))
                assert all(x > y for x, y in zip(bids, bids[1:]))
            result.append([available, event, received, *values])
    result.sort(key=lambda x: (x[0], x[3]) if channel == 'trades' else (x[0], x[2]))
    if channel == 'trades':
        assert all(a[3] < b[3] for a, b in zip(result, result[1:]))
    assert result[0][0] < BEGIN and END - 15_000_000 < result[-1][0] < END
    return result, {'url': f'{DATA}/{channel}/{DAY}/BTCUSDT.csv.gz', 'sha256': sha(path.read_bytes()),
                    'compressed_bytes': path.stat().st_size, 'rows': len(result), 'excluded_invalid': excluded,
                    'first_avail_us': result[0][0], 'last_avail_us': result[-1][0]}


if __name__ == '__main__':
    script, arguments, source_info = source()
    streams = {k: market(k) for k in ['trades', 'quotes', 'book_snapshot_5']}
    anchor = next(x for x in reversed(streams['quotes'][0]) if x[0] < BEGIN)
    # Fix the source's two input bands to spot levels before the first strategy poll.
    midpoint = Decimal(anchor[3] + anchor[5]) / 200
    pivot = round(midpoint, 2)
    levels = [round(pivot * Decimal('.98'), 2), pivot, round(pivot * Decimal('1.02'), 2)]
    causal = dict(arguments)
    for key, lo, hi in (('CAN_BUY_PRICE', 0, 1), ('CAN_SELL_PRICE', 1, 2)):
        parameter = json.loads(causal[key])
        parameter['BTC_USDT'] = [float(levels[lo]), float(levels[hi])]
        causal[key] = json.dumps(parameter, separators=(',', ':'))
    payload = {'source': script, 'published_arguments': arguments, 'causal_arguments': causal,
               'begin': BEGIN, 'end': END, 'warm': WARM, 'anchor_quote': anchor,
               'provenance': {'source': source_info, **{k: meta for k, (_, meta) in streams.items()}},
               **{k: rows for k, (rows, _) in streams.items()}}
    with (ROOT / 'input5497.json.gz').open('wb') as writable:
        with gzip.GzipFile(fileobj=writable, filename='', mode='wb', mtime=0) as archive:
            archive.write(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode())
    print(json.dumps({'anchor_quote': anchor, 'levels': [str(x) for x in levels], 'provenance': payload['provenance']}, indent=2))
