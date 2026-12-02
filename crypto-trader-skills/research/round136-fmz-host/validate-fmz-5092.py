from bisect import bisect_right
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

root = Path(__file__).parent
def load(name):
    return json.loads((root / name).read_bytes(), parse_float=D)
def digest(name):
    return sha256((root / name).read_bytes()).hexdigest()

tape = load('okx-btc-dec-1-first-twelve-minutes.json')
short = load('okx-btc-dec-1-tick-control.body')
proof = load('official-fmz-tick-run-12m.json')
one_minute = load('official-fmz-tick-run-1m.json')
assert proof['market_sha256'] == digest('okx-btc-dec-1-first-twelve-minutes.json')
assert one_minute['market_sha256'] == digest('okx-btc-dec-1-tick-control.body')
assert tape['schema'] == ['time','asks','bids','close','vol','position','trades']
assert len(tape['data']) == 7961
start, end = proof['requested_window']
assert (start, end) == (1796083200000,1796083920000)
assert [r for r in tape['data'] if r[0] < start + 60000] == short['data']
assert proof['polls'][:6] == one_minute['polls']
assert proof['hostFinished'] and proof['hostStatus'] == 2 and not proof['orderCalls']
raw_trades = [tuple(trade) for row in tape['data'] for trade in row[6]]
raw_positions = {trade:i for i,trade in enumerate(raw_trades)}
assert len(raw_positions)==len(raw_trades)
books = [row for row in tape['data'] if len(row[1]) == len(row[2]) == 3]
book_times = [row[0] for row in books]
book_values = [tuple(tuple((D(p)/10,D(q)/100000000) for p,q in side) for side in row[1:3]) for row in books]
cash = proof['initial_funded_usdt']
assert cash == (book_values[0][0][0][0]+book_values[0][1][0][0])/2 == D('59619.95')
def convert(trade):
    return (trade['Time'],trade['Type'],int(trade['Price']*10),int(trade['Amount']*100000000))

last_id, prices, ema, last_wire_pos = 0, [], D(0), -1
weights, size_calls, ages = [], [], []
for n, poll in enumerate(proof['polls'], 1):
    assert poll['account']['Balance'] == cash and poll['account']['Stocks'] == 1
    first_id, end_id = poll['first']['Id'], poll['last']['Id']
    assert first_id == last_id+1 and end_id-first_id+1 == poll['count']
    assert [t['Id'] for t in poll['trades']] == list(range(first_id,end_id+1))
    used_trades = [convert(trade) for trade in poll['trades']]
    wire_positions = [raw_positions[trade] for trade in used_trades]
    assert all(a<b for a,b in zip([last_wire_pos]+wire_positions,wire_positions))
    assert all(item[0]<=poll['trade_after'] for item in used_trades)
    last_wire_pos = wire_positions[-1]
    last_id = end_id
    ema = D('.7')*ema + D('.3')*sum(D(item[3])/100000000 for item in used_trades)
    assert poll['trade_before']+200 == poll['trade_after'] == poll['depth_before']
    assert poll['depth_before']+200 == poll['depth_after']
    observed = tuple(tuple((level['Price'],level['Amount']) for level in poll['book'][side]) for side in ('Asks','Bids'))
    i = bisect_right(book_times,poll['depth_after'])-1
    while i >= 0 and book_values[i] != observed:
        i -= 1
    assert i >= 0
    assert poll['depth_after']>=book_times[i]
    ages.append(poll['depth_after']-book_times[i])
    asks,bids=observed
    price=sum((ask[0]+bid[0])*weight for ask,bid,weight in zip(asks,bids,map(D,('.35','.10','.05'))))
    price=price.quantize(D('.0001'))
    weights.append(price/(price+cash))
    assert D('.48')<weights[-1]<D('.52')
    if not prices:
        prices=[poll['last']['Price']]*15
    prices = prices[1:] + [price]
    burst=prices[-1]*D('.00005')
    if n<=2:
        continue
    up = price-max(prices[-6:-1])>burst or (price-max(prices[-6:-2])>burst and price>prices[-2])
    down = price-min(prices[-6:-1])<-burst or (price-min(prices[-6:-2])<-burst and price<prices[-2])
    if not up and not down:
        continue
    buy_price = bids[0][0]*D('.618')+asks[0][0]*D('.382')+D('.01')
    size = cash / buy_price * D('.99') if up else D(1)
    size *= min(ema / 10,D(1))
    if n<5: size*=D('.8')
    if n<10: size*=D('.8')
    size_calls.append((n,'buy' if up else 'sell',size))
    assert size < D('.1')

assert len(proof['polls'])==65 and last_id==1704
assert len(proof['sleeps'])==130 and all(x[3] is False for x in proof['sleeps'][:-1])
for j,sleep in enumerate(proof['sleeps']):
    expected=10000 if j%2==0 else 280
    assert sleep[0]==expected
    assert sleep[2]-sleep[1]==(expected if not sleep[3] else 80)
assert proof['sleeps'][-1]==[280,end-80,end,True]
assert proof['hostSnapshots'][-1][0]==end
snapshot=proof['hostSnapshots'][-1][1][0]
assert snapshot['PnL']==0 and snapshot['Symbols']['BTC_USDT']['TradeStatus']==dict(
    BuyDealAmount=0,BuyOrderCount=0,SellDealAmount=0,SellOrderCount=0)
assert [a['Amount'] for a in snapshot['Assets']]==[1,cash]
assert all(a['Commission']==a['FrozenAmount']==0 for a in snapshot['Assets'])

valuation=[(row[0],cash+levels[1][0][0]) for row,levels in zip(books,book_values)]
higher=max(v for _,v in valuation)
peak,drawdown=valuation[0][1],D(0)
for _,equity in valuation:
    peak=max(peak,equity)
    drawdown=max(drawdown,(peak-equity)/peak)
log_peak,log_dd=proof['marks'][0][1],D(0)
for _,equity in proof['marks']:
    log_peak=max(log_peak,equity)
    log_dd=max(log_dd,(log_peak-equity)/log_peak)
result={
 'polls':len(proof['polls']), 'fully_elapsed_poll_intervals':64, 'final_poll_sleep_ms':80,
 'archive_rows':len(tape['data']),'archive_trade_rows':len(raw_trades),'archive_book_rows':len(books),
 'engine_consumed_verified_tape_trades':last_id,'trade_list_min':min(p['count'] for p in proof['polls']),
 'trade_list_max':max(p['count'] for p in proof['polls']), 'book_match_age_max_ms':max(ages),
 'min_btc_position_weight':str(min(weights)), 'max_btc_position_weight':str(max(weights)),
 'price_triggers':len(size_calls),'largest_signal_size_btc':str(max(size_calls,key=lambda r:r[2])[2]),
 'source_mark_samples':len(proof['marks']), 'source_logged_inventory_drawdown_pct':str(log_dd*100),
 'baseline_initial_bid_equity_usdt':str(valuation[0][1]), 'baseline_final_bid_equity_usdt':str(valuation[-1][1]),
 'baseline_terminal_delta_usdt':str(valuation[-1][1]-valuation[0][1]), 'baseline_max_drawdown_pct':str(drawdown*100),
 'executions':snapshot['Symbols']['BTC_USDT']['TradeStatus'],'fees_paid_usdt':0,'realized_net_usdt':0,
 'native_replay_sha256':digest('official-fmz-tick-run-12m.json'), 'first_minute_matches':True,
}
(root/'independent-fmz-5092.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result)
