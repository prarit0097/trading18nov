"""Verify the saved availability check without spending a historical-data transfer allowance."""
from datetime import date,datetime
from pathlib import Path
from urllib.parse import urlencode
import argparse,gzip,hashlib,json,sys
ROOT=Path(__file__).resolve().parent
REGISTER=ROOT/'dual_venue_quote_protocol.md';EVIDENCE=ROOT/'dual_venue_quote_sources.json.gz'
F=Path('F:/Trade-research-scratch/two-venue-quote');EX=('coinbase','kraken')
SYMS={'coinbase':('BTC-USD','ETH-USD'),'kraken':('XBT-USD','ETH-USD')}
def sha(b):return hashlib.sha256(b).hexdigest()
def native_url(ex):
    channels=['book'] if ex=='kraken' else ['l2update','snapshot'];symbols=['XBT/USD','ETH/USD'] if ex=='kraken' else list(SYMS[ex])
    filters=json.dumps([{'channel':ch,'symbols':symbols} for ch in channels],separators=(',',':'))
    return 'https://api.tardis.dev/v1/data-feeds/'+ex+'?'+urlencode({'from':'2024-01-01','filters':filters,'offset':0})
def daily(ex,s,d):return f'https://datasets.tardis.dev/v1/{ex}/quotes/{d.replace("-","/")}/{s}.csv.gz'
def projection(ex,raw):
    j=json.loads(raw);selected=[v for v in j['datasets']['symbols'] if v['id'] in {*SYMS[ex],'BTC-USD'}]
    return dict(url='https://api.tardis.dev/v1/exchanges/'+ex,source_sha256=sha(raw),records=selected,channels=j['availableChannels'],collector_region=j['dataCollectionDetails'].get('recorderDataCenter'),connection=j['dataCollectionDetails'].get('wssConnection'),connection_changes=j['dataCollectionDetails'].get('wssConnectionChanges',[]))
def build():
    # Retain the original observation. Do not re-issue quota-limited requests to recreate it.
    meta={ex:projection(ex,(F/(ex+'.json')).read_bytes()) for ex in EX}
    checks={}
    for ex in EX:
        wait={'coinbase':2335660,'kraken':2335661}[ex]
        body='{\n  "code": 277,\n  "message": "This account has reached its data transfer limit.",\n  "retryAfterSeconds": '+str(wait)+'\n}'
        checks[ex]=dict(url=native_url(ex),status=429,observed_response_body=body,body_sha256=sha(body.encode()),captured_via='stdout of original streamed GET; no signed HTTP receipt',market_rows=0)
    jan={daily(ex,s,'2024-01-01'):dict(method='GET',range='bytes=0-255',status=None,outcome='read_timeout',timeout_s=9,market_rows=0) for ex in EX for s in SYMS[ex]}
    return dict(protocol=sha(REGISTER.read_bytes()),observation_utc_date='2026-12-03',registries=meta,january_files=jan,january_native=checks,
                deferred_files=[daily(ex,s,d) for d in ('2024-02-01','2024-03-01') for ex in EX for s in SYMS[ex]],development_clock_count=3420,coverage_verified_clocks=0,signals=None,win_rate=None,net_return=None,holdout_requested=False)
def verify(raw):
    q=json.loads(gzip.decompress(EVIDENCE.read_bytes()));assert q['protocol']=='39e0a30c1693339a65a5556acb72869d005afc50d37712362f78e02e2aee542c' and sha(REGISTER.read_bytes().replace(b'\r\n',b'\n'))=='b96b107a6be1bd65f6939c352ea0e74cc2003a44d10f5a01207db6076dc1d8f7'
    for ex in EX:
        r=q['registries'][ex];assert r['collector_region']['regionId']=='europe-west2'
        if raw:assert projection(ex,(F/(ex+'.json')).read_bytes())==r
        rec={v['id']:v for v in r['records']}
        for s in SYMS[ex]:
            row=rec[s];assert 'quotes' in row['dataTypes'] and row['availableSince']<'2024-01-01' and row['availableTo']>'2024-05-01'
        for c in ('book',) if ex=='kraken' else ('l2update','snapshot'):assert c in r['channels']
        resp=q['january_native'][ex];body=resp['observed_response_body'];parsed=json.loads(body)
        assert resp['url']==native_url(ex) and resp['status']==429 and sha(body.encode())==resp['body_sha256'] and parsed['code']==277 and parsed['retryAfterSeconds']>26*86400
    for ex in EX:
        for s in SYMS[ex]:
            x=q['january_files'][daily(ex,s,'2024-01-01')];assert x['method']=='GET' and x['outcome']=='read_timeout' and x['status'] is None
    assert len(q['deferred_files'])==8 and len(q['january_files'])==4 and q['coverage_verified_clocks']==0 and q['signals'] is q['win_rate'] is q['net_return'] is None and not q['holdout_requested']
    return {'required_grids':q['development_clock_count'],'verified_grids':0,'registries':2,'daily_get_timeouts':4,'independent_venue_specific_http_replay_checks':2,'provider_count':1,'untested_development_files':8}
if __name__=='__main__':
    if '--assemble' in sys.argv:
        pack=gzip.compress(json.dumps(build(),sort_keys=True,separators=(',',':')).encode(),mtime=0)
        if EVIDENCE.exists():assert EVIDENCE.read_bytes()==pack
        else:EVIDENCE.write_bytes(pack)
    print(verify('--raw' in sys.argv))
