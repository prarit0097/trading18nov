from pathlib import Path
from hashlib import sha256
from datetime import datetime,timezone
from decimal import Decimal as D
import json,gzip,sys
from collections import defaultdict
here=Path(__file__).resolve().parent
root=here
def h(name):return sha256((root/name).read_bytes()).hexdigest()
def read(name):return json.loads(gzip.decompress((root/name).read_bytes()),parse_float=D)
r=read('option_flow_results.json.gz');a=read('option_flow_delta.json.gz');assert h('option_flow_delta.json.gz')==r['market'] and h('option_flow_inputs.json.gz')==r['source']
days={}; logs={}
for label,b in r['blocks'].items():
 for v in ('demo','production'):
  m={s:{q[0]:q[1:] for q in values} for s,values in a['blocks'][label][v].items()}
  for e in b[v]['events']:
   t=e['t'];k=datetime.fromtimestamp(t,timezone.utc).date().isoformat(); sig=e['direction']
   assert e['account']['status']==e['standalone']['candidate']['status']
   tracks={};raw={}
   for name,z in e['standalone'].items():
    if z['status']!='settled':tracks[name]=None;continue
    assert z['reserve']['margin']<=D('136.80')*D('.8') and z['reserve']['planned_loss']<=30
    P=z['model'];got={};qsg=sig if name=='candidate' else 1 if name=='long' else -sig
    for s,x in P['legs'].items():
     assert x['status']=='modeled'
     bq=m[s][t];eq=m[s][x['exit_evidence_clock']];assert bq[4]>=3 and eq[4]>=3 and bq[0]==x['entry']
     q=3*D(a['products'][v][s]['contract_value']);ex=x['exit']
     if x['reason']!='target':assert ex==eq[0]
     else:assert qsg*(ex-eq[0])<=0
     g=q*qsg*(ex-bq[0]);n=q*(ex+bq[0]);net=g-n*D('.00089');st=g-n*D('.001335')
     assert abs(net-x['net'])<D('1e-8')
     got[s]=(net,st)
    net,stress=map(sum,zip(*got.values()));assert abs(stress-P['stress'])<D('1e-8')
    tracks[name]={'net':net,'stress':stress};raw[name]=got
   if tracks['candidate'] is not None:
    assert abs(e['account']['model']['stress']-tracks['candidate']['stress'])<D('1e-8')
   logs[f'{t}_{v}']=dict(t=t,date=k,venue=v,sign=sig,arm=tracks,legs=raw.get('candidate'),status=e['standalone']['candidate']['status'])
for v in ('demo','production'):
 groups=defaultdict(list)
 for z in logs.values():
  if z['venue']==v:groups[z['date']].append(z)
 for k,ls in groups.items():
  complete=[x['arm'] for x in ls if all(y is not None for y in x['arm'].values())]
  st={a:sum(x[a]['stress'] for x in complete) for a in ('candidate','long','reverse')} if complete else None
  days.setdefault(v,{})[k]=dict(offered=len(ls),matched=len(complete),stress=st)
d={'result':h('option_flow_results.json.gz'),'raw':logs,'days':days}
d['protocol_lf_sha256']=sha256((here/'option_flow_days_protocol.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()
assert json.loads(json.dumps(d,default=str))==read('option_flow_days_results.json.gz')
for v,g in days.items():
 valid=[z['stress'] for z in g.values() if z['matched']]
 print(v,[(k,z['offered'],z['matched'],z['stress']) for k,z in g.items()])
 print('total',sum(z['candidate'] for z in valid),'remove best',sum(z['candidate'] for z in valid)-max(z['candidate'] for z in valid),'strictly best',sum(z['candidate']>max(z['long'],z['reverse']) for z in valid))
for k,x in logs.items():
 if x['date']=='2026-11-27':print('nov27',x['venue'],x['legs'])
