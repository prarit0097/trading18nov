from datetime import datetime,timezone
from pathlib import Path
from hashlib import file_digest
from collections import Counter
import csv,gzip,json,re
import numpy as np

here=Path(__file__).resolve().parent
archive=json.loads((here/'archive-downloads.json').read_bytes())
legs_candidates=archive['cases']
daylen=86_400_000_000
iso=lambda n:datetime.fromtimestamp(int(n)/1e6,timezone.utc).isoformat()
max_inventory=1.0
fees={'Binance':.00075,'Huobi':.0009,'GateIO':.0003,'OKEX':.0015}
minimum_fresh={'half_second':500_000,'five_seconds':5_000_000}

def snapshot_file(venue,date,currency):
    return f'{venue}-{date}-{currency}-book5.csv.gz'

def read_depth(name):
    meta=archive['downloads'][name]
    if 'sha256' not in meta:
        raise FileNotFoundError(meta.get('download_error'))
    with (here/name).open('rb') as source:
        assert file_digest(source,'sha256').hexdigest()==meta['sha256']
    with gzip.open(here/name,'rt',newline='') as raw:
        row=csv.reader(raw)
        columns=next(row)
        headers=['timestamp','local_timestamp']
        for c in ('bids','asks'):
            for k in ('price','amount'):
                headers.extend([f'{c}[{idx}].{k}' for idx in range(5)])
        indexes=[columns.index(x) for x in headers]
        wanted_pair=re.search(r'\d{4}-\d{2}-\d{2}-(.*)-book5\.csv\.gz$',name)[1].replace('-','')
        sym=columns.index('symbol')
        def data():
            for x in row:
                assert len(x)==len(columns) and x[sym].replace('-','').replace('_','').upper()==wanted_pair.replace('_','').upper()
                if not all(x[i] for i in indexes):
                    continue
                yield [float(x[i]) for i in indexes]
        values=np.array(list(data()))
    assert len(values)>0 and values.shape[1]==22
    times=np.maximum(values[:,0],values[:,1]).astype('int64')
    assert np.all(np.diff(times)>=0),name
    valid=np.all(values[:,2:]>0,axis=1)
    valid&=values[:,2]<values[:,12]
    valid&=np.all(np.diff(values[:,2:7],axis=1)<=0,axis=1)
    valid&=np.all(np.diff(values[:,12:17],axis=1)>=0,axis=1)
    return times,values,valid

def merge_price_vector(rows, side, target):
    p=2 if side=='bid' else 12
    cum=np.cumsum(rows[:,p+5:p+10],axis=1)
    idx=np.minimum((cum<=target[:,None]).sum(axis=1),4)
    price=rows[np.arange(len(rows)),p+idx]
    capacity=cum[:,-1]>=target
    return price,capacity

def dedup_runs(flagsus):
    if len(flagsus)==0:return []
    borders=np.flatnonzero(np.diff(flagsus)!=500000)+1
    return [(int(q[0]),int(q[-1]),len(q)) for q in np.split(flagsus,borders)]

# Shared ETH/BTC lanes reused when the exact venue/day matches.
memo={}
results=[]
for venue,name,date,b in legs_candidates:
    route=['ETH'+b,'ETHBTC','BTC'+b]
    if venue=='gate-io':
        route=['ETH_'+b,'ETH_BTC','BTC_'+b]
    elif venue=='okex':
        route=['ETH-'+b,'ETH-BTC','BTC-'+b]
    files=[snapshot_file(venue,date,p) for p in route]
    pack={'venue':name,'day':date,'route':route,'mode_considered':'Buy only, reversed conversion leg, no change to authored price thresholds','files':files}
    try:
        alpha=read_depth(files[0])
        omega=read_depth(files[2])
        if files[1] not in memo:
            memo[files[1]]=read_depth(files[1])
        beta=memo[files[1]]
    except FileNotFoundError as exc:
        results.append({**pack,'download_error':str(exc)})
        continue
    decks=(alpha,beta,omega)
    midnight=int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()*1e6)
    grid=np.arange(midnight,midnight+daylen,np.int64(500_000),dtype='int64')
    ix=[np.searchsorted(t,grid,side='right')-1 for t,_,_ in decks]
    masks=[(i>=0)&v[i] for i,(_,_,v) in zip(ix,decks)]
    rows=[v[i] for i,(_,v,_) in zip(ix,decks)]
    age=[grid-t[i] for i,(t,_,_) in zip(ix,decks)]
    quote_ages=np.max(np.column_stack(age),axis=1)

    fee=fees[name]
    first,hedge,last=rows
    maker_bid=first[:,2]*(1+fee)
    maker_ask=first[:,12]*(1-fee)
    spread=(maker_ask-maker_bid)/maker_ask
    trigger=spread>=0.005
    leg1,cap1=merge_price_vector(hedge,'bid',np.ones(len(grid))*max_inventory)
    leg2,cap2=merge_price_vector(last,'bid',leg1*max_inventory)
    synthetic_bids=leg1*(1-fee)*leg2*(1-fee)
    zone=synthetic_bids>maker_bid*(1+0.8*spread/2)
    tradeable=np.logical_and.reduce(masks)&cap1&cap2
    evidence={}
    for desc,ceiling in minimum_fresh.items():
        use=tradeable&(quote_ages<=ceiling)
        passed=use&trigger&zone
        ranked=sorted(dedup_runs(grid[passed]),key=lambda q:(-q[2],q[0]))

        formatted=[]
        for st,en,n in ranked:
            k=(st-midnight)//500_000
            formatted.append({'first_us':st,'first_utc':iso(st),'last_us':en,'duration_polls':n,
                'at_launch':{'maker_bid':float(first[k,2]),'maker_ask':float(first[k,12]),'spread_fee_adjusted':float(spread[k]),
                'synthetic_bid_worst_depth':float(synthetic_bids[k]),'placement_target':float(maker_bid[k]*(1+0.8*spread[k]/2)),
                'depth_source_asof_us':[int(d[0][i[k]]) for d,i in zip(decks,ix)],
                'positive_quantity_at_source_maker_price_post_requires_later_fill':True}})
        evidence[desc]={'grid_polls':len(grid),'usable_route_polls':int(use.sum()),'maker_spread_gate_passes':int((use&trigger).sum()),
            'buy_signal_and_capacity_passes':int(passed.sum()),'maximum_maker_spread_fee_adjusted':float(spread[use].max()) if use.any() else None,
            'longest_qualified_runs':formatted}
    print(venue,date,b,[len(d[0]) for d in decks],
          [(d,'passes='+str(p['buy_signal_and_capacity_passes']), p['longest_qualified_runs'][:1]) for d,p in evidence.items()],flush=True)
    results.append({**pack,'archive_usable_snapshot_rows':[len(d[0]) for d in decks],'stats':evidence})
file={'criterion':'Authored 0.5% fee-adjusted maker spread plus unchanged Buy-only placement condition at source taker size 1. Gate pass is no fill/closure.',
      'dataset_clock':'max(exchange timestamp, archive local capture time), 500 ms grid, test freshness sensitivities 500ms and 5s separately. This age is distinct from the 60 ms strategy API wait gate.',
      'routes':results}
(here/'route-screen.json').write_bytes((json.dumps(file,indent=2)+'\n').encode())
