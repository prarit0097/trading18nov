import hashlib
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
RESEARCH=HERE.parents[1]
BASE='https://data.binance.vision/data/futures/um'
MONTHS=(*(f'2023-{i:02}' for i in range(1,13)), '2024-01')
inputs=[]


def add(url,name,folder=HERE,checksum=False):
    inputs.append((url,name,folder))
    if checksum:
        inputs.append((url+'.CHECKSUM',name+'.CHECKSUM',folder))


for sym in ('BTCUSDT','ETHUSDT'):
    for m in MONTHS:
        f=f'{sym}-1h-{m}.zip'
        add(f'{BASE}/monthly/klines/{sym}/1h/{f}',f,RESEARCH/'round85'/'rsi2823'/'public',True)
        folder=(HERE if sym=='ETHUSDT' or m in ('2023-01','2023-02','2023-12') else
                RESEARCH/'round89'/'rsi2823' if m.startswith('2023') else RESEARCH/'round88'/'ngas3845')
        f=f'{sym}-fundingRate-{m}.zip'
        add(f'{BASE}/monthly/fundingRate/{sym}/{f}',f,folder,True)
        f=f'{sym}-1m-{m}.zip'
        prefix='markPriceKlines-' if sym=='BTCUSDT' and m=='2024-01' else 'mark-'
        add(f'{BASE}/monthly/markPriceKlines/{sym}/1m/{f}',prefix+f,folder,True)
    f=f'{sym}-1h-2023-02-24.zip'
    add(f'{BASE}/daily/markPriceKlines/{sym}/1h/{f}','mark-'+f,RESEARCH/'round88'/'fmz5530',True)
    for alias,step in [('funding',28800000),('index',3600000),('swap',3600000)]:
        query={'detail':'true','round':'true','event':'feed','eid':'Futures_Binance','period':step,
               'symbol':sym[:-4]+'_USDT.'+alias,'from':1673308800,'to':1705420800,'feeder':'local','depth':5,'trades':0,'custom':0}
        add('https://q.fmz.com/data/history?'+urllib.parse.urlencode(query), f'{sym}-native-{alias}.json')

GITHUB='https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/'
SOURCE=GITHUB+urllib.parse.quote('多时间框架趋势追踪组合信号策略Multi-Timeframe-Trend-Tracking-Strategy.md')
add(SOURCE,'source4098.md')
add('https://www.fmz.com/upload/asset/16b784a24e2c97c28cb.png','publisher4098.png')


def locate(url,name,alternate):
    local=HERE/name
    if local.is_file():
        return local
    other=alternate/name
    if other.is_file():
        return other
    with urllib.request.urlopen(url,timeout=30) as response:
        data=response.read(6_000_001)
        assert len(data)<6_000_000,name
    local.write_bytes(data)
    return local


def run(item):
    url,name,folder=item
    for i in range(2):
        try:
            p=locate(url,name,folder)
            with p.open('rb') as stream:
                return name,{'url':url,'size':p.stat().st_size,'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}
        except Exception as exc:
            if i==1:
                return name,{'url':url,'error':str(exc)}


with ThreadPoolExecutor(8) as pool:
    out=dict(pool.map(run,inputs))
errors=[(key,value['error']) for key,value in out.items() if 'error' in value]
print('public archive inputs',len(out),'errors',errors)
assert not errors
(HERE/'data4098.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8',newline='\n')
