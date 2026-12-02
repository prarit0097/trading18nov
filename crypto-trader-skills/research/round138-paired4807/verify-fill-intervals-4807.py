from decimal import Decimal
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json
import sys

proof_path, baseline_path, output = map(Path,sys.argv[1:])
def load(path):
    return json.loads(path.read_bytes(),parse_float=Decimal)
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

proof,baseline=load(proof_path),load(baseline_path)
assert all(proof[k]==baseline[k] for k in ('order_call_trace_sha256','terminal_snapshot','first_snapshot','operation_count'))
assert proof['officialEndClockBeforeReads']>=proof['end']
maker_rate=Decimal('.0015')
taker_rate=Decimal('.002')
quote_tolerance=Decimal('0.00000005')
base_tolerance=Decimal('0.0000000005')
books={}
rows_by_venue={}
summary={}
for index, venue in enumerate(('HTX','OKX')):
    snapshot=proof['terminal_snapshot'][1][index]
    roles=proof['nativeAdministrativeReads'][index]
    assert roles['venue']==snapshot['Id']==venue
    assert all(x['before']>=proof['end'] and 'failure' not in x for x in roles['reads'])
    all_orders=[o for x in roles['reads'] if x['method']!='GetAccount' for o in x['value']]
    direct=roles['reads'][-1]['value']
    assert roles['reads'][-1]['method']=='GetAccount'
    assets={a['Currency']:a for a in snapshot['Assets']}
    assert direct['Balance']==assets['USDT']['Amount'] and direct['FrozenBalance']==assets['USDT']['FrozenAmount']
    assert direct['Stocks']==assets['BTC']['Amount'] and direct['FrozenStocks']==assets['BTC']['FrozenAmount']
    orders={o['Id']:o for o in all_orders}
    assert list(sorted(orders))==list(range(1,141)) and len(all_orders)==len(orders)
    for admitted in [x for x in proof['native_ledger'] if x[3]==index+1]:
        _,ts,side,_,oid,px,quantity,*_=admitted
        order=orders[oid]
        assert (ts,side,px,quantity)==tuple(order[k] for k in ('Time','Type','Price','Amount'))
    for order in orders.values():
        assert order['Status'] in (0,1) and order['Symbol']=='BTC_USDT'
        assert order['DealAmount']==(order['Amount'] if order['Status']==1 else 0)
        assert (order['AvgPrice']>0)==(order['Status']==1)
    filled=[o for o in orders.values() if o['Status']==1]
    notionals={o['Id']:o['AvgPrice']*o['DealAmount'] for o in filled}
    same=[o['Id'] for o in filled if o['AvgPrice']==o['Price']]
    fee_native=assets['USDT']['Commission']
    full_taker=sum(notionals.values())*taker_rate
    subset_options=[set(group) for n in range(len(same)+1) for group in combinations(same,n)
        if abs(full_taker-fee_native-sum(notionals[oid] for oid in group)*(taker_rate-maker_rate))<quote_tolerance]
    assert len(subset_options)==1
    makers=subset_options[0]
    fills={}
    for o in filled:
        oid=o['Id']
        side=1 if o['Type']==0 else -1
        rate=maker_rate if oid in makers else taker_rate
        fee=notionals[oid]*rate
        fills[oid]=dict(order=o,base=o['DealAmount']*side,quote=-notionals[oid]*side-fee,fee=fee,
            maker=oid in makers)
    assert abs(sum(x['fee'] for x in fills.values())-fee_native)<quote_tolerance
    receipts=[x for x in proof['source_account_reads'] if x['venue']==venue and 'result' in x]
    assert len(receipts)>1000
    observations=[(x['end'],x['result']) for x in receipts]+[(proof['end'],direct)]
    prev_time=proof['start']
    prev_base=Decimal(2)
    prev_quote=Decimal(15000)
    unmatched=dict(fills)
    largest_candidates=0
    for ts,account in observations:
        assert ts>prev_time
        base=account['Stocks']+account['FrozenStocks']
        quote=account['Balance']+account['FrozenBalance']
        base_change,quote_change=base-prev_base,quote-prev_quote
        can_fill=[oid for oid,item in unmatched.items() if item['order']['Time']<=ts]
        largest_candidates=max(largest_candidates,len(can_fill))
        assert len(can_fill)<10,(venue,ts,can_fill)
        candidates=[group for n in range(len(can_fill)+1) for group in combinations(can_fill,n)
            if abs(sum(fills[i]['base'] for i in group)-base_change)<base_tolerance and
               abs(sum(fills[i]['quote'] for i in group)-quote_change)<quote_tolerance]
        assert len(candidates)==1,(venue,ts,can_fill,str(base_change),str(quote_change),candidates)
        for i in candidates[0]:
            item=unmatched.pop(i)
            item['exclusive_lower_ms']=prev_time
            item['first_observed_ms']=ts
            assert prev_time<ts and item['order']['Time']<=ts
            # Native crossing order acknowledgments and successive account reads bound all fills.
            item['lower_bound_ms']=max(prev_time+1,item['order']['Time'])
        prev_time,prev_base,prev_quote=ts,base,quote
    assert not unmatched,(venue,list(unmatched))
    rows_by_venue[venue]=orders
    books[venue]=fills
    summary[venue]={'maker_ids':sorted(makers),'observations':len(observations),
        'maximum_candidates_in_balance_interval':largest_candidates,
        'terminal_fee_usdt':fee_native,'last_observed_btc_including_frozen':prev_base,
        'last_observed_usdt_including_frozen':prev_quote}

paired=[]
for oid in range(1,141):
    htx,okx=(rows_by_venue[v][oid] for v in ('HTX','OKX'))
    assert htx['Type']!=okx['Type'] and htx['Time']<okx['Time']
    q=min(htx['DealAmount'],okx['DealAmount'])
    if not q:
        continue
    buy,sell=(htx,okx) if htx['Type']==0 else (okx,htx)
    legs=[books[venue][oid] for venue in ('HTX','OKX')]
    gross=q*(sell['AvgPrice']-buy['AvgPrice'])
    fee=sum(leg['fee']*q/leg['order']['DealAmount'] for leg in legs)
    paired.append(dict(group=oid,matched_btc=q,both_sides_fully_matched=htx['DealAmount']==okx['DealAmount'],
        gross=gross,fee=fee,net=gross-fee,earliest_close_ms=max(leg['lower_bound_ms'] for leg in legs),
        latest_close_ms=max(leg['first_observed_ms'] for leg in legs)))
assert len(paired)==139
assert all(x['net']<0 for x in paired)

def stats(group):
    by_close=sorted(group,key=lambda p:(p['earliest_close_ms'],p['group']))
    overlaps=[(a['group'],b['group']) for a,b in zip(by_close,by_close[1:])
        if a['latest_close_ms']>=b['earliest_close_ms']]
    initial=peak=now=drawdown=Decimal(0)
    for item in by_close:
        now+=item['gross']
        peak=max(peak,now)
        drawdown=max(drawdown,peak-now)
    gross=sum(x['gross'] for x in group)
    fee=sum(x['fee'] for x in group)
    net=sum(x['net'] for x in group)
    return dict(matches=len(group),gross_wins=sum(x['gross']>0 for x in group),net_wins=0,
        gross=gross,fees=fee,net=net,net_realized_drawdown=-net,
        gross_drawdown_earliest_close_order=drawdown,close_intervals_touch_or_overlap=overlaps)

result={'scope':'Exact source admission and terminal states, with quote and inventory deltas verified at existing source account reads. Fill timestamps are bounded by those reads.',
    'native_proof_sha256':digest(proof_path),'baseline_sha256':digest(baseline_path),
    'venues':summary,'whole_hedges':stats([x for x in paired if x['both_sides_fully_matched']]),
    'equal_quantity_slices':stats(paired),'pair_fills':paired,
    'individual_fills':books}
output.write_text(json.dumps(result,default=str,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8',newline='\n')
print(json.dumps({k:result[k] for k in ('venues','whole_hedges','equal_quantity_slices')},default=str,indent=2))
