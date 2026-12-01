import ast
import asyncio
import csv
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import file_digest
from types import SimpleNamespace as NS

import replay5981 as replay


ROOT, BASE, PRIOR, base = replay.ROOT, replay.BASE, replay.PRIOR, replay.base
SOURCE_NAME='nonpine-round80-hummingbot-multi-grid-5981-spot'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path,value):
    path.write_text(json.dumps(value,indent=2,default=str,ensure_ascii=True)+'\n',encoding='utf8')


def printed_capacity(fills):
    groups=defaultdict(list)
    for fill in fills.values():
        evidence=fill['fill_evidence']
        assert fill['type']=='LIMIT_MAKER' and evidence['method'].startswith('single strict-through')
        assert fill['fill_us']==evidence['local_receipt_us']
        assert fill['ack_us']<evidence['exchange_us']<=fill['fill_us']
        assert fill['ack_us']-fill['submitted_us']==replay.ACK_US
        book=fill['admission']
        assert 0<=fill['ack_us']-book['book_receipt_us']<2*base.US
        assert D(fill['execution_price'])==D(fill['price'])
        assert (evidence['aggressor_side']=='SELL')==(fill['side']=='BUY')
        if fill['side']=='BUY':
            assert D(evidence['price'])<D(fill['price'])<D(book['ask'])
        else:
            assert D(evidence['price'])>D(fill['price'])>D(book['bid'])
        groups[evidence['tardis_trade_id']].append(fill)
    for uses in groups.values():
        chosen=uses[0]['fill_evidence']
        quantity=D(chosen['original_raw_print_base'])
        assert sum(D(use['qty']) for use in uses)<=quantity
        actual_owners=set()
        for use in sorted(uses,key=lambda row:int(row['id'].rsplit('-',1)[1])):
            receipt=use['fill_evidence']
            assert use['owner'] not in actual_owners
            actual_owners.add(use['owner'])
            assert (receipt['price'],receipt['exchange_us'],receipt['original_raw_print_base'])==(
                chosen['price'],chosen['exchange_us'],chosen['original_raw_print_base'])
            assert D(receipt['available_base_before_this_fill'])==quantity
            quantity-=D(use['qty'])
    assert Counter(len(uses) for uses in groups.values())=={1:10,2:29}
    return groups


def aggregate_receipts(groups):
    ids=iter(sorted(groups))
    current=next(ids,None)
    out={}
    aggregate_base_used=Counter()
    name='ETHUSDT-aggTrades-2026-03-01.zip'
    with base.verified_zip(BASE,name) as archive, archive.open(archive.namelist()[0]) as raw:
        for row in csv.reader(io.TextIOWrapper(raw,encoding='utf8')):
            agg,price,quality,start,end,time,buyer_maker,_=row
            low,high,time=int(start),int(end),int(time)
            while current is not None and current<=high:
                assert low<=current
                fills=groups[current]
                witness=fills[0]['fill_evidence']
                assert D(price)==D(witness['price']) and D(quality)>=D(witness['original_raw_print_base'])
                assert (buyer_maker.lower()=='true')==(witness['aggressor_side']=='SELL')
                assert abs(time-witness['exchange_us'])<=(0 if low==high else 100_000)
                used=sum(D(f['qty']) for f in fills)
                aggregate_base_used[agg]+=used
                assert aggregate_base_used[agg]<=D(quality)
                out[current]={'aggregate_id':int(agg),'first_trade_id':low,'last_trade_id':high,'transaction_us':time,
                             'price':price,'original_aggregate_quantity':quality,'buyer_is_maker':buyer_maker.lower()=='true',
                             'shared_two_grid_base_used':used,'consuming_orders':[f['id'] for f in fills]}
                current=next(ids,None)
            if current is None:
                break
    assert set(out)==set(groups)
    return out


async def native_connector_examples(fills):
    ns=base.runtime(BASE)
    pin='binance_spot_connector.py'
    source=base.load(BASE/pin,base.SOURCES[pin][1])
    methods=base.item(ast.parse(source).body,'BinanceExchange').body
    base.bind([base.item(methods,k) for k in ('_place_order','binance_order_type')],pin,ns)
    ns['BinanceExchange']=NS(binance_order_type=ns['binance_order_type'].__func__)
    ns['CONSTANTS']=NS(SIDE_BUY='BUY',SIDE_SELL='SELL',ORDER_PATH_URL='/api/v3/order',TIME_IN_FORCE_GTC='GTC')

    async def spot_symbol(trading_pair):
        assert trading_pair=='ETH-USDT'
        return 'ETHUSDT'

    samples=[]
    for side in ('BUY','SELL'):
        fill=next(r for r in fills.values() if r['side']==side)

        async def record(**request):
            assert request['is_auth_required']
            samples.append({'path':request['path_url'],'data':request['data'],'model_ack_us':fill['ack_us']})
            return {'orderId':len(samples),'transactTime':fill['ack_us']//1000}

        mocked=NS(_api_post=record,exchange_symbol_associated_to_pair=spot_symbol)
        await ns['_place_order'](mocked,fill['id'],'ETH-USDT',D(fill['qty']),ns['TradeType'][side],
                                 ns['OrderType'].LIMIT_MAKER,D(fill['price']))
        assert samples[-1]['data']['type']=='LIMIT_MAKER'
        assert 'timeInForce' not in samples[-1]['data'] and 'positionSide' not in samples[-1]['data']
    return samples


def audit_roundtrips(raw,trades,fills):
    entry_ids,close_ids,exact=[],[],[]
    for t in trades:
        entry,exit=map(fills.get,(t['entry_id'],t['exit_id']))
        assert entry['owner']==exit['owner']==t['level'].split(':')[0]
        assert entry['level']==exit['level']==t['level']
        assert (entry['action'],exit['action'])==('OPEN','CLOSE')
        assert entry['side']=='BUY' and exit['side']=='SELL'
        assert t['entry_us']==entry['fill_us']<exit['submitted_us']<t['exit_us']==exit['fill_us']
        qty=D(t['amount_eth'])
        assert qty==D(entry['qty'])==D(exit['qty'])
        a,b=D(t['entry_price']),D(t['exit_price'])
        assert a==D(entry['execution_price']) and b==D(exit['execution_price'])
        gross=qty*(b-a)
        fee=qty*(a+b)*base.FEE
        assert fee==D(t['fees_usdt'])==D(entry['fee_usdt'])+D(exit['fee_usdt'])
        assert gross==D(t['gross_usdt']) and gross-fee==D(t['net_usdt'])
        entry_ids.append(entry['id'])
        close_ids.append(exit['id'])
        exact.append((gross,fee,gross-fee))
    assert len(entry_ids)==len(close_ids)==34 and len(set(entry_ids+close_ids))==68
    g,f,n=map(sum,zip(*exact))
    assert (g,f,n)==(D('0.562590'),D('0.838235034'),D('-0.275645034'))
    assert g==D(raw['gross_closed']) and n==D(raw['net_closed'])
    fees_eth=sum(D(fills[i]['qty'])*base.FEE for i in entry_ids)
    assert D(raw['account_eth_final'])+fees_eth==D(raw['account_fee_eth_start'])
    assert D(raw['account_quote_final'])==base.CAPITAL+g-sum(D(fills[i]['fee_usdt']) for i in close_ids)
    assert D(raw['remaining_quantity'])==0 and raw['remaining_orders']==0
    gseq,fseq,nseq=map(list,zip(*exact))
    return {'gross':g,'fees':f,'net':n,'closed_gross_dd':base.maxdraw(gseq),'closed_net_dd':base.maxdraw(nseq),
            'gross_wins':sum(x>0 for x in gseq),'fee_net_wins':sum(x>0 for x in nseq),'fee_asset_units_eth':fees_eth}


async def main():
    path=ROOT/'multi-actions5981.json'
    repeat=ROOT/'multi-actions5981-repeat.json'
    assert path.read_bytes()==repeat.read_bytes()
    raw=load(path)
    prior=load(PRIOR/replay.prior.REPORT)
    settings=raw['configured_controller']
    assert [g['grid_id'] for g in settings['grids']]==list(replay.RUNNERS)
    assert all(g['enabled'] and D(g['amount_quote_pct'])==D('.5') for g in settings['grids'])
    assert [g['total_amount_quote'] for g in raw['source_executor_configs']]==['500.0','500.0']
    assert set(raw['workers'])==set(replay.RUNNERS)
    assert all(w['close_type']=='TAKE_PROFIT' and w['status']=='TERMINATED' for w in raw['workers'].values())
    assert raw['maximum_open_entries']==4 and max(raw['max_open_per_grid'].values())==2
    orders={o['id']:o for o in raw['orders']}
    assert len(orders)==74 and set(o['state'] for o in orders.values())=={'filled','cancelled','failed'}
    fills={i:o for i,o in orders.items() if o['state']=='filled'}
    trades=raw['matched_trades']
    assert len(fills)==68 and len(trades)==34
    groups=printed_capacity(fills)
    exchange_packets=aggregate_receipts(groups)
    pnl=audit_roundtrips(raw,trades,fills)
    spot_orders=await native_connector_examples(fills)
    assert sum(D(w['realized_usdt']) for w in raw['workers'].values())==pnl['net']
    assert sum(D(w['realized_fees_usdt']) for w in raw['workers'].values())==pnl['fees']
    reserve_value=D(raw['account_fee_eth_start'])*D(raw['causal_first_reference'])
    capital=base.CAPITAL+reserve_value
    coverage=[[5981,'Tested · two shared-balance ETH spot grid lifecycles',
               'The pinned multi-grid controller ran two $500 source grid executors on the same dated Binance ETH spot tape and reconciled 34 fully closed levels. Model fills share print capacity, both executors terminate, and no grid inventory remains. The original Derive deployment and funding remain unscored.']]
    result=[{'id':5981,'group':'Hummingbot V2 Multi Grid Strike / two Binance spot grids','market':'Binance ETH-USDT spot',
             'quote_currency':'USDT','period':'2026-03-01 00:01:00–01:50:55 UTC','exit':'Matched maker closes and native upper-grid barriers on both executors.',
             'interval':'1m causal initial anchor, 1s native executor cadence, 250ms modeled acknowledgment','trades':34,'unsettled':0,
             'gross_wins':pnl['gross_wins'],'fee_wins':pnl['fee_net_wins'],'net_wins':pnl['fee_net_wins'],
             'gross':float(pnl['gross']),'fees':float(pnl['fees']),'after_fees':float(pnl['net']),'net':float(pnl['net']),
             'execution':0,'funding':0,'gross_dd':float(pnl['closed_gross_dd']),'fee_dd':float(pnl['closed_net_dd']),
             'net_dd':float(pnl['closed_net_dd']),'net_dd_pct':float(pnl['closed_net_dd']/capital),
             'realized_gross':float(pnl['gross']),'realized_after_fees':float(pnl['net']),'realized_net':float(pnl['net'])}]
    resources={name:{'url':url,'sha256':expected} for name,(url,expected) in base.MARKET_FILES.items()}
    report={'schema':'nonpine-verified-native-evidence-v1','coverage':coverage,'results':result,'source_commit':replay.prior.REV,
            'source_files':{**prior['source_files'],**base.SOURCES},
            'original_derivative_evidence':{'settings':prior['source_replay']['eth_public_parameters'],
                'issue':'https://github.com/hummingbot/hummingbot/issues/7845','numeric_venue_mismatch':
                    'The source issues 2697 USDC allocation from declared 300 USDC, rejects HEDGE under the pinned Derive connector, and cannot apply requested 5x per-symbol leverage. Original 2025 BBO and settled funding unavailable in the examined public files.',
                'public_prints_and_funding':prior['market_evidence'],'status':'Unscored original Derive deployment'},
            'alternate_scope':{'source_settings':settings,'exact_grid_executor_settings':raw['source_executor_configs'],
                               'date_selection':'Carry over the same preselected March 1 market date from Round 69 for implementation compatibility. Exact published single-grid ETH CLI range and settings are duplicated under unique IDs with 50% allocations to measure shared capacity and independent lifecycle routing.',
                               'starting_USDT':base.CAPITAL,'starting_fee_reserve_ETH':base.RESERVE,'starting_reserve_USDT':reserve_value,
                               'initial_reference':raw['causal_first_reference'],'reference_explanation':'First complete official one-minute candle is used only at 00:01 UTC.',
                               'order_and_cancel_model':'250ms simulated acknowledgements. Shared single tape, same trade capacity debited globally in price-time order. Strict-through signed print atomic capacity required. No maker-to-taker fallback happened.',
                               'position_mode_and_leverage':'The configured enum and leverage come from the upstream single-grid example. They are inert on the exact connector’s spot execution branch. Both active grids use a cash ledger, with no borrowing or derivative settlement.',
                               'replay_portfolio_peak_committed_quote_per_grid':raw['peak_allocated_margin_usdt'],
                               'fee_assumption':'Regular spot fee 0.10% per leg. Fee charged in base on a buy and quote on a sell. The opening-received-asset fee is valued in USDT at the corresponding maker price.',
                               'fee_reference':'https://www.binance.com/en-NZ/support/faq/detail/e85d6e703b874674840122196b89780a',
                               'limits':'Two same-direction cloned geometries were intentionally used to test exact shared routing and allocation. Their results are dependent and are a single-sample lifecycle demonstration. The old public venue precision capture is dated separately, and private queue, account settings and actual placement latency are unmeasured.'},
            'native_control_and_settlement':{'workers':raw['workers'],'terminated_utc':raw['terminal_utc'],'witness_spot_wire_requests':spot_orders,
                    'base_inventory_remaining':raw['remaining_quantity'],'unresolved_orders':raw['remaining_orders'],
                    'cash_end_USDT':raw['account_quote_final'],'fee_reserve_end_ETH':raw['account_eth_final'],'fee_reserve_used_ETH':raw['fee_eth_consumed'],
                    'venue_event_counts':raw['event_counts'],'peak_live_open_orders_both_grids':raw['maximum_open_entries'],
                    'spot_funding_USDT':D(0),'observed_liquidation_side_net_drawdown_USDT':raw['observed_net_mark_dd'],
                    'pnl':pnl,'matched_roundtrip_rows':trades,'all_order_receipts':raw['orders'],'binance_official_aggregate_crosscheck':exchange_packets},
            'public_market_files':resources,
            'sha256':{name:digest(ROOT/name) for name in ('replay5981.py','verify5981.py','multi-actions5981.json')}}
    save(ROOT/(SOURCE_NAME+'.json'),report)
    save(ROOT/(SOURCE_NAME+'-workbook.json'),{'coverage':coverage,'results':result,'source_report':SOURCE_NAME+'.json'})
    print('Verified 68 modeled fills against 39 unique native trade IDs, with print capacity debited across both grids.')
    print('Both grid executors terminated, positions and orders zero. Scope accounting',pnl)


if __name__=='__main__':
    asyncio.run(main())
