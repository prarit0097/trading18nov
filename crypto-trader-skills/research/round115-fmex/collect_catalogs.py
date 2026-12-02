from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json

root=Path(__file__).resolve().parent
repo='https://api.github.com/repos/coingecko/cryptoexchange'
files='spec/cassettes/vcr_cassettes/Fmex'
sources={
    'kaiko-venue-reference':'https://reference-data-api.kaiko.io/v1/exchanges',
    'kaiko-derivative-coverage':'https://datawrapper.dwcdn.net/shzG3/19/',
    'kaiko-derivative-table':'https://datawrapper.dwcdn.net/shzG3/19/dataset.csv',
    'tardis-exchanges':'https://api.tardis.dev/v1/exchanges',
    'coinmetrics-exchanges':'https://community-api.coinmetrics.io/v4/catalog-all/exchanges',
    'coinapi-exchanges-f':'https://www.coinapi.io/products/market-data-api/docs/metadata-tables/supported-exchanges/exchanges_F',
    'coingecko-cassette-history':repo+'/commits?'+urlencode({'path':files,'per_page':100}),
    'coingecko-original-pr-commits':repo+'/pulls/1903/commits?per_page=100',
    'coingecko-current-fmex-tree':repo+'/contents/'+files,
    'coingecko-original-pr-tree':repo+'/contents/'+files+'?ref=108c171cf0ac0cc8d1aad3594585fcab2d29faa4',
    'coingecko-known-merge-tree':repo+'/contents/'+files+'?ref=24ebe3d290b6083da481911282f3cfb11b78d5de',
}

def fetch(job):
    label,url=job
    try:
        try:
            response=urlopen(Request(url,headers={'User-Agent':'Public historical data research'}),timeout=9)
        except HTTPError as exc:
            response=exc
        with response as r:
            raw=r.read(3_000_000)
            fields=dict(url=url, final_url=r.url, status=r.status, bytes=len(raw),
                        content_type=r.headers.get('Content-Type'),sha256=sha256(raw).hexdigest())
        (root/f'{label}.body').write_bytes(raw)
    except Exception as exc:
        fields=dict(url=url,error=repr(exc))
    return label,fields

with ThreadPoolExecutor(max_workers=12) as pool:
    receipts=dict(pool.map(fetch,sources.items()))
(root/'public-catalog-receipts.json').write_bytes((json.dumps(receipts,indent=2)+'\n').encode())
for name,row in receipts.items():
    print(name, row.get('status'), row.get('bytes'), row.get('content_type'),row.get('error',''))

