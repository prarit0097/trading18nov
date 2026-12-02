from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import argparse
import json
import time

root = Path(__file__).resolve().parent
endpoint = 'https://api.tardis.dev/v1/data-feeds/binance-futures'
depth_channels = ('depthSnapshot', 'depth')
quote_channels = ('bookTicker', 'trade')

def get_slice(plan):
    offset, span, channels = plan
    mode = 'depth' if channels == depth_channels else 'quote'
    name = f'axsusdt-20220601-{mode}{offset:03d}-{offset+span-1:03d}.jsonl.gz'
    file = root / name
    receipt_file = root / (name + '.receipt.json')
    filters = [{'channel': channel, 'symbols': ['axsusdt']} for channel in channels]
    query = urlencode({'from': '2022-06-01', 'offset': offset, 'sliceSize': span,
                       'filters': json.dumps(filters, separators=(',', ':'))})
    url = endpoint + '?' + query
    if receipt_file.exists() and file.exists():
        saved = json.loads(receipt_file.read_bytes())
        blob = file.read_bytes()
        assert saved['url'] == url and len(blob) == saved['compressed_bytes']
        assert sha256(blob).hexdigest() == saved['compressed_sha256']
        return saved
    for attempt in range(3):
        try:
            request = Request(url, headers={'Accept-Encoding': 'gzip', 'User-Agent': 'Public historical data capture'})
            with urlopen(request, timeout=25) as reply:
                blob = reply.read(16_000_001)
                received_slice_size = reply.headers.get('x-slice-size')
                assert reply.status == 200 and reply.headers.get('Content-Encoding') == 'gzip'
                assert received_slice_size is None or int(received_slice_size) == span
                assert 0 < len(blob) < 16_000_001 and blob[:2] == b'\x1f\x8b'
            break
        except HTTPError as failure:
            if failure.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            delay = min(int(failure.headers.get('Retry-After', '4')), 45)
            print('retry', name, failure.code, delay, flush=True)
            time.sleep(delay)
        except (TimeoutError, URLError) as failure:
            if attempt == 2:
                raise
            print('retry', name, type(failure).__name__, flush=True)
            time.sleep(2)
    record = {'file': name, 'offset_min': offset, 'span_min': span, 'channels': list(channels),
              'url': url, 'http_status': 200, 'reported_slice_size': received_slice_size,
              'compressed_bytes': len(blob), 'compressed_sha256': sha256(blob).hexdigest()}
    temporary = file.with_suffix('.part')
    temporary.write_bytes(blob)
    temporary.replace(file)
    receipt_file.write_bytes((json.dumps(record, indent=2) + '\n').encode())
    print(name, len(blob), record['compressed_sha256'], flush=True)
    return record

def make_manifest(name, rows):
    manifest = root / name
    payload = (json.dumps(rows, indent=2) + '\n').encode()
    manifest.write_bytes(payload)
    print(name, len(rows), sum(row['compressed_bytes'] for row in rows), sha256(payload).hexdigest(), flush=True)

def main():
    parser = argparse.ArgumentParser(description='Stage AXS June 1 native depth and selected quote windows in provider gzip format.')
    parser.add_argument('--quote-only', action='store_true')
    parser.add_argument('--quotes', nargs='+', type=int, default=[*range(1110, 1440, 15), 1439])
    args = parser.parse_args()
    assert len(set(args.quotes)) == len(args.quotes) and all(811 <= minute <= 1439 for minute in args.quotes)
    quote_plan = [(minute, 1, quote_channels) for minute in sorted(args.quotes)]
    depth_plan = [(minute, min(10, 1440-minute), depth_channels) for minute in range(811, 1440, 10)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        make_manifest('axs-final-quotes-manifest.json', list(pool.map(get_slice, quote_plan)))
        if not args.quote_only:
            make_manifest('axs-final-depth-manifest.json', list(pool.map(get_slice, depth_plan)))

if __name__ == '__main__':
    main()
