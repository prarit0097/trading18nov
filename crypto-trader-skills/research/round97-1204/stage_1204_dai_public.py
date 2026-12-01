from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import csv
import gzip
import json
import re
import sys

ROOT=Path(__file__).resolve().parent
if len(sys.argv) != 2:
    raise SystemExit("Usage: python stage_1204_dai_public.py <pinned source Markdown>")
SOURCE=Path(sys.argv[1])
raw=SOURCE.read_bytes()
assert sha256(raw).hexdigest()=='3643778b0d91207ff548bb25b594067a545fa298245f0fd3027f1acdfe59fb36'
settings=dict(maxElapse=60,pricePrecisions='1,1,1',amountPrecisions='1,1,1',runMode=0,placePriceRatio=.8,
              cancelPriceRatio=.2,minTakerAmount=1,maxTakerAmount=1,buyMaxTakerAmount=1000,sellMaxTakerAmount=1000,
              restoreData=False)
source=re.search(r'\x60{3} javascript\r?\n([\s\S]*?)\r?\n\x60{3}',raw.decode('utf8'))[1]
(ROOT/'1204.md').write_bytes(raw)
(ROOT/'job.json').write_bytes((json.dumps({'source':source,'settings':settings},sort_keys=True)+'\n').encode('utf8'))
suite=json.loads((ROOT/'market-screen1204.json').read_bytes())
dai=next(row for row in suite['routes'] if row['day']=='2022-07-01' and row['route'][0]=='ETHDAI')
w=dai['profiles'][0]['best_strict']['500000']
FORMAT='2022-07-01-{symbol}-{kind}.csv.gz'
inputs=json.loads((ROOT/'market-inputs1204.json').read_bytes())
day=dai['day']


def rows(symbol,kind,start,stop):
    name=FORMAT.format(symbol=symbol,kind=kind)
    p=ROOT/'archive'/name
    assert sha256(p.read_bytes()).hexdigest()==inputs[name]['sha256']
    prev=None
    result=[]
    with gzip.open(p,'rt',newline='', encoding='utf8') as file:
        for row in csv.DictReader(file):
            event=int(row['timestamp'])
            at=max(event,int(row['local_timestamp']))
            if at>stop:
                break
            if kind=='book_snapshot_5':
                bids,asks=([[float(row[f'{s}[{i}].price']),float(row[f'{s}[{i}].amount'])]
                            for i in range(5) if row[f'{s}[{i}].price'] and row[f'{s}[{i}].amount']] for s in ('bids','asks'))
                if min(len(bids),len(asks))<5 or bids[0][0]>=asks[0][0]:
                    continue
                r=[at,event,bids,asks]
            else:
                r=[at,event,row['id'],row['side'],float(row['price']),float(row['amount'])]
            if at<start:
                prev=r
                continue
            if not result and prev and kind=='book_snapshot_5':
                result.append(prev)
            result.append(r)
    assert result
    return result


anchor=w['candidate_decision_us']
stop=anchor+45_000_000
stage={
    'product':dai['route'], 'names':['Binance']*3, 't0':anchor,'end':stop,
    'trigger_window':{'at_launch':{'maker_ask':w['prior_maker_ask']},'witness':w},
    'books':[rows(sym,'book_snapshot_5',anchor-1_000_000,stop) for sym in dai['route']],
    'trades':[rows(dai['route'][0],'trades',anchor-1_000_000,stop)]
}
assert all(book[0][0]<=anchor<=book[-1][0] for book in stage['books'])
pack={'id':1204,'default_settings':settings,'windows':[stage],'latency_us':20_000}
(ROOT/'runtime-input1204.json.gz').write_bytes(gzip.compress(json.dumps(pack,separators=(',',':')).encode(),mtime=0))
print('Native candidate', datetime.fromtimestamp(anchor/1e6,timezone.utc), [len(x) for x in stage['books']],len(stage['trades'][0]),flush=True)

