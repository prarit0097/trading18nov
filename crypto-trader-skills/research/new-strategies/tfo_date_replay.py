from pathlib import Path
from hashlib import sha256
from collections import Counter,defaultdict
from decimal import Decimal as D
from urllib.parse import urlparse,parse_qs
import gzip,json,sys
SRC=Path(__file__).resolve().parent;F=Path('F:/Trade-research-scratch')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from rolloff import archives,utc_date,COINS
from runner_tranche import bars
from grid_release import load,seal
from tfo_release_replay import signals
from openlot_802_transfer import evaluate
from reversal_price_cap_check import buy_caps
def h(b):return sha256(b).hexdigest()
def row(x):return dict(zip(('time','open','high','low','close','volume'),x))
def inputs():
  from tape_calendar_receipts import cached_index
  src=load(SRC/'crosslead_v2_manifest.json')['nov11_20'];start=utc_date('2026-11-11');end=start+864000
  tape=defaultdict(dict);sources={};missing=Counter();conflicts=set()
  def add(venue,s,x):
    t=x['time']
    if not start<=t<end:return
    market=tape[venue,'1m',s]
    if t in market and market[t]!=x:conflicts.add((venue,s,t))
    else:market[t]=x
  syms=set(COINS)|{'MARK:'+s for s in COINS}
  for part in src:
    if part['end']<=start or part['start']>=end:continue
    b=(F/'crosslead_v2'/part['file']).read_bytes();assert h(b)==part['sha256'];data=json.loads(gzip.decompress(b));sources[part['file']]=part['sha256']
    for s in syms:
      for x in data[s]:add('demo',s,row(x))
  cache=cached_index();refs=load(SRC/'tape_calendar_receipts.json.gz')['sources']
  for address,expected,n in refs:
    u=urlparse(address);qs=parse_qs(u.query)
    if u.netloc!='api.india.delta.exchange' or qs.get('resolution')!=['1m']:continue
    s=qs['symbol'][0];a=int(qs['start'][0]);b=int(qs['end'][0])
    if s not in syms or not start<=a<end or a%86400 or b-a not in (86399,86340):continue
    file=cache.get(h(address.encode()))
    if file is None:missing['receipt_evicted']+=1;continue
    raw=gzip.decompress(file.read_bytes());assert h(raw)==expected
    obj=json.loads(raw);assert obj['success'];sources[address]=expected;seen=set()
    for x in obj['result']:
      if not a<=x['time']<=b:continue
      assert x['time'] not in seen;seen.add(x['time'])
      add('production',s,row([x[k] for k in ('time','open','high','low','close','volume')]))
    assert len(seen)==n
  for v,s,t in conflicts:tape[v,'1m',s].pop(t,None)
  return tape,sources,dict(missing),len(conflicts)
def score(tape,period,start,source,segments=None):
  seg=segments if segments is not None else bars(tape['demo','1m','BTCUSD'],start,start+864000)
  series=signals(seg);states=Counter();events=[]
  for t in range(start+259200,start+864000,300):
    if t%3600 not in (300,1200,2100):continue
    x=series.get(t-1200)
    if x is None:states['unknown_source']+=1;continue
    if not x['pulse']:states['no_first_pulse']+=1;continue
    ok=x['excess_bp']>26.7;states['qualified' if ok else 'insufficient_range_surprise']+=1;events.append(dict(t=t,ok=ok,source=x,sides=dict.fromkeys(COINS,1)))
  assert sum(states.values())==504
  terms=load(SRC/'openlot_802_market.json.gz')['products'];model={};caps={}
  for label,es in [('gated',[e for e in events if e['ok']]),('mechanical',events)]:
    model[label]={v:{a:evaluate(es,terms[v],tape,v,a) for a in ('candidate','reversed')} for v in ('demo','production')}
  cuts={k for e in events for k in range(e['t']-60,e['t']+601,60)}
  capsule={}
  for v in ('demo','production'):
    capsule[v]={s:[[x[j] for j in ('time','open','high','low','close','volume')] for k in sorted(cuts) if (x:=tape[v,'1m',s].get(k))] for s in list(COINS)+['MARK:'+s for s in COINS]}
    caps[v]=[]
    for e in model['gated'][v]['candidate']['events']:
      z=e['standalone'];t=e['t']
      if z['status']!='modeled':caps[v].append(dict(t=t,status=z['status']));continue
      limits=buy_caps(t,v,tape,terms[v]);failed={}
      for s,leg in z['legs'].items():
        p=D(str(leg['entry']));lo=D(str(tape[v,'1m',s][t]['low']))
        if p>limits[s]:failed[s]=dict(entry=str(p),low=str(lo),cap=str(limits[s]),no_print=lo>limits[s])
      caps[v].append(dict(t=t,status='compatible' if not failed else 'incompatible',failures=failed,net=z['net'],stress=z['stress']))
  srcbars=[[[r['openTime']//1000,r['high'],r['low'],r['close'],r['volume']] for r in a] for a in seg]
  return dict(states=states,events=events,models=model,caps=caps),dict(source_bars=srcbars,windows=capsule,sources=source)
def run(raw=False):
  f=SRC/'tfo_date_inputs.json.gz';res=SRC/'tfo_date_results.json.gz'
  assert h(f.read_bytes())=="0f2e6c8bd19f518a69bad118a12995552b57a5d4ac6a132037fb50807b45e976"
  assert h(res.read_bytes())=="e69244b4fb8fc53d91d0d0573b0d1d25c946f36ce7068abdd0b159e04f0fc28e"
  reg=(SRC/"tfo_date_protocol.md").read_bytes().replace(b"\r\n",b"\n"); assert reg.endswith(b"\n")
  assert h(reg[:-1]+b"\r\n")==load(res)["protocol"]
  assert h((SRC/'tfo_release_replay.py').read_bytes().replace(b"\r\n",b"\n"))=="73d22d1bcca34bfbbc40607af6f15797a96c662e2bc14f756f3ff89a1729fe13"
  assert h((SRC/'reversal_price_cap_check.py').read_bytes().replace(b"\r\n",b"\n"))=="358d2dcb1db340cb9fd6eb4904ba65002400b2e03c66c8ce15d900f2b27fcddf"
  assert h((SRC/'tfo_release_results.json.gz').read_bytes())=='55ea22098edeaff8adf08127e76bff593c1ba09d4058f47ff3de1beab797d0bf'
  package=load(f);answer=load(res)
  if raw:
    aug,ah=archives('august','seasonal_room_08_production.json.gz');nov,nh,missing,conflicts=inputs()
    assert missing==package["november_missing_raw"] and conflicts==package["november_conflicting_minutes"]
  for label,date in [('august','2026-08-11'),('november','2026-11-11')]:
    item=package[label];segs=None
    if raw:
      tape,receipts=(aug,ah) if label=='august' else (nov,nh)
    else:
      tape=defaultdict(dict)
      for v,w in item['windows'].items():
        for s,records in w.items():
          tape[v,'1m',s]={r[0]:row(r) for r in records}
      segs=[[dict(openTime=t*1000,high=hi,low=lo,close=cl,volume=vol) for t,hi,lo,cl,vol in group] for group in item['source_bars']]
      receipts=item['sources']
    outcome,evidence=score(tape,label,utc_date(date),receipts,segs)
    assert outcome==answer['blocks'][label] and evidence==item
    print(label,dict(outcome['states']),outcome['caps'])
if __name__=='__main__':run('--raw' in sys.argv)
