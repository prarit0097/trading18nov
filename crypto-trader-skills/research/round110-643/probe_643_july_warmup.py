from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen

root=Path(__file__).resolve().parent
day=int(datetime(2020,7,1,tzinfo=timezone.utc).timestamp())
begin=day-51*3600
end=day+24*3600
tasks=[]
for coin in ('BTC','ETH','BSV'):
    for role in ('this_week','next_week','quarter','next_quarter','200703','200710','200925'):
        symbol=f'{coin}-USD-{role}' if role.isdigit() else f'{coin}_USD.{role}'
        args={'detail':'true','round':'true','feeder':'local','event':'feed','eid':'Futures_OKX','depth':5,'trades':0,'custom':0,
             'period':3600000,'symbol':symbol,'from':begin,'to':end}
        tasks.append((f'july-fmz-{symbol}','https://q.fmz.com/data/history?'+urlencode(args)))
for coin in ('BTC','ETH'):
    symbol=f'{coin}-USD-200710'
    url=f'https://www.okex.com/api/futures/v3/instruments/{symbol}/candles'
    query=urlencode({'url':url,'timestamp':'20200701000000'})
    tasks.append((f'july-okex-v3-archive-{coin}','https://archive.org/wayback/available?'+query))
def capture(pair):
    tag,url=pair
    row=dict(tag=tag,url=url)
    try:
        req=Request(url, headers={'User-Agent':'Historical archive research'})
        try:
            response=urlopen(req,timeout=11)
        except HTTPError as exc:
            response=exc
        with response:
            raw=response.read(850_000)
            row.update(http=response.code,final_url=response.url,bytes=len(raw),sha256=sha256(raw).hexdigest())
            (root/(tag+'.body')).write_bytes(raw)
        if row['http'] != 200 or tag.startswith('july-okex'):
            row['body_head']=raw.decode('utf-8','replace')[:300]
    except Exception as err:
        row['error']=repr(err)
    return row
with ThreadPoolExecutor(max_workers=12) as ex:
    report=list(ex.map(capture,tasks))
file=root/'july-warmup-receipts.json'
file.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
for row in report:
    print(row['tag'],row.get('http'),row.get('bytes'),row.get('body_head',row.get('error','')))
print('report sha256',sha256(file.read_bytes()).hexdigest())
