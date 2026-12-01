import gzip
import json
from collections import Counter, deque
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import file_digest
from urllib.parse import urlencode

import replay5991 as model


ROOT, OLDER = model.ROOT, model.OLDER
REPORT = 'nonpine-round80-hummingbot-avellaneda-5991-inventory'
EPOCH = datetime(1970,1,1,tzinfo=UTC)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def utc(microseconds):
    return (EPOCH+timedelta(microseconds=microseconds)).isoformat()


def micros(timestamp):
    delta=datetime.fromisoformat(timestamp)-EPOCH
    return (delta.days*86400+delta.seconds)*model.US+delta.microseconds


def reconcile(result, orders):
    fills=result['fills']
    ids={fill['trade_id'] for fill in fills}
    assert len(ids)==len(fills)==132
    source_prints={r[0]:r for r in model.source.official_trades(OLDER,'01') if r[0] in ids}
    assert set(source_prints)==ids
    entry_bnb_ids={fill['bnb_conversion_trade'][1] for fill in fills}
    bnb_prints={r[1]:r for r in model.bnb_archive() if r[1] in entry_bnb_ids}
    assert set(bnb_prints)==entry_bnb_ids
    used_per_order=Counter()
    eth_delta=cash=fees=bnb_cost=D(0)
    for fill in fills:
        side,trade_id=fill['direction'],fill['trade_id']
        qty,price=D(fill['qty']),D(fill['price'])
        opening=orders[fill['order']]
        source_id,ex,market_price,capacity,buyer_maker=source_prints[trade_id]
        assert source_id==trade_id and ex==fill['event_us'] and D(fill['printed_price'])==market_price
        assert capacity==D(fill['printed_qty']) and 0<qty<=capacity
        assert opening['ack_us']<ex<=fill['at_us']
        assert opening['wire']['side']==side and D(opening['wire']['price'])==price
        assert opening['event']=='admit' and opening['wire']['type']=='LIMIT_MAKER'
        assert buyer_maker==(side=='BUY')==(fill['taker_side']=='sell')
        assert market_price<price if side=='BUY' else market_price>price
        used_per_order[fill['order']]+=qty
        assert used_per_order[fill['order']]<=model.SIZE
        assert model.SIZE-used_per_order[fill['order']]==D(fill['order_remaining'])
        bnb_time,bnb_id,bnb_price,bnb_qty=bnb_prints[fill['bnb_conversion_trade'][1]]
        assert (bnb_time,bnb_id,bnb_price,bnb_qty)==tuple(D(x) for x in fill['bnb_conversion_trade'])
        assert 0<ex-bnb_time<180*model.US
        fee=qty*price*model.FEE_RATE
        assert fee==D(fill['fee_btc_equivalent']) and fee/bnb_price==D(fill['fee_bnb'])
        eth_delta+=qty if side=='BUY' else -qty
        cash+=(-qty if side=='BUY' else qty)*price
        fees+=fee
        bnb_cost+=fee/bnb_price
        assert eth_delta==D(fill['ETH_inventory_delta']) and cash==D(fill['BTC_cash_delta'])
        assert eth_delta!=0
    assert eth_delta==D(result['inventory_delta_eth'])==D('0.2253')
    assert cash==D(result['gross_cash_delta_btc']) and fees==D(result['fee_cost_btc'])
    assert abs(D(result['bnb_final'])+bnb_cost-model.STARTING_BNB)<D('1e-26')
    assert D(result['balances_initial']['ETH'])+eth_delta==D(result['balances_final']['ETH'])
    assert D(result['balances_initial']['BTC'])+cash==D(result['balances_final']['BTC'])
    return {'ETH_residual':eth_delta,'BTC_trade_cash':cash,'BTC_fee_equivalent':fees,
            'BNB_fee_units':bnb_cost,'spot_funding':D(0),'verified_native_trade_id_count':len(source_prints)}


def fifo(fills):
    open_lots=deque()
    realized=[]
    for fill in fills:
        amount=D(fill['qty'])
        price=D(fill['price'])
        side=fill['direction']
        while amount and open_lots and open_lots[0]['direction']!=side:
            available=open_lots[0]
            matched=min(amount,available['remaining'])
            original=D(available['price'])
            opening_buy=available['direction']=='BUY'
            gross=(price-original)*matched*(1 if opening_buy else -1)
            fees=(price+original)*matched*model.FEE_RATE
            realized.append({'opening_order':available['order'],'source_open_direction':available['direction'],
                             'open_trade_id':available['trade_id'],'open_price':original,'open_model_us':available['at_us'],
                             'closing_order':fill['order'],'close_trade_id':fill['trade_id'],'close_price':price,
                             'close_model_us':fill['at_us'],'ETH_matched':matched,'gross_BTC':gross,'fees_BTC':fees,'net_BTC':gross-fees})
            available['remaining']-=matched
            amount-=matched
            if not available['remaining']:
                open_lots.popleft()
        if amount:
            open_lots.append({**fill,'remaining':amount})
    assert open_lots and all(lot['direction']=='BUY' for lot in open_lots)
    assert sum(row['remaining'] for row in open_lots)==D('0.2253')
    first=realized[0]['opening_order']
    first_matched=[p for p in realized if p['opening_order']==first]
    assert first=='order-2' and sum(p['ETH_matched'] for p in first_matched)==model.SIZE
    assert len(first_matched)==4
    return first_matched, list(open_lots), realized


def raw_receipts(first_matched, fills, orders):
    early_ids={r['open_trade_id'] for r in first_matched}|{r['close_trade_id'] for r in first_matched}
    values={f['trade_id']:f for f in fills if f['trade_id'] in early_ids}
    chosen_orders={values[t]['order']:orders[values[t]['order']] for t in early_ids}
    streams=[{'channel':c,'symbols':['ethbtc']} for c in ('trade','bookTicker','depth')]
    raw_trades, raw_bbo, archives={}, {}, {}
    for offset in (899,900,901,902,959,960):
        path=ROOT/f'binance-ethbtc-native-{offset}.jsonl.gz'
        query=urlencode({'from':'2021-11-01','offset':offset,'filters':json.dumps(streams,separators=(',',':'))})
        archives[path.name]={'size_bytes':path.stat().st_size,'sha256':digest(path),
                             'url':f'https://api.tardis.dev/v1/data-feeds/binance?{query}' ,'required_header':'Accept-Encoding: gzip'}
        with gzip.open(path,'rt',encoding='ascii') as stream:
            for line in stream:
                if not line.strip():
                    continue
                stamp, json_wire=line.split(' ',1)
                package=json.loads(json_wire)
                message=package.get('data',package)
                assert message['s']=='ETHBTC'
                at=micros(stamp)
                if message.get('t') in values and message.get('e')=='trade':
                    fill=values[message['t']]
                    assert at==fill['at_us'] and message['T']*1000==fill['event_us']
                    assert message['m']==(fill['taker_side']=='sell')
                    assert D(message['p'])==D(fill['printed_price']) and D(message['q'])==D(fill['printed_qty'])
                    raw_trades[message['t']]={'collector_time':stamp,'frame':message}
                if 'b' in message and isinstance(message['b'],str) and isinstance(message.get('a'),str):
                    for ident,order in chosen_orders.items():
                        if 0<=order['ack_us']-at<5*model.US:
                            raw_bbo[ident]={'collector_time':stamp,'frame':message}
    assert set(raw_bbo)==set(chosen_orders) and set(raw_trades)==set(values)
    for ident,row in raw_bbo.items():
        price=D(chosen_orders[ident]['wire']['price'])
        is_buy=chosen_orders[ident]['wire']['side']=='BUY'
        assert price<D(row['frame']['a']) if is_buy else price>D(row['frame']['b'])
    return {'archives':archives,'frame_matches':raw_trades,'independent_best_book_at_selected_acks':raw_bbo,
            'selected_orders':chosen_orders}


def main():
    result=load(ROOT/'exact-action5991.json')
    assert result==load(ROOT/'exact-action5991-repeat.json')
    assert result['status']=='session ended before first closed cycle'
    assert result['source_order_type']=='LIMIT_MAKER' and not result['outstanding_orders']
    assert result['clock_ticks']['session']==3600
    assert model.END*model.US<result['end_us']<=model.NATIVE_CLEANUP_END*model.US
    orders={r['id']:r for r in result['order_events'] if r['event']!='cancel'}
    stats=Counter(r['event'] for r in result['order_events'])
    assert (stats['admit'],stats['maker_would_cross'],stats['cancel'])==(87,9,23)
    for row in orders.values():
        assert row['decision_us']<model.END*model.US and row['ack_us']-row['decision_us']==model.POST_ACK
        book=row['book']
        is_buy=row['wire']['side']=='BUY'
        price=D(row['wire']['price'])
        assert book['exchange']<=book['received']<=row['ack_us']
        would_take=price>=D(book['ask']) if is_buy else price<=D(book['bid'])
        assert would_take==(row['event']=='maker_would_cross')
    amounts=reconcile(result,orders)
    first,remaining,all_matches=fifo(result['fills'])
    raw=raw_receipts(first,result['fills'],orders)
    receipt=load(OLDER/model.source.REPORT)
    tail=[x for x in result['order_events'] if x['event']=='cancel' and x['ack_us']>model.END*model.US]
    assert len(tail)==1 and tail[0]['id']=='order-95'
    priced=result['final_book']
    scope_marks=[D(0)]+[D(y) for _,y in result['marks']]
    assert scope_marks[-1]==amounts['BTC_trade_cash']+amounts['ETH_residual']*D(priced['bid'])-amounts['BTC_fee_equivalent']
    peak=drawdown=D(0)
    for x in scope_marks:
        peak=max(peak,x)
        drawdown=max(drawdown,peak-x)
    first_metrics={field:sum(p[field] for p in first) for field in ('ETH_matched','gross_BTC','fees_BTC','net_BTC')}
    all_metrics={field:sum(p[field] for p in all_matches) for field in ('ETH_matched','gross_BTC','fees_BTC','net_BTC')}
    archive_inputs=receipt['markets_files']
    for file,url in [('ETHBTC-book5-2021-11-01.csv.gz','https://datasets.tardis.dev/v1/binance/book_snapshot_5/2021/11/01/ETHBTC.csv.gz'),
                     ('BNBBTC-trades-2021-11-01.zip','https://data.binance.vision/data/spot/daily/trades/BNBBTC/BNBBTC-trades-2021-11-01.zip')]:
        archive_inputs[file]={'url':url,'sha256':digest(ROOT/file)}
    marks={'gross_marked_trade_delta_BTC':amounts['BTC_trade_cash']+amounts['ETH_residual']*D(priced['bid']),
           'fee_net_marked_trade_delta_BTC':scope_marks[-1], 'max_marked_drawdown_delta_only_BTC':drawdown,
           'net_marks_basis':'Inventory delta only, priced at public BBO with modeled paid BTC-equivalent fees. Existing wallet holdings, BNB balance drift, and hypothetical liquidation fees excluded.'}
    coverage=[[5991,'Pending · exact source session replay, matched level and open ETH residual',
               'The declared ETHBTC replay matched all 132 model fills to Binance trade IDs and the first complete 0.1000 ETH FIFO level to native trade frames. Native timeout canceled the last order, but the portfolio never returned to its opening quantity and held +0.2253 ETH at the end. No closed-account strategy score.']]
    report={'coverage':coverage,'results':[],'source_commit':receipt['pinned_commit'],
            'upstream_sources':receipt['source_files'],'published_fixture':receipt['authored_fixture'],
            'public_original_day_state':receipt['original_day_observations'],
            'original_width_same_day':receipt['public_price_envelope_check'],
            'additional_source_files':{k:result['connector_files'][k] for k in ('trade_common.py','exchange_base.pyx','binance_exchange.py')},
            'settings':{'test_start':utc(model.START*model.US),'test_end':utc(model.END*model.US),'warmup_seconds':600,
                        'admit_and_cancel_latency_us':model.POST_ACK,'source_parameters':result['parameter_choices'],
                        'levels':'SingleOrderLevelModel emits one quote each side','hanging_orders':'IgnoreHangingOrdersModel',
                        'original_controls_kept':'Risk factor 1.11, 60 s refresh/delay, price optimization with observed depth, 200 rolling indicator samples, one-hour interpretation.',
                        'starting_balances':result['balances_initial'],'fee_wallet_BNB':result['bnb_initial'],
                        'fee_rate':result['fee_rate'],'fee_model':'Regular-user 0.1% baseline, BNB deduction 25% discount, latest prior official BNBBTC trade for valuation. Fee units are modeled amounts. Private exchange fee and exact rounding were unavailable.',
                        'fee_source':'https://www.binance.com/en-AU/support/faq/detail/115000583311'},
            'replay_evidence':{'counts':stats,'selected_result':result['status'],'native_post_session_cancellations':tail,
                               'last_control_receipt_boundary_utc':utc(result['end_us']),'outstanding_orders':result['outstanding_orders'],
                               'end_balances':result['balances_final'],'BNB_end_balance':result['bnb_final'],'amounts':amounts,
                               'depth_volume_queries':result['depth_queries'],'marks':marks,'final_causal_book':priced},
            'first_isolated_FIFO_matched_level':{'scope':'One fully paired ETH tranche inside a larger non-flat wallet. This is a fill-accounting diagnostic.',
                                                'matched_at_utc':utc(first[-1]['close_model_us']),'amounts':first_metrics,'fills':first,
                                                'raw_independent_receipts':raw},
            'whole_window_FIFO_only':{'scope':'Allocations, not independent trade samples. Unmatched ETH remains exposed.',
                                      'matched_amounts':all_metrics,'matched_fragments':len(all_matches),'open_lots':remaining},
            'archive_inputs':archive_inputs, 'venue_rules':result['minimum_venue_rules'],
            'limits':['Exact projected strategy branches, public market chronologies and exchange order payloads are reproduced. Actual venue acknowledgment, counterfactual placement in the queue, reported 2021 fee tier, and author deployment remain unavailable.',
                      'A spot cancellation does not liquidate holdings. The residual cannot be counted as a verified closed system trade.',
                      'Exact November 18 order book and author timezone are still unavailable. Broader results from any authored deployment remain unmeasured.'],
            'lightweight_artifacts':{file:digest(ROOT/file) for file in ('replay5991.py','verify5991.py','exact-action5991.json')}}
    for name,value in [(REPORT,report),(REPORT+'-workbook',{'coverage':coverage,'results':[],'source_report':REPORT+'.json'})]:
        (ROOT/f'{name}.json').write_text(json.dumps(value,indent=2,default=str,ensure_ascii=True)+'\n',encoding='utf-8')
    print('Replay and archive verification passed',amounts,marks)
    print('Matched first 0.1 ETH printed cycle (diagnostic only):',first_metrics)


if __name__=='__main__':
    main()
