from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json

root=Path(__file__).resolve().parent
market='https://datasets.tardis.dev/v1/binance-futures'
symbols=('AXSUSDT','KSMUSDT','ENSUSDT','PEOPLEUSDT')
formats=('incremental_book_L2','book_snapshot_25','book_snapshot_5','quotes','trades','book_ticker')
headers={'Accept-Encoding':'identity','Range':'bytes=0-0','User-Agent':'Historical archive metadata verification'}

def target_url(url):
    s=urlsplit(url)
    return urlunsplit((s.scheme,s.netloc,s.path,'',''))

def probe(task):
    symbol,fmt=task
    url=f'{market}/{fmt}/2022/06/01/{symbol}.csv.gz'
    record={'symbol':symbol,'format':fmt,'request_url':url,'method':'GET Range bytes=0-0'}
    try:
        try:
            response=urlopen(Request(url,headers=headers),timeout=9)
        except HTTPError as error:
            response=error
        with response:
            h=response.headers
            content_range=h.get('Content-Range')
            size=None
            if response.status==206 and content_range and content_range.startswith('bytes 0-0/'):
                size=int(content_range.split('/')[-1])
            elif response.status==200 and h.get('Content-Length'):
                size=int(h['Content-Length'])
            record.update(final_url=target_url(response.url), status=response.status,
                         object_bytes=size, content_range=content_range, content_length=h.get('Content-Length'),
                         accept_ranges=h.get('Accept-Ranges'),content_type=h.get('Content-Type'),
                         etag=h.get('ETag'),last_modified=h.get('Last-Modified'),body_bytes_read=0)
    except Exception as failure:
        record['error']=repr(failure)
    return record

with ThreadPoolExecutor(max_workers=10) as pool:
    rows=list(pool.map(probe,[(symbol,fmt) for symbol in symbols for fmt in formats]))
out=root/'tardis-daily-range-metadata.json'
payload=(json.dumps(rows,indent=2)+'\n').encode()
out.write_bytes(payload)
for row in rows:
    print(row['symbol'],row['format'],row.get('status'),row.get('object_bytes'),row.get('error',''))
print('Range receipts',sha256(payload).hexdigest())
