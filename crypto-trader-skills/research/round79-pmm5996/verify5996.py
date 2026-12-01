import gzip
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import file_digest
from urllib.parse import urlencode

import replay5996 as model


ROOT, OLDER, SYMBOL = model.ROOT, model.OLDER, model.SYMBOL
SEAL = 'nonpine-round79-hummingbot-perpetual-pmm-5996-execution'
EPOCH = datetime(1970,1,1,tzinfo=timezone.utc)
CHANNELS = [{'channel':name,'symbols':[SYMBOL.lower()]} for name in ('trade','bookTicker','depth')]


def sha(path):
    with path.open('rb') as src:
        return file_digest(src,'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, contents):
    path.write_text(json.dumps(contents,indent=2,default=str,ensure_ascii=True)+'\n',encoding='utf-8')


def utc(t):
    return (EPOCH+timedelta(microseconds=t)).isoformat()


def micros(t):
    d=datetime.fromisoformat(t)-EPOCH
    return d.days*86400*model.US+d.seconds*model.US+d.microseconds


def native(fills, orders):
    interests = {f['witness']['id']:f['witness'] for f in fills if f['fill_class']=='maker'}
    raw_sources, trade_proofs, book_proofs, depth_proofs = {}, {}, {}, {}
    for offset, order in zip((126,127),orders,strict=True):
        path = ROOT / f'binance-eth-native-{offset}.jsonl.gz'
        query = urlencode({'from':'2026-11-01','offset':offset,'filters':json.dumps(CHANNELS,separators=(',',':'))})
        raw_sources[path.name]={'url':f'https://api.tardis.dev/v1/data-feeds/binance-futures?{query}','sha256':sha(path),
                                'size_bytes':path.stat().st_size,'request_header':'Accept-Encoding: gzip'}
        with gzip.open(path,'rt',encoding='ascii') as raw:
            for line in raw:
                if not line.strip():
                    continue
                stamp,body=line.split(' ',1)
                obj=json.loads(body)
                msg=obj.get('data',obj)
                assert msg['s']==SYMBOL
                at=micros(stamp)
                if msg['e']=='trade' and msg['t'] in interests:
                    witness=interests[msg['t']]
                    assert msg['T']*1000==witness['observed'] and at==witness['received']
                    assert msg['m'] and D(msg['p'])==D(witness['price']) and D(msg['q'])==D(witness['qty'])
                    trade_proofs[msg['t']]={'collector_stamp':stamp,'message':msg}
                if msg['e']=='bookTicker' and at<=order['modeled_us']:
                    book_proofs[order['id']]={'collector_stamp':stamp,'message':msg}
                bbo=order['book']
                if msg['e']=='depthUpdate' and at==bbo['received'] and msg['E']*1000==bbo['observed']:
                    levels={D(p):D(q) for p,q in msg['b']}
                    offers={D(p):D(q) for p,q in msg['a']}
                    if D(bbo['bid']) in levels:
                        assert levels[D(bbo['bid'])]==D(bbo['bid_amount'])
                    if D(bbo['ask']) in offers:
                        assert offers[D(bbo['ask'])]==D(bbo['ask_amount'])
                    depth_proofs[order['id']]={'collector_stamp':stamp,'update_event_ms':msg['E'],
                                               'first_update_id':msg['U'],'last_update_id':msg['u'],
                                               'best_bid_if_in_update':levels.get(D(bbo['bid'])),
                                               'best_ask_if_in_update':offers.get(D(bbo['ask']))}
    assert set(trade_proofs)==set(interests)
    assert len(book_proofs)==len(depth_proofs)==2
    for order in orders:
        row=book_proofs[order['id']]
        msg=row['message']
        assert msg['T']*1000<=micros(row['collector_stamp'])<=order['modeled_us']
        assert D(msg['b'])==D(order['book']['bid']) and D(msg['a'])==D(order['book']['ask'])
    assert D(book_proofs[orders[-1]['id']]['message']['B'])>=D(fills[-1]['qty'])

    remaining=set(interests)
    official_proofs={}
    for ident,exchange,buyer_maker,price,qty in model.source.prints(OLDER,SYMBOL,Counter()):
        if ident not in remaining:
            continue
        hit=interests[ident]
        assert buyer_maker and hit['side']=='sell' and hit['observed']==exchange
        assert price==D(hit['price']) and qty==D(hit['qty'])
        official_proofs[ident]={'price':price,'notional_base_quantity':qty,'is_buyer_maker':buyer_maker,
                                'exchange_timestamp_us':exchange}
        remaining.remove(ident)
        if not remaining:
            break
    assert not remaining
    return {'data_files':raw_sources,'trade_frames':trade_proofs,'first_party_archive_trades':official_proofs,
            'latest_native_bbo_before_ack':book_proofs,'depth_updates_with_replay_bbo_receipts':depth_proofs}


def prove(result):
    assert result['status']=='First source-managed unencumbered flat cohort'
    state=result['state']
    assert D(state['remaining_position'])==0 and not state['remaining_order_ids'] and state['closed_steps']==1
    assert D(state['model_max_margin_requirement'])<model.CAPITAL
    fills=result['fills']
    opens=[f for f in fills if f['position_action']=='OPEN']
    closes=[f for f in fills if f['position_action']=='CLOSE']
    assert len(opens)==13 and len(closes)==1 and all(f['fill_class']=='maker' for f in opens)
    [exit_fill]=closes
    assert exit_fill['fill_class']=='taker' and exit_fill['direction']=='SELL'
    all_orders={o['id']:o for o in result['orders'] if o['event']=='admit'}
    [entry_order]=[all_orders[k] for k in {f['order'] for f in opens}]
    exit_order=all_orders[exit_fill['order']]
    assert all_orders['local-order-241']['wire']['side']=='SELL'
    [cancellation]=[r for r in result['orders'] if r['id']=='local-order-241' and r['event']=='cancel']
    assert cancellation['modeled_us']==exit_order['modeled_us']
    assert entry_order['position_action']=='OPEN' and entry_order['wire']['side']=='BUY'
    assert exit_order['position_action']=='CLOSE' and exit_order['source_route']=='profit_taking_proposal'
    assert D(entry_order['price'])==D(exit_order['price'])==D('2268.72')
    for o in (entry_order,exit_order):
        assert o['wire']['timeInForce']=='GTC' and o['wire']['type']=='LIMIT'
        assert o['modeled_us']-o['source_request_us']==model.RECEIPT
        assert o['source_request_us']>=o['decision_book']['received']
        assert o['modeled_us']>=o['book']['received']>o['source_request_us']
        assert o['book']['received']>=o['book']['observed']
    assert exit_order['wire']['reduceOnly']=='true' and 'reduceOnly' not in entry_order['wire']
    assert D(entry_order['price'])<D(entry_order['book']['ask'])
    assert D(exit_order['book']['bid'])>=D(exit_order['price']) and D(exit_order['book']['bid_amount'])>=D(exit_fill['qty'])
    assert D(exit_order['decision_book']['ask'])>D(entry_order['price'])
    assert D(exit_fill['price'])==D(exit_order['book']['bid'])==D('2268.85')
    assert exit_fill['modeled_us']==exit_order['modeled_us']
    assert len({f['witness']['id'] for f in opens})==len(opens)
    assert all(entry_order['modeled_us']<f['witness']['observed']<=f['modeled_us']<exit_order['source_request_us'] for f in opens)
    assert all(D(f['witness']['price'])<D(entry_order['price']) and D(f['qty'])<=D(f['witness']['qty']) for f in opens)
    maker_qty=sum(D(f['qty']) for f in opens)
    assert maker_qty==D(exit_fill['qty'])==1
    signed_cap=sum(D(f['witness']['qty']) for f in opens)
    assert signed_cap>=maker_qty
    assert D(opens[-1]['remaining_position'])==1 and D(exit_fill['remaining_position'])==0
    assert D(opens[-1]['remaining_order'])==D(exit_fill['remaining_order'])==0
    opening_notional=sum(D(f['qty'])*D(f['price']) for f in opens)
    gross=D(exit_fill['price'])*maker_qty-opening_notional
    fee_rate=model.FEES
    fees=opening_notional*fee_rate['maker']+D(exit_fill['price'])*maker_qty*fee_rate['taker']
    assert gross==D(result['gross_usdt'])==D('0.13')
    assert fees==D(result['fee_usdt'])==sum(D(f['fee_usdt']) for f in fills)==D('1.588169')
    opened=opens[0]['modeled_us']
    settled=exit_fill['modeled_us']
    official_funding=model.source.funding(OLDER,SYMBOL)
    assert official_funding==result['funding_records']
    assert not any(opened<=micros(r['time'])<=settled for r in official_funding)
    assert all(D(r['position'])==D(r['posting_usdt'])==0 for r in result['funding_cashflows'])
    net=gross-fees
    path=[D(0)]+[D(mark) for _,mark in result['observed_marked']]
    assert path[-1]==net
    peak, intratrade=D(0),D(0)
    for point in path:
        peak=max(peak,point)
        intratrade=max(intratrade,peak-point)
    return {'gross':gross,'fees':fees,'net':net,'funding':D(0),'gross_dd':D(0),'closed_fee_net_dd':max(D(0),-net),
            'observed_one_second_taker_liquidation_net_dd':intratrade,'open_us':opened,'close_us':settled,'quantity':maker_qty,
            'opening_notional':opening_notional,'total_signed_through_capacity':signed_cap,
            'modeled_close_execution_price_improvement_vs_limit_usdt':gross},[entry_order,exit_order],cancellation


def main():
    result=read(ROOT/'exact-action5996.json')
    assert result==read(ROOT/'exact-action5996-repeat.json')
    scope, orders, canceled=prove(result)
    witness=native(result['fills'],orders)
    prior=read(OLDER/'nonpine-round66-hummingbot-perpetual-pmm-5996.json')
    historical_shadow=prior['causal_public_tape'][SYMBOL]['conditional_venue_replay']
    assert historical_shadow['observed_price_interaction_with_shadow_quotes']['print_strict_through']==0
    assert historical_shadow['observed_price_interaction_with_shadow_quotes']['quote_strict_through']==0
    coverage=[[5996,'Tested · one native ETH perpetual maker entry and crossing take-profit',
               'An explicitly configured tighter bid and ask on the chronological Binance ETH USD-M historical replay completed one round trip. Native GTC reduce-only exit consumed quoted bid size. Measured 1.458169 USDT loss net of modeled fees. Wider publisher startup fixture remains unscored.']]
    net=float(scope['net'])
    dd=float(scope['closed_fee_net_dd'])
    results=[{'id':5996,'group':'Hummingbot V1 perpetual_market_making / ETH spread alternate',
              'market':'Binance ETH-USDT USD-M perpetual', 'quote_currency':'USDT',
              'period':'2026-11-01 02:06:59.251918–02:07:00.250000 UTC',
              'exit':'Native zero-spread take-profit via GTC reduce-only SELL through the book. One maker entry, one taker exit.',
              'interval':'1 s strategy clock, 250 ms modeled connector receipt', 'trades':1,'unsettled':0,
              'gross_wins':1,'fee_wins':0,'net_wins':0,'gross':float(scope['gross']),'fees':float(scope['fees']),
              'after_fees':net,'net':net,'execution':0,'funding':0,'gross_dd':0,'fee_dd':dd,'net_dd':dd,
              'net_dd_pct':float(scope['closed_fee_net_dd']/model.CAPITAL),'realized_gross':float(scope['gross']),
              'realized_after_fees':net,'realized_net':net}]
    archive_inputs={name:data for name,data in prior['public_tape_files'].items() if name.startswith(SYMBOL)}
    for name,receipt in archive_inputs.items():
        assert sha(OLDER/name)==receipt['sha256']
    report={'schema':'nonpine-verified-native-evidence-v1','coverage':coverage,'results':results,
            'source_commit':prior['pinned_commit'],'source_files':prior['source_files'],
            'official_configuration_url':'https://hummingbot.org/strategies/v1-strategies/perpetual-market-making/#strategy-configs',
            'scope':{'prior_wider_fixture':{'bid_pct':'1.00','ask_pct':'2.00','posted_opening_orders':historical_shadow['native_control_ticks_and_tape_records']['order_intents'],
                                           'fully_matched_fills':0,'notes':'The upstream ETH starter unit test uses Binance spot and was rejected as a derivative runtime. R66 offline USD-M shadow showed no price interactions with those spreads.'},
                     'alternate_executed':{'bid_pct':model.BID_PCT,'ask_pct':model.ASK_PCT,'capital_usdt':model.CAPITAL,
                                           'mode':'ONEWAY','leverage':5,'amount_base':'1.000','refresh_seconds':60,
                                           'filled_order_delay_seconds':60,'tp_pcts':'0','stop_trigger_pct':'0','stop_buffer_pct':'0.5',
                                           'market':'Binance ETH/USDT perpetual','test_start':utc((model.T0+11)*model.US),
                                           'venue_admission_model_observed_peak_margin_usdt':result['state']['model_max_margin_requirement']},
                     'selection':'One alternate was fixed before replay. Start flat on the first eligible native control tick and stop on the first flat closed cohort, independent of P&L. This is one compatibility result, not a one-day trading system backtest.',
                     'route':'Pinned strategy, startup, connector quantization and native Binance GTC API order payload were run offline. A simulated position-mode acknowledgement opens the strategy. The retained 1-ETH open limit was resting. The native profit-taking limit became marketable at receipt, so the exit uses the contemporaneous bid and taker fee. No carryover or pending exchange-model order.',
                     'fees':{'maker_rate':model.FEES['maker'],'taker_rate':model.FEES['taker'],
                             'basis':'Regular-user rate assumption from Binance. Per-fill fees stated in USDT. Gross already includes the observed top-of-book execution price. No additional price penalty is charged by the model.',
                             'reference':'https://www.binance.com/en-AU/support/faq/detail/360033544231'},
                     'drawdown':'The workbook uses one-trade closed-equity drawdown. The report additionally shows observed one-second net liquidation-side drawdown with an assumed taker fee.',
                     'limitations':'BBO/trade timestamps and capacity come from historical archives. Modeled orders and account state remain counterfactual. Queue priority, actual venue order acknowledgments, account fees, private margin permissions and wider fixture outcomes are unmeasured.'},
            'match':{**scope,'opened_at':utc(scope['open_us']),'closed_at':utc(scope['close_us']),
                     'source_orders':orders,'opposite_open_canceled':canceled,'fills':result['fills'],
                     'flat_state':result['state'],'tape_cursor':result['counts'],
                     'funding_events':result['funding_records'],'funding_postings':result['funding_cashflows'],
                     'marked_cash_and_liquidation_series':result['observed_marked']},
            'pinned_archive_inputs':{**archive_inputs,**witness.pop('data_files')},
            'venue_rules':prior['venue_precision_metadata'], 'independent_market_receipts':witness,
            'sha256':{name:sha(ROOT/name) for name in ('replay5996.py','verify5996.py','exact-action5996.json')}}
    write(ROOT/f'{SEAL}.json',report)
    write(ROOT/f'{SEAL}-workbook.json',{'coverage':coverage,'results':results,'source_report':f'{SEAL}.json'})
    print(f"Verified 13 official and raw-maker receipts, independent native close-side book, 1 ETH entry/exit, zero residual and funding. Gross {scope['gross']}; fees {scope['fees']}; net {scope['net']}; closed DD {scope['closed_fee_net_dd']} USDT.")


if __name__=='__main__':
    main()
