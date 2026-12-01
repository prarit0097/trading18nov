"""Stage archived FMZ #370 and dated Binance USD-M BTCUSDT L2/prints."""

import csv
import gzip
import hashlib
import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
DAY = int(datetime(2022, 12, 1, tzinfo=UTC).timestamp())
SECOND = 1_000_000
BEGIN = (DAY + 15 * 60) * SECOND
END = (DAY + 4 * 3600 + 15 * 60) * SECOND
WARM = BEGIN - 120 * SECOND
DATA = 'https://datasets.tardis.dev/v1/binance-futures'
FUNDING = 'https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2022-12.zip'
PUBLISHER = 'https://www.fmz.com/strategy/371272'
DOCUMENT_SHA = 'c5ccce5ab82a342ab1a4c75251d3139bdc939a7ca5c72d8b432ee043ff6a879d'
DEFAULTS = {'targetProfit': 5, 'amount': .05, 'totalEq': -1,
            'isReset': False, 'pricePrecision': 2, 'amountPrecision': 2,
            'isSimulate': False, 'SpecifyPosField': '', 'showLine': False}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source():
    raw = (ROOT.parent / 'triage' / '370.md').read_bytes()
    assert sha(raw) == DOCUMENT_SHA
    body = raw.decode().replace('\r\n', '\n').split('``` javascript\n', 1)[1].split('\n```', 1)[0].rstrip()
    html = (ROOT / 'author-371272.html').read_bytes()
    page = html.decode()
    marker = 'window.__reactRouterContext.streamController.enqueue('
    start = page.rfind(marker, 0, page.rfind('var buyOrderId'))
    assert start >= 0
    envelope = json.loads(json.JSONDecoder().raw_decode(page[start + len(marker):])[0])
    extract = lambda key: envelope[envelope.index(key) + 1]
    assert body == extract('source').replace('\r\n', '\n').rstrip()
    args = {name: val for name, _, _, val in json.loads(extract('args'))}
    assert args == DEFAULTS
    assert not re.search(r'(?:\b(?:require|eval|fetch|process|Function)\b|import\s*\()', body)
    return body, args, {'url': PUBLISHER, 'snapshot_sha256': sha(html),
                        'pinned_document_sha256': sha(raw), 'body_sha256': sha(body.encode())}


def integer(text, multiplier):
    quantity = Decimal(text) * multiplier
    assert quantity == int(quantity), (text, multiplier)
    return int(quantity)


def market(channel):
    path = ROOT / f'BTCUSDT-{channel}.csv.gz'
    rows, invalid, timestamps = [], 0, []
    last_receipt = 0
    with gzip.open(path, 'rt', newline='') as file:
        reader = csv.reader(file)
        header = next(reader)
        assert header[:4] == ['exchange', 'symbol', 'timestamp', 'local_timestamp']
        for exchange, symbol, raw_event, raw_receipt, *data in reader:
            assert (exchange, symbol) == ('binance-futures', 'BTCUSDT')
            event, receipt = int(raw_event), int(raw_receipt)
            assert receipt >= last_receipt
            last_receipt = receipt
            at = max(event, receipt)
            if receipt >= END:
                break
            if not WARM <= at < END:
                continue
            if channel == 'trades':
                trade, side, price, size = data
                assert side in ('buy', 'sell')
                price, size = integer(price, 100), integer(size, 1000)
                assert price > 0 and price % 10 == 0 and size > 0
                row = [at, event, receipt, int(trade), int(side == 'buy'), price, size]
            elif channel == 'book_snapshot_5':
                depth = [integer(x, 100 if j % 2 == 0 else 1000) if x else 0 for j, x in enumerate(data)]
                asks, bids = depth[0::4], depth[2::4]
                if min(depth[:4]) <= 0 or asks[0] <= bids[0]:
                    invalid += 1
                    continue
                assert all(x % 10 == 0 for x in asks + bids)
                assert all(x < y for x, y in zip(asks, asks[1:]))
                assert all(x > y for x, y in zip(bids, bids[1:]))
                row = [at, event, receipt, depth]
            elif channel == 'quotes':
                aq, ap, bp, bq = data
                top = [integer(x, scalar) for x, scalar in zip((ap, aq, bp, bq), (100, 1000, 100, 1000))]
                assert top[0] % 10 == top[2] % 10 == 0
                if min(top) <= 0 or top[0] <= top[2]:
                    invalid += 1
                    continue
                row = [at, event, receipt, top]
            else:
                funding_timestamp, _, _, _, _, _, mark = data
                if funding_timestamp:
                    timestamps.append(int(funding_timestamp))
                if not mark:
                    continue
                row = [at, event, receipt, float(mark)]
            rows.append(row)
    rows.sort(key=lambda row: (row[0], row[3]) if channel == 'trades' else (row[0], row[2]))
    if channel == 'trades':
        assert len(set(row[3] for row in rows)) == len(rows)
    assert rows[0][0] < BEGIN and rows[-1][0] > END - 15 * SECOND
    info = {'url': f'{DATA}/{channel}/2022/12/01/BTCUSDT.csv.gz',
            'sha256': sha(path.read_bytes()), 'bytes': path.stat().st_size,
            'scoped_rows': len(rows), 'invalid_top_book_removed': invalid,
            'first_avail_us': rows[0][0], 'last_avail_us': rows[-1][0]}
    if timestamps:
        info['ticker_funding_timestamps_us'] = sorted(set(timestamps))
    return rows, info


def funding():
    digest = (ROOT / 'funding.checksum').read_text().split()[0]
    assert sha((ROOT / 'funding.zip').read_bytes()) == digest
    with ZipFile(ROOT / 'funding.zip') as archive:
        (name,) = archive.namelist()
        times = [int(line.split(',')[0]) * 1000 for line in archive.read(name).decode().splitlines()
                 if line.split(',')[0].isdigit()]
    assert len(times) >= 90 and not any(BEGIN <= t < END for t in times)
    return {'url': FUNDING, 'sha256': digest, 'records_in_scope': 0,
            'prior_funding_us': max(t for t in times if t < BEGIN),
            'next_funding_us': min(t for t in times if t >= END)}


if __name__ == '__main__':
    script, args, provenance = source()
    results = {name: market(name) for name in ('trades', 'book_snapshot_5', 'quotes', 'derivative_ticker')}
    inputs = {'begin': BEGIN, 'end': END, 'warm': WARM, 'source': script, 'arguments': args,
              'provenance': {'source': provenance, 'funding': funding(),
                             **{name: info for name, (_, info) in results.items()}},
              **{name: rows for name, (rows, _) in results.items()}}
    with (ROOT / 'stage370.json.gz').open('wb') as output:
        with gzip.GzipFile(fileobj=output, mode='wb', filename='', mtime=0) as archive:
            archive.write(json.dumps(inputs, separators=(',', ':'), ensure_ascii=False).encode())
    print(json.dumps(inputs['provenance'], indent=2))
