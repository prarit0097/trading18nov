from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import io
import json
import sys

ROOT=Path(__file__).resolve().parent
ARCHIVE=Path(sys.argv[1])/'archive'
D=lambda value:Decimal(str(value))
def utc_us(s):
    a=datetime.fromisoformat(s.replace('Z','+00:00'))-datetime(1970,1,1,tzinfo=timezone.utc)
    return (a.days*86400+a.seconds)*1_000_000+a.microseconds
def stream(name):
    raw=(ROOT/name).read_bytes()
    pin=json.loads((ROOT/'wire-input1204.json').read_bytes())[name]['sha256']
    assert sha256(raw).hexdigest()==pin
    return [(utc_us(t),json.loads(p)) for r in raw.decode().splitlines() if r.strip()
            for t,p in [r.split(' ',1)]]
def hits(symbol,start,end):
    name=f'{symbol}-trades-2022-07-01.zip'
    with ZipFile(ARCHIVE/name) as z,z.open(z.namelist()[0]) as f:
        return [ {'id':r[0],'price':r[1],'qty':r[2],'time_us':int(r[4])*1000,
                  'side':'sell' if r[5]=='True' else 'buy'}
                 for r in csv.reader(io.TextIOWrapper(f,encoding='utf8')) if start<int(r[4])*1000<=end ]

quotes=stream('bookTicker-1204-29.ndjson')
deltas=stream('depth-1204-29.ndjson')
q=lambda sym,at: [(t,r['data']) for t,r in quotes if r['data']['s']==sym and t<=at][-1]
book=lambda sym,at: [(t,r['data']) for t,r in deltas if r['data']['s']==sym and t<=at][-1]

anchor=1656635368040000
eth_out=1656635369200000
btc_out=1656635369280000
mint,ma=q('ETHDAI',anchor)
assert D(ma['a'])>D('1093.78')
emt,em=q('ETHBTC',eth_out)
e_at,e=book('ETHBTC',eth_out)
assert D(em['b'])==D('.053425')
assert dict(map(lambda x:(D(x[0]),D(x[1])),e['b']))[D('.053425')]==D('2.4167')
et=hits('ETHBTC',e_at,eth_out)
eth_burn=sum(D(r['qty']) for r in et if r['side']=='sell' and D(r['price'])==D('.053425'))
eth_after=D(em['B'])-eth_burn
assert eth_after==D('2.358') and eth_after>=D(2)

bmt,bm=q('BTCDAI',btc_out)
b_at,b=book('BTCDAI',btc_out)
assert D(bm['b'])==D('20564.52') and D(bm['B'])==D('.03')
levels={}
previous=None
for t,r in deltas:
    d=r['data']
    if d['s']!='BTCDAI' or t<1656635368693940 or t>btc_out:
        continue
    if previous is not None:
        assert d['U']==previous+1
    previous=d['u']
    for p,a in d['b']:
        levels[D(p)]=D(a)
assert levels[D('20564.52')]==D('.03')
assert levels[D('20561.38')]==D('.22943')>=D('.07685')
bt=hits('BTCDAI',b_at,btc_out)
assert not bt
witness={'maker':{'submission_us':anchor,'latest_public_bbo_us':mint,'bbo':ma},
         'ethbtc':{'submission_us':eth_out,'latest_public_bbo_us':emt,'bbo':em,'last_l2_us':e_at,
                   'official_signed_trades_after_last_l2':et,'conservative_size_after_all_public_sells_eth':str(eth_after)},
         'btcdai':{'submission_us':btc_out,'latest_public_bbo_us':bmt,'bbo':bm,'last_l2_us':b_at,
                   'depth_id':previous,'official_prints_between_l2_and_arrival':bt,
                   'required_visible_size':[['20564.52','0.03'],['20561.38','0.07685']],
                   'observed_size':[['20564.52','0.03'],['20561.38','0.22943']]}}
(ROOT/'independent-wire1204.json').write_text(json.dumps(witness,indent=2)+'\n',encoding='utf8',newline='\n')
print('All maker and flat sensitivity exit ladders independently corroborated by public wire and official prints')

