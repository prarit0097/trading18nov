from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv, io, json

UTC = timezone.utc
day = datetime(2023, 2, 9, tzinfo=UTC)
ms = lambda t: int(t.timestamp() * 1000)
ts = lambda n: datetime.fromtimestamp(n/1000, UTC).isoformat()
limits = json.loads(Path('E:/coding/code/Trade/crypto-trader-skills/research/fmz-round39-pine-zero-panel-evidence.json').read_text(encoding='utf-8'))['impossible_piner_fill_witness']
entry = D(str(limits['entry_limit']))
claimed_exit = D(str(limits['piner_claimed_same_day_exit']))

def rows(path):
    with ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, encoding='utf-8'))

def hourly(market, month):
    out = [(int(r['open_time']), *[D(r[x]) for x in ('open','high','low','close','volume')]) for r in rows(f'{market}-1h-2023-{month:02d}.zip')]
    assert all(b[0]-a[0] == 3600000 for a,b in zip(out,out[1:]))
    return out

def ohlcv(rows):
    return [rows[0][1], max(x[2] for x in rows), min(x[3] for x in rows), rows[-1][4], sum(x[5] for x in rows)]

def period(tape, start, end):
    out = [row for row in tape if ms(start)<=row[0]<ms(end)]
    assert len(out)==int((end-start).total_seconds()/3600)
    return out

def scan_trades(path, entry, claimed_exit, stop=None, take=None):
    first_limit_trade = None
    first_market_sell = None
    first_claimed_exit_trade = None
    first_post_limit_max_trade = None
    first_post_limit_claimed_exit = None
    first_post_limit_aggressive_exit = None
    first_stop_trade = None
    first_take_trade = None
    rows_seen = 0
    pre_limit_claimed_exit_quantity = D(0)
    market_sell_at_or_below_entry = D(0)
    max_any = D(0)
    last = 0
    for r in rows(path):
        t = int(r['transact_time'])
        assert t >= last, (path,t,last)
        last = t
        p = D(r['price'])
        q = D(r['quantity'])
        if r['is_buyer_maker'].lower() not in ('true','false'):
            raise ValueError(r)
        sell = r['is_buyer_maker'].lower() == 'true'
        rows_seen += 1
        max_any = max(p,max_any)
        def event():
            return {
                'aggregate_trade_id': int(r['agg_trade_id']),
                'timestamp_utc': ts(t), 'price': str(p), 'quantity_btc': str(q),
                'aggressor_side': 'sell' if sell else 'buy',
            }
        if stop is not None and p <= stop and first_stop_trade is None:
            first_stop_trade = event()
        if take is not None and p >= take and first_take_trade is None:
            first_take_trade = event()
        if first_limit_trade is None and p <= entry:
            first_limit_trade = event()
        if sell and p <= entry:
            market_sell_at_or_below_entry += q
            if first_market_sell is None:
                first_market_sell = event()
        if p >= claimed_exit:
            if first_claimed_exit_trade is None:
                first_claimed_exit_trade = event()
            if first_limit_trade is None:
                pre_limit_claimed_exit_quantity += q
            elif first_post_limit_claimed_exit is None:
                first_post_limit_claimed_exit = event()
        if first_limit_trade is not None:
            if first_post_limit_max_trade is None or p>D(first_post_limit_max_trade['price']):
                first_post_limit_max_trade = event()
            if p>=claimed_exit and not sell and first_post_limit_aggressive_exit is None:
                first_post_limit_aggressive_exit = event()
    return {
        'first_tick_at_or_below_indicative_stop':first_stop_trade,
        'first_tick_at_or_above_indicative_take':first_take_trade,
        'archive': path, 'rows': rows_seen, 'max_any': str(max_any), 'first_limit_tick': first_limit_trade,
        'first_eligible_aggressive_sell': first_market_sell,
        'aggressive_sell_quantity_btc_at_or_below_entry': str(market_sell_at_or_below_entry),
        'first_claimed_exit_tick': first_claimed_exit_trade,
        'total_quantity_btc_at_or_above_exit_before_first_entry': str(pre_limit_claimed_exit_quantity),
        'maximum_tick_at_or_after_first_limit_tick': first_post_limit_max_trade,
        'first_event_at_claimed_exit_after_entry': first_post_limit_claimed_exit,
        'first_aggressive_buy_at_claimed_exit_after_entry': first_post_limit_aggressive_exit,
    }

btc = hourly('BTCUSDT',2)
eth = hourly('ETHUSDT',2)
period_days = [day + timedelta(days=i) for i in range(-3,0)]
signal_rows = [ohlcv(period(btc,d,d+timedelta(days=1))) for d in period_days]
source_btc_limit = D('.95') * sum(sum(r[:4])/4 for r in signal_rows) / 3
assert abs(source_btc_limit - entry) < D('0.00000001'), source_btc_limit
eth_days = [ohlcv(period(eth,d,d+timedelta(days=1))) for d in period_days]
corresponding_eth_limit = D('.95')*sum(sum(r[:4])/4 for r in eth_days)/3
eth_day = ohlcv(period(eth,day,day+timedelta(days=1)))

feb9 = scan_trades('BTCUSDT-aggTrades-2023-02-09.zip',source_btc_limit,claimed_exit)
stop_ref = source_btc_limit * D('.98')
take_ref = source_btc_limit * D('1.05')
feb13 = scan_trades('BTCUSDT-aggTrades-2023-02-13.zip',source_btc_limit,claimed_exit,stop=stop_ref)
feb15 = scan_trades('BTCUSDT-aggTrades-2023-02-15.zip',source_btc_limit,claimed_exit,take=take_ref)
first_hour = next(r[0] for r in period(btc,day,day+timedelta(days=1)) if r[3]<=source_btc_limit)
assert first_hour==limits['earliest_eligible_1h_start']
assert feb9['first_limit_tick'] and feb9['first_eligible_aggressive_sell']
assert feb9['first_claimed_exit_tick'] and D(feb9['total_quantity_btc_at_or_above_exit_before_first_entry'])>0
assert not feb9['first_event_at_claimed_exit_after_entry'] and not feb9['first_aggressive_buy_at_claimed_exit_after_entry']
assert D(feb9['maximum_tick_at_or_after_first_limit_tick']['price']) < claimed_exit
assert feb13['first_claimed_exit_tick'] is None
assert feb13['first_tick_at_or_below_indicative_stop']['timestamp_utc'].startswith('2023-02-13T16:')
assert feb15['first_claimed_exit_tick']['timestamp_utc'].startswith('2023-02-15T18:')
assert feb15['first_tick_at_or_above_indicative_take']['timestamp_utc'].startswith('2023-02-15T16:')
subsequent_bars = period(btc,day+timedelta(days=1),day+timedelta(days=7))
assert ts(next(r[0] for r in subsequent_bars if r[3] <= stop_ref)).startswith('2023-02-13T16:')
assert ts(next(r[0] for r in subsequent_bars if r[2] >= take_ref)).startswith('2023-02-15T16:')
assert ts(next(r[0] for r in subsequent_bars if r[2] >= claimed_exit)).startswith('2023-02-15T18:')

nov = hourly('BTCUSDT',11)
nov8 = datetime(2023,11,8,tzinfo=UTC)
last = ohlcv(period(nov,nov8,nov8+timedelta(hours=16)))
assert last[:4]==list(map(D,['35406.5','35485','35073','35231.3']))
assert abs(last[4]-D('122465.23'))<D('.2')
manifest = json.loads(Path('archive-manifest.json').read_text(encoding='utf-8'))
for item in manifest:
    assert sha256(Path(item['file']).read_bytes()).hexdigest()==item['sha256']
output = {
 'archive_manifest':manifest,
 'native_btc_noncausal_close_candidate':{
  'source_signal_bars_utc': [d.isoformat() for d in period_days],
  'source_limit': str(source_btc_limit), 'piner_claimed_exit':str(claimed_exit),
  'earliest_qualifying_hour_utc': ts(first_hour),'feb9':feb9,'feb13':feb13,'feb15':feb15,
  'indicative_trigger_levels_no_assumed_position': {
    'lower':str(stop_ref),'upper':str(take_ref),
    'assumption':'2% and 5% are applied to the limit solely to locate market-price regions. Historic fill price and commission-inclusive FMZ position average are unresolved.'
  },
  'boundary':'Signed public prints bound chronology. They do not prove the unknowable order queue, adapter call or publisher account fill.',
 },
 'eth_market_observation_no_strategy_score':{
  'time_utc':day.isoformat(), 'source_limit_using_previous_3d':str(corresponding_eth_limit),
  'minimum_price_on_day':str(eth_day[2]),
  'price_touched':eth_day[2]<=corresponding_eth_limit,
 },
 'native_chart_terminal_cutoff':{
  'utc_start':nov8.isoformat(),'utc_end_exclusive':(nov8+timedelta(hours=16)).isoformat(),
  'native_binance_ohlcv':[str(x) for x in last], 'publisher_v_btc':'122465.23',
  'volume_delta_btc':str(last[4]-D('122465.23')),
 },
}
Path('signed-tape-receipt.json').write_bytes((json.dumps(output,indent=2)+'\n').encode())
print(json.dumps(output['native_btc_noncausal_close_candidate'], indent=2))
