from pathlib import Path
import sys,json,gzip
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from collections import defaultdict
from urllib.parse import urlparse,parse_qs
root=Path(__file__).resolve().parent
import argparse
cli=argparse.ArgumentParser();cli.add_argument('--raw-cache',type=Path,help='Optional directory of original public production response bodies.');opts=cli.parse_args()

from openlot_802_transfer import trial
def sha(b):return sha256(b).hexdigest()
def read(p):return json.loads(gzip.decompress((root/p).read_bytes()))
orig=json.loads((root/'round6-results.json').read_bytes(),parse_float=D)
products=read('openlot_802_market.json.gz')['products']
cache=opts.raw_cache
portable=read('deleveraging_1m_evidence.json.gz')
expected=read('deleveraging_1m_results.json.gz')
assert sha((root/'deleveraging_1m_protocol.md').read_bytes().replace(b'\r\n',b'\n'))=='1069fc217ee739db69b83d0801251a5aa4c3428a3fb43da48014058da3f036ee'
out={};rr=[];tot=defaultdict(lambda:D(0));digs={};urls={}
for block,B in orig['blocks'].items():
 vals=B['rules']['deleveraging_reversal'];rr+=vals['baskets'];events=vals['baskets']
 stats=out[block]={'counters':vals['counters'],'events':[]};tset={b['entry'] for b in events}
 if not events:continue
 tape=defaultdict(dict)
 for v,files in [('demo',[f'native_reactivation_{block}_demo_{i}.json.gz' for i in (1,2)]),('production',['seasonal_room_07_production.json.gz' if block=='july' else 'seasonal_room_08_production.json.gz'])]:
  for fn in files:
   digs[fn]=sha((root/fn).read_bytes())
   for page in read(fn):
    url=page['url'];qs=parse_qs(urlparse(url).query);start,end=(int(qs[x][0]) for x in ('start','end'))
    if not any(start<=t+600 and end>=t-60 for t in tset):continue
    urls[url]=page['response_sha256']
    if v=='production':
     assert portable[url]['sha256']==page['response_sha256']
     rows=portable[url]['rows']
     if cache is not None:
      raw=gzip.decompress((cache/(sha(url.encode())+'.gz')).read_bytes());assert sha(raw)==page['response_sha256']
      full=json.loads(raw)['result']
      assert rows==[z for z in full if any(t-60<=z['time']<=t+600 for t in tset)]
    else:rows=[dict(zip(('time','open','high','low','close','volume'),z)) for z in page['rows']]
    d=tape[v,'1m',page['symbol']]
    for z in rows:
     if any(t-60<=z['time']<=t+600 for t in tset):assert d.setdefault(z['time'],z)==z
 for ev in events:
  t=ev['entry']; side={};st={};old_net=0
  assert all(tm%3600 for tm in range(t,t+601,60))
  for leg in ev['legs']:
   sym=leg['symbol'];sg=leg['side'];side[sym]=sg
   p,q,sz=(D(leg[k]) for k in ('entry_price','exit_price','quantity'));assert sz==3*D(products['demo'][sym]['contract_value'])
   move=sz*sg*(q-p);fee=(p+q)*sz*D('.00059');drag=(p+q)*sz*D('.00030');assert abs(move-leg['gross'])<D('1e-9') and abs(fee-leg['fee'])<D('1e-9')
   st[sym]=move-D('1.5')*(fee+drag);old_net+=move-fee-drag
   tot[(block,sym)]+=st[sym]
  assert len(st)==4 and abs(old_net-(ev['gross']-ev['fee']-ev['drag']))<D('1e-9')
  cmp={}
  for v in ('demo','production'):
   cmp[v]={}
   for arm in ('candidate','all_long','reversed'):
    z=trial(dict(t=t,sides=side),products[v],tape,v,arm,D(ev['cash_before']),D(ev['daily_loss_before']))
    o={'status':z['status']};cmp[v][arm]=o
    if z['status']=='missing_entry_volume':o['insufficient_entry']=[s for s in st if tape[v,'1m',s].get(t,{'volume':0})['volume']<3]
    if z['status']=='inactive_planning_minute':o['insufficient_prior']=[s for s in st if tape[v,'1m',s].get(t-60,{'volume':0})['volume']<=0]
    if 'legs' in z:o['leg_status']={s:leg['status'] for s,leg in z['legs'].items()}
    if z['status']=='modeled':
     er={s: (3*D(products[v][s]['contract_value'])*((sg if arm=='candidate' else 1 if arm=='all_long' else -sg)*(D(str(z['legs'][s]['exit']))-D(str(z['legs'][s]['entry'])))-(D(str(z['legs'][s]['exit']))+D(str(z['legs'][s]['entry'])))*D('.001335'))) for s,sg in side.items()}
     o['stress']=sum(er.values());assert abs(o['stress']-D(str(z['stress'])))<D('1e-9')
     o['base']=D(str(z['net']));o['gross']=D(str(z['gross']));o['stress_per_coin']=er
  stamp=datetime.fromtimestamp(t,timezone.utc).isoformat()
  stats['events'].append(dict(t=t,utc=stamp,sides=side,original_stress=st,original_net=old_net,minute=cmp))
  print(stamp,'orig',old_net,sum(st.values()),st)
  for v,arms in cmp.items():print(v,[(a,z['status'],z.get('stress'),z.get('insufficient_entry',z.get('insufficient_prior'))) for a,z in arms.items()])
print('July stress by coin',[(c,x) for (b,c),x in tot.items() if b=='july'])
out={'blocks':out,'inputs':digs,'pages':urls,'original':sha((root/'round6-results.json').read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')),'products':sha((root/'openlot_802_market.json.gz').read_bytes())}
assert set(portable)=={u for u in urls if 'api.india.delta.exchange' in u}
assert json.loads(json.dumps(out,default=str))==expected
print('Verified original settlement cohort, protected minute trials, and three clock-level funding exclusions.')
