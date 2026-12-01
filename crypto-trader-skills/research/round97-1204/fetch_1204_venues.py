from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT/'archive'
ARCHIVE.mkdir(exist_ok=True)

# Fixed before retrieving quote and trade observations.
DAY_QUOTES = {
    '2022-06-01': ('AUD','TRY'),
    '2022-07-01': ('DAI','USDP','TUSD','BIDR','AUD','BRL'),
}
PLAN = {}
for day, markets in DAY_QUOTES.items():
    for symbol in sorted({'ETHBTC'} | {base+q for q in markets for base in ('ETH','BTC')}):
        key = (day, symbol, 'book_snapshot_5')
        PLAN[key] = f'https://datasets.tardis.dev/v1/binance/{key[2]}/{day.replace("-", "/")}/{symbol}.csv.gz'
        if symbol.startswith('ETH') and symbol != 'ETHBTC':
            key = (day, symbol, 'trades')
            PLAN[key] = f'https://datasets.tardis.dev/v1/binance/{key[2]}/{day.replace("-", "/")}/{symbol}.csv.gz'

def download(task):
    (day, symbol, data), url = task
    filename = f'{day}-{symbol}-{data}.csv.gz'
    target = ARCHIVE / filename
    if target.exists():
        contents = target.read_bytes()
        return filename, {'url':url, 'bytes':len(contents), 'sha256':sha256(contents).hexdigest(), 'http_status':200}
    try:
        with requests.get(url, timeout=(12,32), stream=True) as reply:
            if reply.status_code != 200:
                return filename, {'url':url, 'http_status':reply.status_code}
            tmp = target.with_suffix('.partial')
            count = 0
            digest = sha256()
            with tmp.open('wb') as f:
                for part in reply.iter_content(524288):
                    count += len(part)
                    assert count <= 32_000_000
                    digest.update(part)
                    f.write(part)
            tmp.replace(target)
            return filename, {'url':url,'bytes':count,'sha256':digest.hexdigest(),'http_status':200}
    except (requests.RequestException, ValueError, AssertionError, OSError) as e:
        return filename, {'url':url,'error':str(e)}

if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = dict(pool.map(download,PLAN.items()))
    print(json.dumps({k:(v.get('http_status'), v.get('bytes')) for k,v in results.items()},indent=2),flush=True)
    (ROOT/'market-inputs1204.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8',newline='\n')

