from pathlib import Path
from collections import defaultdict
from tempfile import TemporaryDirectory
import json,gzip,sys,inspect
from hashlib import sha256
ROOT=Path(__file__).resolve().parent; SRC=ROOT; F=Path('F:/Trade-research-scratch');sys.path[:0]=[str(SRC),str(SRC.parents[1])]
import reversal_price_source as prior
from grid_release import load,seal
from rolloff import archives,utc_date
from holdout_calendar import COINS
def h(b):return sha256(b).hexdigest()
def row(x):return dict(zip(('time','open','high','low','close','volume'),x))
def raw():
    aug,ah=archives('august','seasonal_room_08_production.json.gz');nov=defaultdict(dict);nh={};conflicts=set()
    def put(v,s,r):
        series=nov[v,'1m',s];t=r['time']
        if t in series and series[t]!=r:conflicts.add((v,s,t))
        else:series[t]=r
    start=utc_date('2026-11-11');end=start+864000
    allowed=set(COINS)|{'MARK:'+s for s in COINS}
    for part in load(SRC/'crosslead_v2_manifest.json')['nov11_20']:
        if part['end']<=start or part['start']>=end:continue
        b=(F/'crosslead_v2'/part['file']).read_bytes();assert h(b)==part['sha256'];nh['crosslead_demo_'+part['file']]=h(b)
        page=json.loads(gzip.decompress(b))
        for sym in sorted(allowed):
            for x in page[sym]:
                if start<=x[0]<end:put('demo',sym,row(x))
    p=SRC/'calendar_impulse_inputs.json.gz';assert h(p.read_bytes())=='f5f1024fb32d261a4fb770d32ab806b25062496286fd5ea9d20888fd82c28b93'
    receipts=load(p)['blocks']['nov11_20']['production']['receipts'];assert len(receipts)==80
    for receipt in receipts:
        url=receipt['url'];sym=receipt['symbol'];assert sym in allowed and receipt['resolution']=='1m' and url.startswith('https://api.india.delta.exchange/v2/history/candles?')
        b=gzip.decompress((F/'calendar_impulse'/(h(url.encode())+'.gz')).read_bytes());assert h(b)==receipt['response_sha256'];nh[url]=h(b)
        z=json.loads(b);assert z['success'] and len(z['result'])==receipt['source_rows']
        for r in z['result']:
            assert start<=r['time']<end
            put('production',sym,row([r[k] for k in ('time','open','high','low','close','volume')]))
    for v,s,t in conflicts:nov[v,'1m',s].pop(t,None)
    return {'august':(aug,ah),'november':(nov,nh)},len(conflicts)
def generate(markets):
    # The only change to the original native prefix generator is its registered date list and market-map adapter.
    fn=inspect.getsource(prior.generator);old="[('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]"
    assert fn.count(old)==1
    fn=fn.replace(old,"[('august','2026-08-11',None),('november','2026-11-11',None)]")
    env=dict(prior.generator.__globals__);env['archives']=lambda label,unused:markets[label];exec(compile(fn,'<pinned-date-transfer>','exec'),env)
    with TemporaryDirectory(dir=F,prefix='reversal-transfer-') as td:obj=env['generator'](Path(td))
    original=load(SRC/'reversal_price_source.json.gz')['source_hashes'];assert obj['source_hashes']==original
    return obj
if __name__ == '__main__':
    primary = SRC / 'reversal_price_source.py'
    assert h(primary.read_bytes().replace(b'\r\n', b'\n')) == 'ac3d7e31551a6f5b658e82fd90aa1ea23cac61d813a7cc628714eaeaeb3c233b'
    assert h((SRC / 'reversal_price_source.json.gz').read_bytes()) == 'ca0590472fdeaf0c6a8584cc2f33f3a96cbd06144d3de88de565e5f500373622'
    markets, conflicts = raw()
    assert conflicts == 0
    rebuilt = generate(markets)
    assert json.loads(json.dumps(rebuilt)) == load(SRC / 'reversal_transfer_source.json.gz')
    print('Native source prefixes and all block classifications reproduced.')
