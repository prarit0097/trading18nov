import asyncio
import gzip
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import file_digest
from types import SimpleNamespace as NS
from urllib.parse import urlencode

import replay5974 as replay


ROOT, MARKET, US = replay.ROOT, replay.market, replay.US
STEM='nonpine-round81-hummingbot-full-trading-example-5974'
EPOCH=datetime(1970,1,1,tzinfo=UTC)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path,content):
    path.write_text(json.dumps(content,indent=2,default=str,ensure_ascii=True)+'\n',encoding='utf-8')


def utc(value):
    return (EPOCH+timedelta(microseconds=value)).isoformat()


def micros(value):
    t=datetime.fromisoformat(value)-EPOCH
    return (t.days*86400+t.seconds)*US+t.microseconds


async def original_clock_action_probe():
    base=replay.host.r71.base_verifier(replay.OLDER/'verify_statarb5985.py')
    env=replay.bind(base)
    rules,_=await base.rule_data(replay.OLDER)
    clock=replay.Broker(env,rules)

    class IntentTracker:
        def __init__(self,strategy,config,update_interval,max_retries):
            self.config=config
            self.executor_info=NS(is_active=True,id=config.id,connector_name=config.connector_name,trading_pair=config.trading_pair,
                                  side=config.side,config=config,filled_amount_quote=D(0),status=replay.host.Status.RUNNING,
                                  net_pnl_pct=D(0),net_pnl_quote=D(0),custom_info={},type=config.type,
                                  timestamp=config.timestamp,is_trading=False)

        def start(self):
            pass

    kinds={key:IntentTracker for key in ('position_executor','order_executor')}
    orchestrator=replay.StudyOrchestrator(clock,kinds)
    live=replay.LiveQueueHost(clock,orchestrator)
    cfg=env['FullTradingExampleConfig'](id='one-second-actions-only')
    live.add_controller(cfg)
    ctrl=live.controllers[cfg.id]
    assert ctrl.update_interval==1
    ctrl.executors_update_event.set()
    listener=asyncio.create_task(live.listen_to_executor_actions())
    stream=MARKET.quote_stream()
    quote=next(stream)
    packets=[]
    try:
        for second in range(replay.START,replay.START+4):
            clock.at=second*US
            while quote.received<=clock.at:
                clock.book=quote
                quote=next(stream)
            before=len(orchestrator.active_executors.get(cfg.id,[]))
            await ctrl.control_task()
            await asyncio.sleep(0)
            committed=orchestrator.active_executors[cfg.id][before:]
            packets.append({'at_utc':utc(clock.at),'native_n_open_orders':ctrl.processed_data['n_open_orders'],
                            'new_order_intents':[w.config.model_dump(mode='json') for w in committed]})
    finally:
        listener.cancel()
        try:
            await listener
        except asyncio.CancelledError:
            pass
    assert [p['native_n_open_orders'] for p in packets]==[0,1,3,4]
    assert [len(p['new_order_intents']) for p in packets]==[1,2,1,0]
    first=packets[0]['new_order_intents'][0]
    assert first['type']=='position_executor' and first['triple_barrier_config']['open_order_type']==2
    assert all(row['execution_strategy']=='LIMIT_MAKER' for row in packets[1]['new_order_intents'])
    assert packets[2]['new_order_intents'][0]['execution_strategy']=='LIMIT_CHASER'
    return {'purpose':'Exact live queue/action branches with planned executor reports only. Additional actions are neither booked nor scored.',
            'source_default_controller_interval_seconds':1,'settings':cfg.model_dump(mode='json'),'ticks':packets}


def market_proof(rows, placements):
    opened={row['witness']['id']:row for row in rows[:-1]}
    channels=[{'channel':name,'symbols':['ethusdt']} for name in ('trade','bookTicker','depth')]
    latest_bbo, depth_marks, native, archives={}, {}, {}, {}
    for offset,order in zip((0,5),placements,strict=True):
        path=ROOT/f'ethusd-native-{offset}.jsonl.gz'
        query=urlencode({'from':'2026-11-01','offset':offset,'filters':json.dumps(channels,separators=(',',':'))})
        archives[path.name]={'url':f'https://api.tardis.dev/v1/data-feeds/binance-futures?{query}',
                             'required_header':'Accept-Encoding: gzip','sha256':digest(path)}
        with gzip.open(path,'rt',encoding='ascii') as stream:
            for line in stream:
                if not line.strip():
                    continue
                stamp,wire=line.split(' ',1)
                package=json.loads(wire)
                msg=package.get('data',package)
                assert msg['s']=='ETHUSDT'
                at=micros(stamp)
                if msg['e']=='trade' and msg['t'] in opened:
                    w=opened[msg['t']]['witness']
                    assert msg['T']*1000==w['observed'] and at==w['received']
                    assert msg['m'] and D(msg['p'])==D(w['price']) and D(msg['q'])==D(w['qty'])
                    native[msg['t']]={'collector_time':stamp,'frame':msg}
                if msg['e']=='bookTicker' and at<=order['at_us']:
                    latest_bbo[order['order']]={'collector_time':stamp,'frame':msg}
                if msg['e']=='depthUpdate' and at==order['book']['received'] and msg['E']*1000==order['book']['observed']:
                    bids={D(p):D(q) for p,q in msg['b']}
                    asks={D(p):D(q) for p,q in msg['a']}
                    best_bid, best_ask=D(order['book']['bid']), D(order['book']['ask'])
                    if best_bid in bids:
                        assert bids[best_bid]==D(order['book']['bid_amount'])
                    if best_ask in asks:
                        assert asks[best_ask]==D(order['book']['ask_amount'])
                    depth_marks[order['order']]={'collector_time':stamp,'event_ms':msg['E'],'first_update_id':msg['U'],'last_update_id':msg['u'],
                                                'observed_bid_quantity_if_updated':bids.get(best_bid),
                                                'observed_ask_quantity_if_updated':asks.get(best_ask)}
    assert set(native)==set(opened) and len(latest_bbo)==len(depth_marks)==2
    for order in placements:
        inline=latest_bbo[order['order']]
        msg=inline['frame']
        assert msg['T']*1000<=micros(inline['collector_time'])<=order['at_us']
        assert D(msg['b'])==D(order['book']['bid']) and D(msg['a'])==D(order['book']['ask'])
    assert D(latest_bbo[placements[-1]['order']]['frame']['B'])>=D(rows[-1]['qty'])
    official={}
    for ident,exchange,maker,price,qty in MARKET.source.prints(MARKET.OLDER,'ETHUSDT',Counter()):
        if ident not in opened:
            continue
        item=opened[ident]['witness']
        assert exchange==item['observed'] and maker and price==D(item['price']) and qty==D(item['qty'])
        official[ident]={'exchange_us':exchange,'price':price,'quantity':qty,'is_buyer_maker':maker}
        if set(official)==set(opened):
            break
    assert set(official)==set(native)
    return {'input_files':archives,'native_opening_signs':native,'official_daily_prints':official,
            'latest_native_bbo_at_acks':latest_bbo,'matching_raw_depth_update_receipts':depth_marks}


def decimal_proof(result):
    assert result['native_exit_type']=='TIME_LIMIT' and result['native_terminal_status']=='TERMINATED'
    assert D(result['settled_position'])==result['unsettled_orders']==result['unprocessed_queue_packets']==0
    assert result['controller_poll_s']==360 and result['native_exec_clock_s']==1
    action=result['action']
    assert action['connector_name']=='binance_perpetual' and action['trading_pair']=='ETH-USDT'
    assert D(action['amount'])==D('.100') and action['leverage']==1
    bounds=action['triple_barrier_config']
    assert D(bounds['stop_loss'])==D('.02') and D(bounds['take_profit'])==D('.03') and bounds['time_limit']==300
    assert bounds['open_order_type']==2 and 'keep_position' not in action
    opening,closing=result['orders']
    born=int(action['timestamp']*US)
    assert opening['time_us']==born+US and closing['time_us']==born+300*US
    assert opening['type']=='LIMIT' and opening['side']=='BUY'
    assert closing['type']=='MARKET' and closing['side']=='SELL'
    for order,event in zip(result['orders'],result['event_receipts'],strict=True):
        assert order['id']==event['order'] and event['at_us']-order['time_us']==replay.ACK_US
        assert event['wire']['type']==order['type'] and event['wire']['side']==order['side']
        assert event['wire']['symbol']=='ETHUSDT' and 'positionSide' not in event['wire']
        assert 'reduceOnly' not in event['wire'] and order['position_action']=='OPEN'
    assert result['event_receipts'][0]['wire']['timeInForce']=='GTC'
    assert 'price' not in result['event_receipts'][1]['wire']
    opens,exit=result['fills'][:-1],result['fills'][-1]
    assert len(opens)==4 and all(r['class']=='maker' and r['order']==opening['id'] for r in opens)
    assert exit['class']=='taker' and exit['order']==closing['id'] and exit['at_us']==result['event_receipts'][1]['at_us']
    assert len({r['witness']['id'] for r in opens})==4
    for fill in opens:
        w=fill['witness']
        assert result['event_receipts'][0]['at_us']<w['observed']<=w['received']==fill['at_us']
        assert D(w['price'])<D(fill['price']) and D(fill['qty'])<=D(w['qty']) and w['side']=='sell'
    amount=sum(D(f['qty']) for f in opens)
    assert amount==D(exit['qty'])==D('.100') and D(opens[-1]['remaining_position'])==amount
    assert D(exit['remaining_position'])==0
    entry_notional=sum(D(f['qty'])*D(f['price']) for f in opens)
    exit_notional=D(exit['qty'])*D(exit['price'])
    assert D(exit['witness']['bid'])==D(exit['price']) and D(exit['witness']['bid_amount'])>=amount
    gross=exit_notional-entry_notional
    fee=entry_notional*MARKET.FEES['maker']+exit_notional*MARKET.FEES['taker']
    net=gross-fee
    assert gross==D('.027')==D(result['costs']['gross_USDT'])
    assert fee==D('.1577865')==D(result['costs']['fee_USDT'])==sum(D(r['fees_USDT']) for r in result['fills'])
    assert net==D('-.1307865')==D(result['costs']['net_USDT'])
    rates=MARKET.source.funding(MARKET.OLDER,'ETHUSDT')
    assert rates==result['funding_rows']
    assert all(not opens[0]['at_us']<=micros(r['time'])<=exit['at_us'] for r in rates)
    peak=mark_dd=D(0)
    for point in [D(0),*[D(m) for _,m in result['marks']],net]:
        peak=max(peak,point)
        mark_dd=max(mark_dd,peak-point)
    return {'maker_entry_average':entry_notional/amount,'taker_exit_price':D(exit['price']),'position_amount':amount,
            'decision_utc':utc(born),'first_fill_utc':utc(opens[0]['at_us']),'opened_full_utc':utc(opens[-1]['at_us']),
            'time_barrier_request_utc':utc(closing['time_us']),'flat_fill_utc':utc(exit['at_us']),
            'terminal_utc':utc(int(result['native_close_timestamp']*US)),
            'gross':gross,'fees':fee,'net':net,'funding':D(0),'closed_dd':-net,'observed_one_second_net_mark_dd':mark_dd}


async def main():
    raw=ROOT/'queue-action5974.json'
    assert raw.read_bytes()==(ROOT/'queue-action5974-repeat.json').read_bytes()
    result=load(raw)
    scope=decimal_proof(result)
    proof=market_proof(result['fills'],result['event_receipts'])
    default_branch=await original_clock_action_probe()
    original_history=load(ROOT/'source-history.json')
    history=[{'commit':item['sha'],'subject':item['commit']['message'].splitlines()[0],
              'authored_utc':item['commit']['author']['date'],'url':item['html_url']} for item in original_history]
    assert [h['commit'] for h in history]==['cf3c6619b383389103562ca654da9cd9998e812a',
        'd2a9332bdbd7eb135722fe1aa9b11ed49631f22e','02b87048d9c576d6ce2a017ecaa6a6f00cc2e5ea','e0ec529554a1717f03acdb8c2721c3755aac6aeb']
    market_prior=load(MARKET.OLDER/'nonpine-round66-hummingbot-perpetual-pmm-5996.json')
    archives={filename:receipt for filename,receipt in market_prior['public_tape_files'].items() if filename.startswith('ETHUSDT')}
    for file,receipt in archives.items():
        assert digest(MARKET.OLDER/file)==receipt['sha256']
    upstream={k:{'url':f'https://github.com/hummingbot/hummingbot/blob/{replay.PIN}/{path}','sha256':h}
              for k,(path,h) in replay.PINS.items()}
    b=replay.host.r71.base_verifier(replay.OLDER/'verify_statarb5985.py')
    role_files=('controller_base.py','backtesting_engine_base.py','position_executor.py','perpetual_derivative_py_base.py')
    for k in role_files:
        path,h=b.SOURCES[k]
        upstream[k]={'url':f'https://github.com/hummingbot/hummingbot/blob/{replay.PIN}/{path}','sha256':h}
    upstream['binance_perpetual_derivative.py']=market_prior['source_files']['binance_perpetual_derivative.py']
    coverage=[[5974,'Tested · live queue dispatch and native closed time-limit path',
               'The pinned generic live host consumes the controller queue. One isolated ETH 0.1 perpetual GTC opening fills and its native 300-second barrier closes it with no residual. The disconnected standard backtester and full default one-second session remain unscored.']]
    net,fee,gross,dd=(float(scope[k]) for k in ('net','fees','gross','closed_dd'))
    rows=[{'id':5974,'group':'Hummingbot Full Trading Example / official live-queue first path',
           'market':'Binance ETH-USDT USD-M perpetual','quote_currency':'USDT',
           'period':'2026-11-01 00:00:11–00:05:12 UTC','exit':'Native time-limit MARKET order after GTC LIMIT entry. Unlevered 0.1 ETH restores ONEWAY inventory.',
           'interval':'360s isolated controller dispatch and 1s executor; 250ms modeled receipt','trades':1,'unsettled':0,
           'gross_wins':1,'fee_wins':0,'net_wins':0,'gross':gross,'fees':fee,'after_fees':net,'net':net,
           'execution':0,'funding':0,'gross_dd':0,'fee_dd':dd,'net_dd':dd,'net_dd_pct':float(scope['closed_dd']/replay.CAPITAL),
           'realized_gross':gross,'realized_after_fees':net,'realized_net':net}]
    report={'schema':'nonpine-verified-native-evidence-v1','coverage':coverage,'results':rows,'upstream_commit':replay.PIN,
            'source_files':upstream,'authored_revision_history':history,
            'initial_blocker':'The pinned backtester initializes the controller without a queue, only acting on directly returned executor actions. The example sends orders via put_nowait and returns an empty list. The prior installed-queue control produced intents but no simulated executor.',
            'official_host_path':{'docs':'https://hummingbot.org/strategies/v2-strategies/walkthrough-controller/',
                                  'generic_script':f'https://github.com/hummingbot/hummingbot/blob/{replay.PIN}/scripts/v2_with_controllers.py',
                                  'sequence':'Exact module resolution, base Controller constructor, generic StrategyV2Base add_controller and live queue listener, native orchestrator action/creation, and PositionExecutor decision/callback bodies. Model connector transport is memory only.',
                                  'opening_override_discrepancy':'The source comment and call request execution_strategy MARKET. The branch with a triple barrier omits that field when constructing PositionExecutorConfig. TripleBarrierConfig defaults to LIMIT; PositionExecutor resolves absent BUY entry price at BestBid.',
                                  'ordinary_1s_actions_only':default_branch},
            'selected_fixture':{'market':'Binance ETH USD-M at first predeclared 00:00:11 UTC decision on 2026-11-01',
                                'scope':'The documented live host and queue are reproduced in an offline fixture. The controller clock property is changed from 1s to 360s before first dispatch, while the executor stays at 1s. This separates the first 300-second cycle from later example scenarios. No moves to the published decision, amount, or barriers.',
                                'startup_order_phase':'One executor scheduling tick before first submit, then 250 ms modeled memory-only venue receipt. Source transport call traversed lot/notional and ordinary LIMIT/market wire branches.',
                                'mode':'ONEWAY configured in the offline market host. FullTradingExample supplies no account position-mode override. The source sends a normal non-reduce-only sell on that mode. In this scoped fixture it nets the one long exactly.',
                                'fees':{'maker':MARKET.FEES['maker'],'taker':MARKET.FEES['taker'],
                                        'regular_user_assumption':'https://www.binance.com/en-AU/support/faq/detail/360033544231'},
                                'starting_collateral_usdt':replay.CAPITAL},
            'closed_scope':scope,'exact_runtime':result,'independent_receipts':proof,'archived_market_inputs':archives,
            'public_rules':market_prior['venue_precision_metadata'],
            'drawdown_basis':'Workbook uses closed equity. Detailed mark path uses one-second visible top bid, assumes taker exit fee, and carries no prior portfolio inventory.',
            'limitations':['One selected example path and one day. First-path success does not cover maker/chaser lifecycle, full default live cadence, or native backtester operation.',
                           'Historical raw streams establish signed printed and BBO capacity. Real queue priority, account-specific fees, exact timing and real fills are unobserved.'],
            'verification_sha256':{name:digest(ROOT/name) for name in ('replay5974.py','verify5974.py','queue-action5974.json','source-history.json')}}
    save(ROOT/f'{STEM}.json',report)
    save(ROOT/f'{STEM}-workbook.json',{'coverage':coverage,'results':rows,'source_report':f'{STEM}.json'})
    print('Verified original 1s action branches, 0.1 ETH maker open / market timed exit, four official trade receipts and causal native BBO')
    print('Decimal replay accounting',scope)


if __name__=='__main__':
    asyncio.run(main())
