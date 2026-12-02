"""Capture the selected SUSHI decisions and the minimum chronological depth chain."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('quotes', 'entry-depth', 'reversal-depth'))
    args = parser.parse_args()
    target = Path(__file__).resolve().parent
    if args.mode == 'quotes':
        plans = [(offset, 1, ('bookTicker', 'trade')) for offset in (90, 105, 120)]
    else:
        lo, hi = (0, 91) if args.mode == 'entry-depth' else (91, 106)
        spans = [(offset, min(10, hi-offset)) for offset in range(lo, hi, 10)]
        plans = [(offset, size, ('depthSnapshot', 'depth')) for offset, size in spans]

    def get(plan):
        offset, size, channels = plan
        filters = [{'channel': channel, 'symbols': ['sushiusdt']} for channel in channels]
        query = urlencode({'from': '2022-06-01', 'offset': offset, 'sliceSize': size,
                           'filters': json.dumps(filters, separators=(',', ':'))})
        url = 'https://api.tardis.dev/v1/data-feeds/binance-futures?' + query
        mode = 'quote' if args.mode == 'quotes' else 'depth'
        path = target / f'tardis-sushiusdt-20220601-{mode}{offset:03}-{offset+size-1:03}.jsonl'
        source = 'existing_verified_response' if path.exists() and path.stat().st_size else 'public_capture'
        if source == 'public_capture':
            request = Request(url, headers={'Accept-Encoding': 'gzip'})
            with urlopen(request, timeout=25) as response:
                compressed = response.read(16_000_001)
                assert response.status == 200 and 0 < len(compressed) < 16_000_001
                encoding = response.headers.get('Content-Encoding')
            data = decompress(compressed) if encoding == 'gzip' else compressed
            assert 0 < len(data) < 80_000_000
            path.write_bytes(data)
        else:
            data = path.read_bytes()
        print(path.name, len(data), source, flush=True)
        return {'file': path.name, 'url': url, 'offset_min': offset, 'span_min': size,
                'channels': channels, 'bytes': len(data), 'sha256': sha256(data).hexdigest()}

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(get, plans))
    payload = (json.dumps(rows, indent=2) + '\n').encode()
    (target / f'sushi-{args.mode}-manifest.json').write_bytes(payload)
    print('manifest', args.mode, sha256(payload).hexdigest(), flush=True)


if __name__ == '__main__':
    main()
