from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / 'list1384' / 'readers'))
import duckdb
import zstandard


def digest(path):
    with path.open('rb') as source:
        return file_digest(source, 'sha256').hexdigest()


def inspect(hour):
    key = f'binance_futures/2025-10-01/{hour}/BTCUSDT_orderbook.parquet'
    url = 'https://api.cryptohftdata.com/download?' + urlencode({'file': key})
    raw, parquet = (here / f'book-2025-10-01-{hour}.{ext}' for ext in ('zst', 'parquet'))
    if not raw.exists():
        temp = raw.with_suffix('.part')
        try:
            with urlopen(url, timeout=22) as response, temp.open('wb') as out:
                while block := response.read(1024 * 1024):
                    if out.tell() + len(block) >= 40_000_000:
                        return {'hour': hour, 'url': url, 'error': 'per-hour compressed cap reached'}
                    out.write(block)
            temp.replace(raw)
        except HTTPError as error:
            return {'hour': hour, 'url': url, 'http': error.code}
        except (URLError, TimeoutError) as error:
            return {'hour': hour, 'url': url, 'error': type(error).__name__}
    with raw.open('rb') as inp:
        assert inp.read(4) == b'\x28\xb5\x2f\xfd'
        inp.seek(0)
        with zstandard.ZstdDecompressor().stream_reader(inp) as src, parquet.open('wb') as out:
            while block := src.read(1024 * 1024):
                out.write(block)
                assert out.tell() < 160_000_000
    with duckdb.connect(config={'threads': '2'}) as db:
        summary = db.execute('SELECT event_type,count(*),count(last_update_id),min(event_time),max(event_time),min(received_time),max(received_time),min(first_update_id),max(final_update_id) FROM read_parquet(?) GROUP BY event_type ORDER BY event_type', [str(parquet)]).fetchall()
        anchors = db.execute('SELECT event_type,last_update_id,min(event_time),max(received_time),count(*),count(*) FILTER (WHERE lower(side) IN (\'ask\',\'sell\')),count(*) FILTER (WHERE lower(side) IN (\'bid\',\'buy\')) FROM read_parquet(?) WHERE event_type IS DISTINCT FROM \'update\' OR last_update_id IS NOT NULL GROUP BY event_type,last_update_id ORDER BY max(received_time) DESC LIMIT 20', [str(parquet)]).fetchall()
    info = dict(hour=hour, url=url, raw_file=raw.name, raw_bytes=raw.stat().st_size, raw_sha256=digest(raw), parquet_file=parquet.name, parquet_sha256=digest(parquet), event_summary=summary, latest_anchor_candidates=anchors)
    print(json.dumps(info), flush=True)
    return info


with ThreadPoolExecutor(max_workers=3) as pool:
    evidence = list(pool.map(inspect, ('00', '14', '15')))
report = dict(date='2025-10-01', symbol='BTCUSDT', entry_print_ms=1759336647895, compressed_bytes=sum(item.get('raw_bytes', 0) for item in evidence), event_summary_columns=['event_type', 'rows', 'non_null_last_update_id', 'first_event_ms', 'last_event_ms', 'first_received_clock', 'last_received_clock', 'first_update_id_min', 'final_update_id_max'], hourly_files=evidence)
payload = (json.dumps(report, indent=2) + '\n').encode()
(here / 'october1-entry-anchor-audit.json').write_bytes(payload)
print(sha256(payload).hexdigest(), flush=True)
