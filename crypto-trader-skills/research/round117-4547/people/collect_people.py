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
channels = {'snapshot': ('depthSnapshot',), 'depth': ('depthSnapshot', 'depth'), 'quote': ('bookTicker', 'trade')}

def get(plan):
    mode, offset, span = plan
    file = root / f'peopleusdt-20220601-{mode}{offset:03d}-{offset+span-1:03d}.jsonl.gz'
    receipt_path = file.with_suffix('.receipt.json')
    filters = [{'channel': channel, 'symbols': ['peopleusdt']} for channel in channels[mode]]
    query = urlencode({'from': '2022-06-01', 'offset': offset, 'sliceSize': span,
                       'filters': json.dumps(filters, separators=(',', ':'))})
    url = endpoint + '?' + query
    if file.exists() and receipt_path.exists():
        receipt = json.loads(receipt_path.read_bytes())
        raw = file.read_bytes()
        assert receipt['url'] == url and len(raw) == receipt['compressed_bytes']
        assert sha256(raw).hexdigest() == receipt['compressed_sha256']
        return receipt
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={'Accept-Encoding': 'gzip'}), timeout=25) as response:
                raw = response.read(10_000_001)
                encoding = response.headers.get('Content-Encoding')
                reported_span = response.headers.get('x-slice-size')
                assert response.status == 200 and (reported_span is None or int(reported_span) == span)
                assert len(raw) < 10_000_001
                assert (encoding == 'gzip' and raw[:2] == b'\x1f\x8b') or (mode == 'snapshot' and raw == b'')
            break
        except HTTPError as error:
            if error.code not in (429,500,502,503,504) or attempt == 2:
                raise
            pause = min(40, int(error.headers.get('Retry-After', '3')))
            print('retry', file.name, error.code, pause, flush=True)
            time.sleep(pause)
        except (URLError, TimeoutError) as error:
            if attempt == 2:
                raise
            print('retry', file.name, type(error).__name__, flush=True)
            time.sleep(2)
    receipt = {'file': file.name, 'offset_min': offset, 'span_min': span, 'channels': list(channels[mode]),
               'url': url, 'reported_slice_size': reported_span, 'content_encoding': encoding,
               'compressed_bytes': len(raw), 'compressed_sha256': sha256(raw).hexdigest()}
    tmp = file.with_suffix('.part')
    tmp.write_bytes(raw)
    tmp.replace(file)
    receipt_path.write_bytes((json.dumps(receipt, indent=2) + '\n').encode())
    print(file.name, len(raw), receipt['compressed_sha256'], flush=True)
    return receipt

def main():
    parser = argparse.ArgumentParser(description='Capture bounded public PEOPLE native market inputs.')
    parser.add_argument('mode', choices=tuple(channels))
    parser.add_argument('minutes', type=int, nargs='+')
    args = parser.parse_args()
    if args.mode == 'depth':
        first, last = args.minutes
        assert 0 <= first <= last <= 1110
        plan = [(args.mode, minute, min(10,last-minute+1)) for minute in range(first,last+1,10)]
    elif args.mode == 'snapshot':
        plan = [(args.mode, minute, 10) for minute in sorted(set(args.minutes))]
    else:
        assert set(args.minutes) <= {915,930,945,960,975,990,1005,1020,1035,1050,1065,1080,1095,1110}
        plan = [(args.mode, minute, 1) for minute in sorted(set(args.minutes))]
    with ThreadPoolExecutor(max_workers=6) as pool:
        receipts = list(pool.map(get, plan))
    name = f'people-{args.mode}-manifest.json'
    payload = (json.dumps(receipts, indent=2) + '\n').encode()
    (root / name).write_bytes(payload)
    print(name, len(receipts), sum(item['compressed_bytes'] for item in receipts), sha256(payload).hexdigest(), flush=True)

if __name__ == '__main__':
    main()

