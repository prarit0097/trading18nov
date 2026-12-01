from datetime import datetime,timezone
from pathlib import Path
from collections import defaultdict
from hashlib import file_digest,sha256
import csv,gzip,json

root=Path(__file__).resolve().parent
old=root.parent.parent/'round59'/'4406'
read=lambda n:json.loads((root/n).read_bytes())
iso=lambda ms:datetime.fromtimestamp(ms/1_000_000,timezone.utc).isoformat()
def sha(path):
 with path.open('rb') as f:return file_digest(f,'sha256').hexdigest()
policies={'contract_coin':.01,'full_fixture_ice_base':1.0,'smaller_fixture_ice_base':.01,
 'requested_price_precision':1,'latency_us':25000,'max_book_age_us':500000,'max_price_limit_age_us':500000,
 'captured_mode':'Binance one-way and OKX net position modes','modeled_fee':.0005}
candidates=[c for c in read('pair-shortlist4406.json') if c['day']=='2024-07-01' and c['source_open_then_close_named']]
assert len(candidates)>10
def attempts(candidate):
 t0=candidate['first']['time_us']
 t1=candidate['second']['time_us']
 assert t1-t0==700_000+2*policies['latency_us']
 def bind(t,book,venue,side):
    i=1 if side=='sell' else 2
    p=book[venue][i]
    return {'ticker_us':t,'side':side,'trigger_px':p,'limit':float(f"{p*(.98 if side=='sell' else 1.02):.1f}"),
        'venue':venue}
 first,second=candidate['first']['book_bbo'],candidate['second']['book_bbo']
 vals=[bind(t0,first,'okx','sell'),bind(t0,first,'binance','buy'),
             bind(t1,second,'binance','sell'),bind(t1,second,'okx','buy')]
 for i,e in enumerate(vals):
    e['accepted_us']=e['ticker_us']+(i%2+1)*policies['latency_us']
 return vals
all_attempts=[(c,attempts(c)) for c in candidates]
spec={
 'okx':('okex-swap','BTC-USDT-SWAP'),
 'binance':('binance-futures','BTCUSDT'),
}
def lane_path(v,k):
 ven,sym=spec[v]
 return old/f'2024-07-01-{ven}-{sym}-{k}.csv.gz'
wild={}
def chosen(v,kind):
 path=lane_path(v,kind)
 targets=sorted({a['accepted_us'] for _,g in all_attempts for a in g if a['venue']==v})
 current=None
 out={}
 i=0
 with gzip.open(path,'rt',newline='') as stream:
    data=csv.DictReader(stream)
    for row in data:
      time=max(int(row['timestamp']),int(row['local_timestamp']))
      while i<len(targets) and time>targets[i]:
        if current:out[targets[i]]=current
        i+=1
      if i==len(targets):break
      if kind=='book_snapshot_5':
        if not all(row[f'{side}[{i}].{key}'] for i in range(5) for side in ('bids','asks') for key in ('price','amount')):
           continue
        current={'t':time,**{side:[[float(row[f'{side}[{j}].price']),float(row[f'{side}[{j}].amount'])] for j in range(5)] for side in ('bids','asks')}}
      elif row['mark_price']:
        current={'t':time,'mark':float(row['mark_price']), 'funding_timestamp':row.get('funding_timestamp'),
             'next_funding_timestamp':row.get('next_funding_timestamp'),'funding_rate':row.get('funding_rate')}
    assert len(targets)==len(out)
 wild[f'{v}-{kind}']={'file':path.name,'sha256':sha(path),
          'public_url':'https://datasets.tardis.dev/v1/'+spec[v][0]+'/'+kind+'/2024/07/01/'+spec[v][1]+'.csv.gz'}
 return out
books={v:chosen(v,'book_snapshot_5') for v in spec}
marks={v:chosen(v,'derivative_ticker') for v in spec}
limit_rows=[]
for band_file in read('july-btc-price-cap-manifest.json'):
 p=root/band_file['name']
 assert sha(p)==band_file['sha256']
 for line in gzip.decompress(p.read_bytes()).decode().splitlines():
    visible,msg=line.split(' ',1)
    at=int(datetime.fromisoformat(visible).timestamp()*1_000_000)
    payload=json.loads(msg)
    for row in payload['data']:
        if row['enabled']:
           t=max(at,int(row['ts'])*1000)
           value={'visible':t,'buy':float(row['buyLmt']),'sell':float(row['sellLmt']),
               'exchange_stamp':int(row['ts'])*1000,'receipt_file':p.name}
           limit_rows.append(value)
limit_rows.sort(key=lambda x:x['visible'])
def evaluate(cand,size):
 notes=[]
 for a in cand:
    v=a['venue']
    now=a['accepted_us']
    book=books[v][now]
    mark=marks[v][now]
    broad=book['bids'] if a['side']=='sell' else book['asks']
    yes=lambda p:p>=a['limit'] if a['side']=='sell' else p<=a['limit']
    level_depth=sum(s for p,s in broad if yes(p))
    want=size if v=='binance' else size/policies['contract_coin']
    if v=='okx':
        ref=next((ev for ev in reversed(limit_rows) if ev['visible']<=now),None)
        band='sell' if a['side']=='sell' else 'buy'
        within=bool(ref and now-ref['visible']<=500_000 and (a['limit']>=ref[band] if band=='sell' else a['limit']<=ref[band]))
    else:
        ref={'mark':mark['mark'],'timestamp_us':mark['t'],'conservative_band_model':[.97,1.03]}
        within=bool(now-mark['t']<=1_500_000 and mark['mark']*.97<=a['limit']<=mark['mark']*1.03)
    fresh=bool(now-book['t']<=500_000)
    accepted=bool(fresh and within and level_depth+1e-10>=want)
    notes.append({**a,'book':book,'mark':mark,'cap':ref,'visible_fillable_native_qty':level_depth,
                  'requested_native_qty':want,'fresh_book':fresh,'within_price_band':within,'all_model_filters':accepted})
 return notes

evaluated=[]
chosen_index=None
for ix,(c,a) in enumerate(all_attempts):
 n=evaluate(a,1.0)
 evaluated.append({'candidate':c,'ice_btc':1.0,'orders':n,'all_four':all(x['all_model_filters'] for x in n)})
 if evaluated[-1]['all_four'] and chosen_index is None:chosen_index=ix
print('Full-size candidates',sum(x['all_four'] for x in evaluated),'of',len(evaluated),flush=True)
if chosen_index is None:
 for c,a in all_attempts:
    n=evaluate(a,.01)
    evaluated.append({'candidate':c,'ice_btc':.01,'orders':n,'all_four':all(x['all_model_filters'] for x in n)})
    if evaluated[-1]['all_four'] and chosen_index is None:chosen_index=len(evaluated)-1
probe={'scope_predeclared':'2024-07-01 public archives. From 700ms midnight-aligned UTC signals, earliest opening followed by opposite branch 750ms later with all four causal books, quantity, and recorded caps feasible. Direct source prices use the disclosed 1-decimal BTC tick alignment. Full 1 BTC slice is tried before using a smaller valid user-configurable slice.',
 'fees_and_marks':'Regular-user 0.05% each USDT settled fill. This stage is venue feasibility only, not private acceptance.',
 'policy':policies,'archives':wild,'available_cap_manifest':read('july-btc-price-cap-manifest.json'),
 'evaluated':evaluated,'chosen':evaluated[chosen_index] if chosen_index is not None else None}
print('Achieved',sum(x['all_four'] for x in evaluated),'total feasible, selected',
     None if chosen_index is None else (probe['chosen']['candidate']['first']['time_utc'],probe['chosen']['ice_btc']),flush=True)
(root/'execution-screen4406.json').write_bytes((json.dumps(probe,indent=2)+'\n').encode())
