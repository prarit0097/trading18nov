from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
import json
import sys

root = Path(__file__).resolve().parent
record = json.loads(Path(sys.argv[1]).read_bytes())
labels = ('fmz-btc-1h', 'fmz-btc-1d', 'fmz-btc-1w', 'fmz-btc-funding')
sources = {item['file']: item['url'] for item in record['sources'] if item['label'] in labels}
sources['pinned2954.md'] = ('https://raw.githubusercontent.com/fmzquant/strategies/'
    '7853bb2bf262c4567ac238d3552d97f0e50cb801/'
    + quote('基于ZigZag的趋势追踪策略ZigZag-Based-Trend-Following-Strategy.md'))
sources['binance-funding.json'] = ('https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT'
    '&startTime=1666454400000&endTime=1681401600000&limit=1000')

def fetch(item):
    name, url = item
    with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20) as response:
        payload = response.read()
    (root / name).write_bytes(payload)
    print(name, len(payload))

with ThreadPoolExecutor() as pool:
    list(pool.map(fetch, sources.items()))
