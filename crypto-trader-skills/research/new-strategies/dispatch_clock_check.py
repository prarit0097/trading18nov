from pathlib import Path
import sys, gzip,json
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from fractions import Fraction
root=Path(__file__).resolve().parent;sys.path.insert(0,str(root))
from paired_clock import arm,FIVE,T,at,public_checks,calibrated
from paired_clock_checks import inspect,provider_bounds,evidence_index
from roster_books_checks import verify_budget
def sha(buf):return sha256(buf).hexdigest()
def packed(n):return json.loads(gzip.decompress((root/n).read_bytes()))
z=packed('paired_clock_inputs.json.gz');old=packed('paired_clock_results.json.gz')
wire=root/'paired_clock_wire.jsonl.gz';wirebin=gzip.decompress(wire.read_bytes());rr=[json.loads(x) for x in wirebin.splitlines()];idx=evidence_index(rr)
assert sha(wire.read_bytes())==old['wire_sha256']==z['wire_sha256'] and sha(wirebin)==z['original_sha256']
assert sha((root/'paired_clock_inputs.json.gz').read_bytes())==old['inputs_sha256']
assert [r['sequence'] for r in rr]==list(range(len(rr))) and len(rr)==z['terminal']['records']
assert rr[-1]['message']['reason']=='deadline' and all(a['wall_ms']<=b['wall_ms'] and a['mono_us']<=b['mono_us'] for a,b in zip(rr,rr[1:]))
terms=z['products']['products'];ref=z['source']['reference'];checks=Counter();cases=[];late_cases={}
for i,e in enumerate(old['cases']):
 t=e['t'];assert t==T[i];pre=z['probes'][str(t)];fresh=e['fresh'];d=provider_bounds(pre,ref,t,True);inspect(fresh,idx,terms,t,d,checks)
 options=sorted(tuple(sorted(r['sides'])) for r in fresh['options'] if all(sg==1 for sg in r['sides'].values()))
 event=dict(t=t,block=i//10+1,roster=list(options[0]) if options else None);cases.append(event)
 if not options:continue
 ss=options[0];initial={s:fresh['per_coin'][s]['sides'] for s in FIVE}
 event['original_caps']={s:initial[s]['1']['caps'] for s in ss}
 obs={}
 for dt in range(1,5):
  target=t+dt
  b=calibrated(pre,ref,target,True)['range_ms'];ind=provider_bounds(pre,ref,target,True);assert max(abs(float(x)-y) for x,y in zip(ind,b))<.001
  if rr[-1]['wall_ms']+b[0]<=target*1000:obs[dt]=None;continue
  # Re-evaluate both channels through the conservative envelope using the t-only probe and independent wire/time arithmetic.
  raw=at(target,rr,FIVE,b);scored=public_checks(raw,terms,initial)
  independent=arm(rr,terms,target,pre,ref);inspect(independent,idx,terms,target,ind,checks)
  one={}
  for s in ss:
   v=scored[s]['1'];new=independent['per_coin'][s]['sides']['1']
   assert v['caps']==new['caps']
   grow=any(Fraction(c)>Fraction(p) for c in new['caps'] for p in event['original_caps'][s])
   expected=set(new['reasons'])|({'would_chase_original_cap'} if grow else set())
   assert set(v['reasons'])==expected
   one[s]=dict(reasons=sorted(expected),caps=v['caps'])
  obs[dt]=one
 for a,offsets in [('parallel',(1,1,1,1)),('serial',(1,2,3,4)),('late',(4,4,4,4))]:
  legs={s:{'dt':d,'reasons':None if obs[d] is None else obs[d][s]['reasons']} for s,d in zip(ss,offsets)}
  flags=[(s,x['reasons']) for s,x in legs.items() if x['reasons']]
  status='failed' if flags else 'uncovered' if any(x['reasons'] is None for x in legs.values()) else 'pass'
  if status=='pass':
   caps={s:list(map(D,obs[dt][s]['caps'])) for s,dt in zip(ss,offsets)}
   assert verify_budget(ss,dict.fromkeys(ss,1),caps,terms)
  item=dict(status=status,legs=legs,first_failure=flags[0][0] if flags else None)
  if a=='late':
   late_cases[t]=item
  else:
   event[a]=item
def summary(ls):
 a=[r for r in ls if r['roster']];z={'offered':len(ls),'rostered':len(a)}
 for k in ('parallel','serial'):
  z[k]=dict(Counter(r[k]['status'] for r in a))
  zz=Counter()
  for r in a:
   for s,x in r[k]['legs'].items():zz.update(x['reasons'] or [])
  z[k+'_leg_flags']=dict(zz)
 z['paired']={f'{x}/{y}':n for (x,y),n in Counter((r['parallel']['status'],r['serial']['status']) for r in a).items()}
 return z
out={'blocks':{str(n):summary([r for r in cases if r['block']==n]) for n in (1,2,3)},'all':summary(cases),'cases':cases,'source':{f:sha((root/f).read_bytes()) for f in ('paired_clock_inputs.json.gz','paired_clock_results.json.gz','paired_clock_wire.jsonl.gz')},'independent_checks':dict(checks)}
out['protocol_lf_sha256']=sha((root/'dispatch_clock_protocol.md').read_bytes().replace(b'\r\n',b'\n'))
assert out==packed('dispatch_clock_results.json.gz')
print('Independent time, depth, frozen cap and portfolio rechecks agreed:',out['all']['paired'],out['independent_checks'])

def delayed_summary(entries):
 arms=('parallel','serial','late')
 rostered=[r|{'late':late_cases[r['t']]} for r in entries if r['roster']]
 combinations=Counter(','.join(r[a]['status'] for a in arms) for r in rostered)
 flags={a:dict(Counter(reason for r in rostered for leg in r[a]['legs'].values()
                       for reason in (leg['reasons'] or []))) for a in arms}
 transitions=Counter()
 for r in rostered:
  for s in r['roster']:
   before=tuple(r['serial']['legs'][s]['reasons'])
   after=tuple(r['late']['legs'][s]['reasons'])
   transitions[str((before,after))]+=1
 return dict(combinations=dict(combinations),recorded_flags=flags,serial_vs_same_age_flags=dict(transitions))

delay_protocol=(root/'dispatch_clock_delay4_protocol.md').read_bytes().replace(b"\r\n",b"\n")
assert sha(delay_protocol)=="f8661dda52e51b01fc1cc443fd7ed21e32bcf5fa1f3c32feb850e1993eda65ef"
extension={str(n):delayed_summary([r for r in cases if n==0 or r['block']==n]) for n in range(4)}
assert extension==json.loads((root/'dispatch_clock_delay4_results.json').read_bytes())
print('Equal-final-time snapshot comparison agreed:',extension['0']['combinations'])
