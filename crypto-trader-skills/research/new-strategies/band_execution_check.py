"""Reproduce the one fixed #5710 demo observation and its matched public venue/side controls."""
import sys, json, gzip, hashlib
from pathlib import Path
from decimal import Decimal as D
from datetime import datetime,timezone
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from rolloff import archives
from openlot_802_transfer import plan_batch, reserve, CASH, DRAG
from residual_minute import levels
def read(n):return json.loads(gzip.decompress((root/n).read_bytes()))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def protocol_hash():
    # The original Powershell text used CRLF. Restore it before verifying the registered marker.
    raw=(root/'band_execution_protocol.md').read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    return hashlib.sha256(raw).hexdigest()
def dec(x):return D(str(x))
res=read('band_excess_results.json.gz'); b=res['blocks']['november']; hashes=b['archive_hashes']
maps,hs=archives('november','seasonal_room_production.json.gz')
assert hs==hashes
terms=read('openlot_802_market.json.gz')['products']
model=b['models']['gated']
events=[x for x in model['demo']['candidate']['events'] if x['standalone']['status']=='modeled']
assert len(events)==1
t=events[0]['t']; e=next(x for x in b['events'] if x['ok'] and x['t']==t)
results={}
for venue in ('demo','production'):
 for arm in ('candidate','all_long','reversed'):
  sides={s:side if arm=='candidate' else 1 if arm=='all_long' else -side for s,side in e['sides'].items()}
  inputs=[]; previous={}
  for s,sg in sides.items():
   m=terms[venue][s]; prev=maps[venue,'1m',s][t-60];mid=dec(prev['close']);assert prev['volume']>0
   inputs.append((m,dict(product_id=m['id'],timestamp=t*1000000,turnover_usd=mid*dec(prev['volume'])*dec(m['contract_value']),quotes=dict(best_bid=mid*(1-DRAG),best_ask=mid*(1+DRAG))),dict(side=sg)))
   previous[s]=mid
  plan=plan_batch(inputs,t,CASH,D(0),contracts=3)
  assert plan['status']=='planned'
  orders=plan['entries'];caps={q['symbol']:D(q['limit']) for q in orders}
  assert reserve(orders,{s:max(p,caps[s]) for s,p in previous.items()},sides,terms[venue],CASH,D(0))
  for off in (0,60):
   legs={};prices={}
   for s,sg in sides.items():
    trade=maps[venue,'1m',s]; mark=maps[venue,'1m','MARK:'+s]
    start=trade.get(t+off)
    if not start or start['volume']<3:
     legs[s]=dict(status='missing_entry',reported_volume=None if not start else start['volume']);continue
    px=dec(start['open']);prices[s]=px; out=dict(entry=px,contracts_on_minute=start['volume'])
    if sg==1:
     out.update(ioc_cap=caps[s],opening_violates=px>caps[s],whole_minute_incompatible=dec(start['low'])>caps[s])
    # plan_batch's numeric limit is buy-only. The short candle replay has no identified sell floor.
    sl,tp=levels(px,D(terms[venue][s]['tick_size']),sg);u=t+600;why='deadline'
    for k in range(t+off,t+600,60):
     row=mark.get(k)
     if row is None:out.update(status='missing_mark',at=k);break
     o,lo,hi=map(dec,[row['open'],row['low'],row['high']]);hit_s=(lo<=sl if sg==1 else hi>=sl);hit_t=(hi>=tp if sg==1 else lo<=tp)
     if hit_s or hit_t:
      u=k+60;why='stop' if sg*(o-sl)<=0 or (sg*(o-tp)<0 and hit_s) else 'target';break
    if 'status' not in out:
     end=trade.get(u)
     if end is None or end['volume']<3:out.update(status='missing_exit',at=u,volume=end['volume'] if end else None)
     else:
      ex=dec(end['open'])
      if why=='target':ex=min(tp,ex) if sg==1 else max(tp,ex)
      q=3*D(terms[venue][s]['contract_value']); gross=q*sg*(ex-px); fee=q*(px+ex)*D('.00059');drag=q*(px+ex)*D('.00030')
      out.update(status='modeled',at=u,exit=ex,reason=why,gross=gross,fee=fee,drag=drag,net=gross-fee-drag,stress=gross-D('1.5')*(fee+drag))
    legs[s]=out
   sums={}
   if len(prices)==4 and all(y['status']=='modeled' for y in legs.values()):
    for key in ('gross','fee','drag','net','stress'):sums[key]=sum(y[key] for y in legs.values())
   rr=reserve(orders,prices,sides,terms[venue],CASH,D(0)) if len(prices)==4 else None
   prior=next(item['standalone'] for item in model[venue][arm]['events'] if item['t']==t)
   if off==0:
    assert (prior['status']=='modeled')==bool(sums)
    for key,amt in sums.items():assert abs(dec(prior[key])-amt)<D('1e-10')
   results[f'{venue}-{arm}-{off}']=dict(legs=legs,sums=sums,reserve=rr)
out=dict(slot=t,iso=datetime.fromtimestamp(t,timezone.utc).isoformat(),registered=protocol_hash(),hashes=hashes,original=sha(root/'band_excess_results.json.gz'),products=sha(root/'openlot_802_market.json.gz'),outcomes=results)
s=json.dumps(out,default=str,sort_keys=True,indent=2)
p=root/'band_execution_results.json.gz'
assert json.loads(s)==read(p.name)
print('Verified archive digests, funds, original and delayed open prices, fixed limits and protected exit values.')
print(out['iso'])
for k,v in results.items():
 print(k,'net/stress',v['sums'].get('net'),v['sums'].get('stress'),'buy prices outside limit',[s for s,x in v['legs'].items() if x.get('opening_violates')] if '-reversed-' not in k else None,'whole-minute buy incompatibility',[s for s,x in v['legs'].items() if x.get('whole_minute_incompatible')] if '-reversed-' not in k else None,'rejected',[(s,x['status']) for s,x in v['legs'].items() if x['status']!='modeled'])
