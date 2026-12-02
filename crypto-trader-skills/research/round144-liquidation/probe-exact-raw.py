from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import gzip
import json

folder = Path(__file__).resolve().parent
date = '2021-06-01'
cases = [
    ('binance-futures', ['btcusdt', 'ethusdt'], 'usd-m-control'),
    ('binance-delivery', ['btcusd_perp', 'ethusd_perp'], 'coin-m-control'),
    ('binance-futures', ['btcusdtt', 'ethusdtt'], 'literal-saved-usd-m-keys'),
]
def collect(case):
    venue, symbols, label=case
    filter_json=json.dumps([{'channel':'forceOrder','symbols':symbols}],separators=(',',':'))
    uri='https://api.tardis.dev/v1/data-feeds/'+venue+'?'+urlencode({'from':date,'filters':filter_json,'offset':0})
    info={'label':label,'url':uri,'checked_at_utc':datetime.now(timezone.utc).isoformat(),'symbols':symbols}
    try:
        req=Request(uri,headers={'Accept-Encoding':'gzip','User-Agent':'Research market data collector'})
        try:
            result=urlopen(req,timeout=15)
        except HTTPError as exc:
            result=exc
        with result as response:
            payload=response.read(100001)
            assert len(payload)<=100000
            info.update(status=response.code,retry_after=response.headers.get('Retry-After'),
                        content_encoding=response.headers.get('Content-Encoding'),
                        compressed_sha256=sha256(payload).hexdigest(),bytes=len(payload))
        body=gzip.decompress(payload) if info['content_encoding']=='gzip' else payload
        if info['status']!=200:
            try:
                info['response_error']=json.loads(body).get('message',body[:300].decode('utf8','replace'))
            except (ValueError,AttributeError):
                info['response_error']=body[:300].decode('utf8','replace')
            return info
        messages=[]
        for line in body.splitlines():
            if not line:
                continue
            stamp,raw=line.split(b' ',1)
            outer=json.loads(raw)
            msg=outer.get('data',outer)
            assert msg['e']=='forceOrder'
            order=msg['o']
            assert order['s'].lower() in symbols
            messages.append((stamp.decode(),msg['E'],order['T'],order['s'],order['S']))
        info.update(rows=len(messages),disconnect_markers=sum(not line for line in body.splitlines()),
                    first=messages[0] if messages else None,last=messages[-1] if messages else None,
                    native_keys=['capture_timestamp_utc','E','o.T','o.s','o.S'],
                    native_sha256=sha256(body).hexdigest())
        if messages:
            (folder/(label+'.ndjson')).write_bytes(body)
    except Exception as exc:
        info['error']=type(exc).__name__+': '+str(exc)
    return info
with ThreadPoolExecutor(max_workers=3) as pool:
    observations=list(pool.map(collect,cases))
(folder/'raw-receipts.json').write_text(json.dumps(observations,indent=2)+'\n',encoding='utf-8')
for observation in observations:
    print(observation)
