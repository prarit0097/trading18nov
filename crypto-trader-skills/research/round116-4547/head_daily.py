from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json

root = Path(__file__).resolve().parent
market = 'https://datasets.tardis.dev/v1/binance-futures'
symbols = ('AXSUSDT','KSMUSDT','ENSUSDT','PEOPLEUSDT')
formats = ('incremental_book_L2','book_snapshot_25','book_snapshot_5','quotes','trades','book_ticker')
def head(task):
    symbol,fmt = task
    url=f'{market}/{fmt}/2022/06/01/{symbol}.csv.gz'
    request=Request(url,method='HEAD',headers={'Accept-Encoding':'identity','User-Agent':'Historical archive metadata verification'})
    try:
        try:
            response=urlopen(request,timeout=9)
        except HTTPError as error:
            response=error
        with response:
            h=response.headers
            return {'symbol':symbol,'format':fmt,'method':'HEAD','request_url':url,
                    'final_url':response.url,'status':response.status,'content_length':int(h['Content-Length']) if h.get('Content-Length') else None,
                    'content_type':h.get('Content-Type'),'content_encoding':h.get('Content-Encoding'),
                    'accept_ranges':h.get('Accept-Ranges'),'etag':h.get('ETag'),'last_modified':h.get('Last-Modified')}
    except Exception as failure:
        return {'symbol':symbol,'format':fmt,'method':'HEAD','request_url':url,'error':repr(failure)}

with ThreadPoolExecutor(max_workers=8) as pool:
    rows=list(pool.map(head,[(symbol,fmt) for symbol in symbols for fmt in formats]))
out=root/'tardis-daily-head-receipts.json'
payload=(json.dumps(rows,indent=2)+'\n').encode()
out.write_bytes(payload)
for row in rows:
    print(row['symbol'],row['format'],row.get('status'),row.get('content_length'),row.get('error',''))
print('HEAD receipts',sha256(payload).hexdigest())
