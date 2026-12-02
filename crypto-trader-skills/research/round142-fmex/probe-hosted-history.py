from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import hashlib
import json
import pathlib

def check(params):
    eid, symbol, date, is_tick = params
    origin = int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp())
    query = {'detail':'true', 'round':'true', 'feeder':'local', 'event':'feed', 'eid':eid,
             'depth':3, 'trades':int(is_tick), 'custom':0, 'period':1000 if is_tick else 60000,
             'symbol':symbol, 'from':origin, 'to':origin + 120}
    url = 'https://q.fmz.com/data/history?' + urlencode(query)
    record = {'url':url, 'start_utc':date, 'market':eid + '.' + symbol,
              'collected_at_utc':datetime.now(timezone.utc).isoformat()}
    try:
        try:
            response = urlopen(Request(url, headers={'User-Agent':'Mozilla/5.0'}), timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            body = response.read(500001)
            record.update(status=response.code, bytes_read=len(body), truncated=len(body)>500000,
                          body_prefix_sha256=hashlib.sha256(body).hexdigest())
            if response.code != 200:
                record['message']=body[:250].decode('utf-8','replace')
            elif len(body)<=500000:
                data=json.loads(body)
                record['sections']={k:len(v) if isinstance(v,(list,dict)) else v
                                    for k,v in data.items()} if isinstance(data,dict) else len(data)
    except Exception as exc:
        record['error']=str(exc)
    return record

cases = [(eid, symbol, day, ticks) for eid,symbol in (
    ('Futures_FMex','BTC_USD.swap'), ('Futures_FMex','BTCUSD_P'), ('OKX','BTC_USDT')
) for day in ('2019-11-22T13:22:00','2020-09-29T00:00:00') for ticks in (True,False)]
cases += [('OKX','BTC_USDT','2026-12-01T18:40:00',ticks) for ticks in (True,False)]
with ThreadPoolExecutor(max_workers=6) as pool:
    checks=list(pool.map(check,cases))
pathlib.Path(__file__).with_suffix('.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
for check in checks:
    print(check['market'], check['start_utc'], check.get('status'), check.get('message',check.get('sections')), check.get('error',''))
