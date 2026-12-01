import calendar
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

out, prior = map(Path, sys.argv[1:])
capture = json.loads((out/'bounded-capture.json').read_bytes())
boundary = json.loads(prior.read_bytes())
order = boundary['requested']
arrival = order['seek_us']
limit, size = Decimal(order['limit']), Decimal(order['amount'])
raw = (out/'binance-btc-depth-prefix.ndjson').read_bytes()
raw_sha = hashlib.sha256(raw).hexdigest()
assert raw_sha == capture['sha256'] and arrival == capture['target_arrival_us']

def iso_us(value):
    seconds,fraction = value.rstrip('Z').partition('.')[::2]
    return calendar.timegm(datetime.fromisoformat(seconds).timetuple())*1_000_000 + int(fraction.ljust(6,'0')[:6])

def apply(side, levels):
    for price,amount in ((Decimal(price),Decimal(amount)) for price,amount in levels):
        assert price > 0 and amount >= 0
        if amount:
            side[price] = amount
        else:
            side.pop(price,None)

def bbo():
    best_bid,best_ask = max(bids),min(asks)
    assert best_bid < best_ask
    return best_bid,bids[best_bid],best_ask,asks[best_ask]

current_id=None
pending=[]
bids,asks={},{}
latest_bbo_value=None
latest_change=None
last_applied=None
snapshot=None
applied=0
ignored=0
last_capture=0
next_capture=None
level_events={}

def update(capture_us,event):
    global current_id,applied,ignored,latest_bbo_value,latest_change,last_applied
    assert event['e']=='depthUpdate' and event['s']=='BTCUSDT'
    assert event['E']*1000 <= capture_us <= arrival
    if event['u']<=current_id:
        ignored+=1
        return
    assert event['U']<=current_id+1<=event['u'],(current_id,event['U'],event['u'])
    assert applied==0 or event['U']==current_id+1
    apply(bids,event['b'])
    apply(asks,event['a'])
    for price,amount in event['b']:
        level_events[Decimal(price)] = {'event_ms':event['E'],'receive_us':capture_us,'update_id':event['u'],'upstream_amount':amount}
    current_id=event['u']
    applied+=1
    last_applied={'event_us':event['E']*1000,'receive_us':capture_us,'first_id':event['U'],'last_id':event['u']}
    new_bbo=bbo()
    if new_bbo!=latest_bbo_value:
        latest_bbo_value=new_bbo
        latest_change=last_applied.copy()

for line in raw.splitlines():
    assert line, 'Capture disconnect within target interval'
    arrival_field,message=line.decode().split(' ',1)
    capture_us=iso_us(arrival_field)
    assert capture_us>=last_capture
    last_capture=capture_us
    parsed = json.loads(message)
    event=parsed['data']
    if capture_us>arrival:
        next_capture={'receive_us':capture_us,'event_us':event['E']*1000,'first_id':event['U'],'last_id':event['u']}
        break
    if parsed['stream']=='btcusdt@depthSnapshot':
        assert snapshot is None and parsed['generated']
        current_id=event['lastUpdateId']
        apply(bids,event['bids'])
        apply(asks,event['asks'])
        snapshot={'receive_us':capture_us,'last_id':current_id,'bid_levels':len(bids),'ask_levels':len(asks)}
        latest_bbo_value=bbo()
        for buffered_at, buffered in pending:
            assert buffered_at<=capture_us
            update(buffered_at,buffered)
    else:
        assert parsed['stream']=='btcusdt@depth@100ms'
        if current_id is None:
            pending.append((capture_us,event))
        else:
            update(capture_us,event)

quote=boundary['verified_first_arrival_quote']
expected=tuple(Decimal(quote[name]) for name in ('bid_price','bid_amount','ask_price','ask_amount'))
assert snapshot and applied and next_capture and latest_change
actual=bbo()
walk=[]
remaining=size
for price in sorted(bids,reverse=True):
    if price<limit or not remaining:
        break
    take=min(remaining,bids[price])
    remaining-=take
    walk.append({'price':str(price),'available_base':str(bids[price]),'modeled_take':str(take),
                 'level_update':level_events.get(price,'initial snapshot')})
notional = sum(Decimal(row['price'])*Decimal(row['modeled_take']) for row in walk)
matched=actual==expected and (latest_change['event_us'],latest_change['receive_us']) == (int(quote['timestamp']),int(quote['local_timestamp']))
result={'strategy_id':4925,'raw_capture_sha256':raw_sha,'snapshot':snapshot,'applied_depth_updates':applied,
        'pre_snapshot_or_redundant_updates_skipped':ignored,'last_applied':last_applied,'next_unseen_at_arrival':next_capture,
        'same_bbo_and_receive_event_as_existing_quote':matched,'reconstructed_bbo':list(map(str,actual)),
        'reconstructed_bbo_change':latest_change,'quote_receipt':quote,
        'order_arrival_us':arrival,'limit':str(limit),'size':str(size),
        'walk':walk,'supported_size_if_matched':str(size-remaining) if matched else None,
        'modeled_full_first_fill': matched and remaining==0,
        'unfilled_with_visible_bids':str(remaining),'walk_notional_usdt':str(notional),
        'walk_vwap': str(notional/(size-remaining)) if remaining!=size else None,
        'scope':'Venue-exchange order book reconstructed from recorded public updates on the capture clock. Conditional offline first-order availability only.'}
receipt=out/'first-fill-depth4925.json'
receipt.write_text(json.dumps(result,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result))
print('Receipt SHA256 '+hashlib.sha256(receipt.read_bytes()).hexdigest())
assert matched, 'Native depth and staged causal quote differ'
