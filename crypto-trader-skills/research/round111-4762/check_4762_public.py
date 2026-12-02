from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
p=Path(__file__).resolve().parent
start=int(datetime(2014,8,29,17,30,tzinfo=timezone.utc).timestamp())
targets={'publisher':'https://www.fmz.com/strategy/3648','annotation':'https://www.fmz.com/digest-topic/6215'}
for symbol in ('BTC_USD.week','BTC_USD.this_week','BTC_USD'):
    for period,end in ((1000,start+3600),(60000,start+5*3600)):
        params={'detail':'true','round':'true','feeder':'local','event':'feed','eid':'Futures_796','depth':5,
                'trades':1,'custom':0,'period':period,'symbol':symbol,'from':start,'to':end}
        targets[f'fmz-{symbol}-{period}']='https://q.fmz.com/data/history?'+urlencode(params)
def get(item):
    name,url=item
    row=dict(url=url)
    try:
        req=Request(url,headers={'User-Agent':'Historical archive research'})
        try:
            response=urlopen(req,timeout=10)
        except HTTPError as exc:
            response=exc
        with response:
            data=response.read(1_000_000)
            row.update(http=response.code,final_url=response.url,bytes=len(data),sha256=sha256(data).hexdigest())
            (p/(name+'.body')).write_bytes(data)
        if name.startswith('fmz-'):
            row['head']=data[:180].decode('utf-8','replace')
    except Exception as err:
        row['error']=repr(err)
    return name,row
with ThreadPoolExecutor(max_workers=8) as pool:
    result=dict(pool.map(get,targets.items()))
out=p/'4762-round111-probe-receipts.json'
out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
for tag,row in result.items():print(tag,row.get('http'),row.get('bytes'),row.get('head',row.get('error','')))
print(sha256(out.read_bytes()).hexdigest())
