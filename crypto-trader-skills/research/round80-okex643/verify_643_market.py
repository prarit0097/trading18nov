from datetime import datetime,timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import csv,json,sys

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
manifest = json.loads((root/'download643.json').read_text(encoding='utf-8-sig'))
role_order=('this_week','next_week','quarter')
assets=('BSV','BTC','ETH')
start=1564617600000000
hour=3_600_000_000
sec=1_000_000
cut5=start+300*sec
cut15=start+900*sec

def iso(value):
    return datetime.fromtimestamp(value/1_000_000,timezone.utc).isoformat(timespec='microseconds')

def rows(meta):
    f=root/meta['file']
    assert sha256(f.read_bytes()).hexdigest()==meta['sha256']
    with f.open('r',encoding='ascii',newline='') as file:
        dataset=list(csv.DictReader(file)); assert len(dataset)==meta['records']
    assert all(row['exchange']=='okex-futures' and row['symbol']==meta['instrument'] for row in dataset)
    receive=[int(row['local_timestamp']) for row in dataset]
    assert all(left<=right for left,right in zip(receive,receive[1:]))
    return dataset

def trade_hours(meta):
    blocks=set()
    before5=set()
    first=last=None
    before_day=0
    next_day=0
    count=0
    for row in rows(meta):
        local=int(row['local_timestamp']); event=int(row['timestamp']); count+=1
        assert Decimal(row['price'])>0 and Decimal(row['amount'])>0 and row['side'] in ('buy','sell')
        assert start<=local<start+24*hour
        if event<start: before_day+=1
        elif event>=start+24*hour: next_day+=1
        else:
            blocks.add((event-start)//hour)
            if local<cut5:
                before5.add((event-start)//hour)
        first=local if first is None else first
        last=local
    assert count>0
    return {'signed_trade_rows':count,'first_receive_utc':iso(first),'last_receive_utc':iso(last),'nonempty_h1_bars':len(blocks),'nonempty_h1_bars_available_before_first_five_min_cut':len(before5),'empty_utc_hour_indices':sorted(set(range(24))-blocks),'exchange_event_rows_outside_received_day':{'earlier':before_day,'later':next_day},'minimum_additional_distinct_H1_records_to_reach_51_from_single_day':51-len(blocks)}

def quote_data(meta):
    lane=rows(meta); valid=[]; flags={}
    for row in lane:
        local=int(row['local_timestamp'])
        assert start<=local<cut15
        if any(not row[k] or Decimal(row[k])<=0 for k in ('bid_price','ask_price','bid_amount','ask_amount')):
            flags['absent_or_nonpositive']=flags.get('absent_or_nonpositive',0)+1
        elif Decimal(row['bid_price'])>=Decimal(row['ask_price']):
            flags['locked_or_crossed']=flags.get('locked_or_crossed',0)+1
        else: valid.append(row)
    return lane,valid,flags

def capacity(books, left,right):
    b,a=books[left],books[right]
    max_quantity=min(Decimal(b['ask_amount']),Decimal(a['bid_amount']))
    return {'buy_role':left,'short_role':right,'max_same_cut_displayed_contracts':str(max_quantity),'short_bid_minus_buy_ask_usd':str(Decimal(a['bid_price'])-Decimal(b['ask_price']))}

out={}
for asset in assets:
    market={role:{m['kind']:m for m in manifest if m['asset']==asset and m['role']==role} for role in role_order}
    data={role:quote_data(market[role]['quotes']) for role in role_order}
    current={role:next(row for row in reversed(data[role][1]) if int(row['local_timestamp'])<cut5) for role in role_order}
    clocks=[int(row['local_timestamp']) for row in current.values()]
    stats={role:{'observed':len(lane),'valid':len(valid),'excluded_values':flags} for role,(lane,valid,flags) in data.items()}
    # Iterate the actual quote order against fixed causal cutoffs, without using a later incoming record.
    indices={role:0 for role in role_order}
    latest={}
    capacities=0
    considered=0
    worst_spread=0
    for cut in range(start+60*sec,cut15+1,3*sec):
        for role in role_order:
            clean=data[role][1]
            i=indices[role]
            while i<len(clean) and int(clean[i]['local_timestamp'])<cut:
                latest[role]=clean[i];i+=1
            indices[role]=i
        if len(latest)!=3:continue
        considered+=1
        span=[int(item['local_timestamp']) for item in latest.values()]
        worst_spread=max(worst_spread,max(span)-min(span))
        if Decimal(capacity(latest,'this_week','next_week')['max_same_cut_displayed_contracts'])>=100:capacities+=1
    out[asset]={'trade_hours':{role:trade_hours(market[role]['trades']) for role in role_order},'quote_counts':stats,'causal_five_minute_snapshot':{'cut_receive_utc':iso(cut5),'cross_role_latest_update_spread_us':max(clocks)-min(clocks),'roles':current,'direction_capacity_diagnostics':[capacity(current,left,right) for left in role_order for right in role_order if left!=right]},'diagnostic_3s_clock_15m':{'observed_cutoffs':considered,'maximum_latest_valid_quote_timestamp_difference_us':worst_spread,'cuts_top_capacity_at_least_100_this_week_long_next_week_short':capacities,'capacity_100_scope':'Authored amount for BSV. BTC/ETH counts are descriptive common-unit comparisons and do not stand for author presets.'}}
assert all(value['nonempty_h1_bars']<=24 for asset in out.values() for value in asset['trade_hours'].values())
sha = sum(row['records'] for row in manifest)
proof={'scope':'2019-08-01 UTC, 9 distinct OKEx dated inverse-futures lanes. All received trades through the day and quote events for first 15 minutes. A defensible market read uses strictly earlier receive time; the 5-minute cut uses no future bars. Quote timestamps refer to latest recorded top changes and their differences do not alone prove stale market data. No market orders, fills, signed lifecycle or P&L.', 'rows':sha,'assets':out,'manifest':manifest}
file=root/'market643.json';file.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print('market rows',sha,sha256(file.read_bytes()).hexdigest())
for asset, p in out.items(): print(asset,[p['trade_hours'][role]['nonempty_h1_bars'] for role in role_order],[p['causal_five_minute_snapshot']['roles'][role]['bid_amount']+'/'+p['causal_five_minute_snapshot']['roles'][role]['ask_amount'] for role in role_order],p['diagnostic_3s_clock_15m'])
