"""Verify anchor of each public product's funding schedule before either registered entry."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import urlopen
from time import time_ns
from roster_books import *

def capture(s):
    end=SLOTS[0]//3600*3600
    url='https://cdn-ind.testnet.deltaex.org/v2/history/candles?'+urlencode(dict(symbol='FUNDING:'+s,resolution='1m',start=end-86400,end=end))
    start=time_ns()
    with urlopen(url,timeout=15) as resp:raw=resp.read()
    finish=time_ns();p=SCRATCH/f'funding-{s}.json';p.write_bytes(raw)
    points=sorted((int(r['time']),str(r['close'])) for r in json.loads(raw)['result']);by=dict(points)
    assert len(points)==len(by)
    return dict(url=url,start=start,finish=finish,sha256=sha(raw),symbol=s,points=points)

def establishes(obj,terms,t):
    # The official current interval plus actually observed positive evidence of grid alignment.
    period=int(terms['product_specs']['rate_exchange_interval'])
    assert period>0
    by=dict(obj['points']);crosses=[u for u,p in by.items() if u-60 in by and D(p)!=D(by[u-60])]
    return {'period':period,'observed_changes':crosses,'consistent':bool(crosses) and all(u%period==0 for u in crosses),
            'hold_clear':t//period==(t+600)//period,'available_before_entry':obj['finish']/1e9<t}
if __name__=='__main__':
    source=SCRATCH/'funding-evidence.json'
    if not source.exists():
        with ThreadPoolExecutor(len(FIVE)) as ex:results=list(ex.map(capture,FIVE))
        save(source,{r['symbol']:r for r in results})
    rows=read(source);p=read(SCRATCH/'products.json')['products']
    for s,r in rows.items():
        q=establishes(r,p[s],SLOTS[0]);print(s,len(r['points']),q['period'],len(q['observed_changes']),q['consistent'])
