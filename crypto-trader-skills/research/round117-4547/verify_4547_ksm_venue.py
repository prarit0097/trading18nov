"""Model the KSM handoff using receipt-clock source inputs and venue-clock fills."""
from argparse import ArgumentParser
from bisect import bisect_left
from decimal import Decimal as D
from functools import lru_cache
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import sys

AXS_REPORT='6edcfdd1f828ba4c85d729ea6efe7e52bc65916774b86d60d9c6f9b9d8ab8a23'
AXS_SCRIPT='c8698117c6f7ad3f607e37d9911cdb89aa7ebf5c84dc0c7d51f178b7e162f044'
KSM_DEPTH='341c68e5069246ea056fcef185468a847d1e9e780124363fb3b2caa073b4e057'
KSM_CUTS='5d89eff312755bb822d78e784a93f6091ba64211a58082c3b75b9cb8330fadec'
DAY=1654041600000
ENTRY_ARRIVAL=1654090215080


def rules_for_ksm(scratch,replay,checked):
    rules=replay.issuer_rules(scratch)
    raw_dir=scratch/'round114/sushi4547-issuer'
    subset=[]
    for stamp,digest in (('20220318130953','daf896e7a75b375e88d7b9abe5ace6d2bd9c8ea58df59442e30074e761a9a1a5'),
                         ('20220908123350','dd768217d89740e2fdf7a5a5617a2532e051d7ce5917706784f800e962c5fbe7')):
        raw=checked(raw_dir/(stamp+'.body'),digest)
        response=json.loads(decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
        market=next(m for m in response['symbols'] if m['symbol']=='KSMUSDT')
        assert market['status']=='TRADING' and market['contractType']=='PERPETUAL'
        f={row['filterType']:row for row in market['filters']}
        lot=f['MARKET_LOT_SIZE']
        subset.append((tuple(D(x) for x in (lot['minQty'],lot['maxQty'],lot['stepSize'],
                                     f['PRICE_FILTER']['tickSize'],f['MIN_NOTIONAL']['notional'])),D(market['marketTakeBound'])))
    assert subset[0]==subset[1]
    rules['KSMUSDT']=subset[0]
    return rules


def build_tapes(scratch,replay,late):
    ksm_folder=scratch/'round117/ksm4547'
    upper=late.open_manifest(ksm_folder,'ksm-depth-manifest.json',KSM_DEPTH)
    ax_path=scratch/'round116/axs-late-depth'
    axs=replay.MarketTape('AXSUSDT')
    quote_path=ksm_folder/'ksm-quote-manifest.json'
    quote_hash=sha256(quote_path.read_bytes()).hexdigest()
    quote_sources=late.open_manifest(ksm_folder,quote_path.name,quote_hash)

    class NativeTape(replay.MarketTape):
        def __init__(self):
            super().__init__('KSMUSDT')
            self.cursor=None
            self.arrival_proof=None

        @lru_cache(maxsize=None)
        def book(self, now, clock):
            assert clock=='collector'
            if self.cursor is None or self.cursor.last_cut>now:
                parser=SimpleNamespace(capture_rows=lambda raw,_:replay.capture_rows(raw,'KSMUSDT'))
                self.cursor=late.StreamBook(parser,upper,clock)
            return self.cursor.advance(now)

        def arrival_depth(self, arrival):
            asks,bids,book=self.book(arrival,'collector')
            local={**book,'top_asks':sorted(asks.items())[:3]}
            asks,bids=asks.copy(),bids.copy()
            packet_applied=[]
            sequence=book['depth_last_update_id']
            descriptor=next((f,r) for f,r in upper if r['offset_min']<=810<r['offset_min']+r['span_min'])
            for when,channel,data in replay.capture_rows(late.from_receipt(*descriptor),'KSMUSDT'):
                if channel!='depth@0ms' or when<=arrival*10000 or data['T']>arrival:
                    continue
                if data['u']<=sequence:
                    continue
                assert data['pu']==sequence
                for levels,side in ((asks,'a'),(bids,'b')):
                    for raw_price,raw_quantity in data[side]:
                        price,quantity=D(raw_price),D(raw_quantity)
                        if quantity:
                            levels[price]=quantity
                        else:
                            levels.pop(price,None)
                sequence=data['u']
                packet_applied.append({'received_100ns':when,'exchange_ms':data['T'],
                                       'first_update_id':data['U'],'final_update_id':data['u'],'previous_update_id':data['pu']})
            assert len(packet_applied)==1 and sequence==1564291808360
            return local,{'depth_last_update_id':sequence,'top_asks':sorted(asks.items())[:3],'linked_delayed_packets':packet_applied}

        def execution(self, arrival, quantity, buy):
            rows=self.observations(self.quotes,arrival,'u')
            p,q=('a','A') if buy else ('b','B')
            evidence=[{'clock':clock,'update_id':data['u'],'price':D(data[p]),'quantity':D(data[q]),
                       'received_100ns':when,'exchange_ms':data['T']} for clock,(when,data) in zip(('collector','venue'),rows)]
            venue=evidence[1]
            books=[]
            if arrival==ENTRY_ARRIVAL:
                assert buy and quantity==D('5.7')
                local,exchange=self.arrival_depth(arrival)
                assert local['top_asks'][0]==(D('85.66'),D('1.5'))
                assert exchange['top_asks'][0]==(venue['price'],venue['quantity'])==(D('85.76'),D('7.4'))
                assert evidence[0]['price']==D('85.69') and evidence[0]['quantity']==D('4.5')
                self.arrival_proof={'arrival_ms':arrival,'quantity':quantity,'book_ticker_observations':evidence,
                                    'collector_depth':local,'venue_depth':exchange}
                books=[local,exchange]
            if venue['quantity']<quantity:
                raise replay.TapeGap(f'KSM venue BBO at {arrival} supplies only {venue["quantity"]} of {quantity}; independent depth walk needed')
            return [[venue['price'],quantity]],evidence,books

    ksm=NativeTape()
    for tape,descriptors in ((ksm,quote_sources),(axs,late.open_manifest(ax_path,'axs-late-quotes-manifest.json',late.LATE_QUOTE,minimum=810))):
        for folder,row in descriptors:
            tape.quote_minutes.add(row['offset_min'])
            tape.add(replay.capture_rows(late.from_receipt(folder,row),tape.symbol,False))
        tape.sort()
    assert axs.quote_minutes=={810} and {810,825,840,876,900}<=ksm.quote_minutes
    return {'AXS_USDT':axs,'KSM_USDT':ksm},quote_hash


def simulate(scratch, replay, exact, selector, late, source_folder, archive, code, defaults, ranks, previous, tapes):
    trace=previous['stateful_selections'][-1]
    held=previous['order_ledger'][-2]
    assert held['symbol']=='AXS_USDT' and D(held['position_after'])==11
    modules,_,state,_=exact.runtime(code,defaults)
    callbacks=modules[4548]
    callbacks['FLAGE']=1
    state.update(defaults,initPrice=trace['init_price_before'],initSide=1,num=held['amount_places'],num2=held['price_places'],
                 oldClose=trace['old_reference'][0],oldBfOpen=trace['old_reference'][1],isUpdate=1,totalRevenue=0)
    starting={'sushi_orders':[None,None,{'sushi_after':held['position_after'],'price':held['basis_after'],
                                          'wallet_after':held['cash_after']}]}
    exchange=replay.ReplayMarket(tapes,rules_for_ksm(scratch,replay,late.checked),state,starting,900,'collector')
    exchange.symbol='AXS_USDT'
    for module in modules.values():
        module.update(exchange=exchange,exchanges=[exchange,exchange],LogProfit=lambda *_:None)

    issuer=scratch/'round116/ghost-issuer/KSMUSDT'
    prints,print_hash,_=late.signed_archive(issuer,'trades')
    marks,mark_hash,_=late.signed_archive(issuer,'mark')
    rates,funding_hash,_=late.signed_archive(issuer,'funding')
    assert not any(1654090200000<=int(row[0])<=1654095615080 for row in rates)
    trades=[(int(r[5]),D(r[1])) for r in prints]
    trade_times=[t for t,_ in trades]
    assert trade_times==sorted(trade_times)
    bar_file='KSMUSDT-15m-2022-06.zip'
    bars=list(exact.csv_rows(source_folder,bar_file,archive[bar_file]['sha256']))
    stop_history=[]
    stop_from=None
    boundary=None
    gap=None
    for pick in ranks[54:61]:
        before_scan=pick['bar_open_ms']+900_000
        try:
            if stop_from is not None and exchange.quantity and callbacks['FLAGE']==0:
                is_long=exchange.quantity>0
                stop_price=exchange.basis*(D('1.03') if is_long else D('0.97'))
                eligible=lambda value:value>=stop_price if is_long else value<=stop_price
                nearby=[r for r in bars if int(r[0])<before_scan and int(r[6])+1>stop_from]
                outer=(max(D(r[2]) for r in nearby) if is_long else min(D(r[3]) for r in nearby))
                if not eligible(outer):
                    exchange.max_ticker=outer
                    order_count=len(exchange.orders)
                    callbacks['StopSurplusService']()
                    assert len(exchange.orders)==order_count
                    exchange.max_ticker=None
                    stop_history.append({'from_ms':stop_from,'until_ms':before_scan,'threshold':stop_price,'signed_bar_extreme':outer})
                else:
                    tick=defaults['tickInterval']
                    first_event=bisect_left(trade_times,stop_from-60_000)
                    last_event=bisect_left(trade_times,before_scan+60_000)
                    candidate=[stamp for stamp,price in trades[first_event:last_event] if eligible(price)]
                    minutes=sorted({(t-DAY)//60_000 for t in candidate})
                    for minute in minutes:
                        start=DAY+60_000*minute
                        first=next(event for event in candidate if start<=event<start+60_000)
                        timer=stop_from+max(0,(first-stop_from+tick-1)//tick)*tick
                        if minute not in tapes['KSM_USDT'].quote_minutes and timer<before_scan:
                            raise replay.TapeGap(f'KSM native trade+quotes needed for source stop candidate minute {minute}')
                        while timer<min(before_scan,start+60_000):
                            exchange.now=timer
                            order_count=len(exchange.orders)
                            callbacks['StopSurplusService']()
                            stop_history.append({'poll_ms':timer,'threshold':stop_price,'ticker':exchange.tickers[-1],
                                                 'triggered':len(exchange.orders)>order_count})
                            if callbacks['FLAGE']==1:
                                break
                            timer+=tick
                        if callbacks['FLAGE']==1:
                            break
            exchange.now=before_scan+replay.SCAN
            state.update(isUpdate=1,symbolRecord=selector.run(pick,modules,state,exact,source_folder,archive))
            callbacks['FirstSignalService']()
            stop_from=exchange.now
        except replay.ReachedBoundary:
            boundary=exchange.pending
            break
        except replay.TapeGap as failure:
            gap=str(failure)
            break

    assert exchange.orders[0]['cash_after']==D(previous['terminal_cash_usdt'])
    for order in exchange.orders[1:]:
        row=next(r for r in marks if int(r[0])<=order['arrival_ms']<=int(r[6]))
        mark_bound=max(abs(px/D(row[i])-1) for px,_ in order['fills'] for i in (2,3))
        assert mark_bound<order['conservative_market_take_bound']
        order['max_displacement_vs_signed_minute_mark']=mark_bound
    for tick in exchange.tickers:
        if tick['symbol']!='KSM_USDT':
            continue
        row=next(r for r in prints if int(r[3])<=tick['trade_id']<=int(r[4]))
        assert D(row[1])==tick['price'] and abs(int(row[5])-tick['exchange_ms'])<=100
    return {'boundary':boundary,'gap':gap,'terminal_cash_usdt':exchange.cash,'terminal_position':exchange.quantity,
            'orders':exchange.orders,'ticker_observations':exchange.tickers,'depth_sizing':exchange.sizings,
            'selector_trace':selector.trace,'stop_witnesses':stop_history,'entry_proof':tapes['KSM_USDT'].arrival_proof,
            'signed_issuer_inputs':{'mark':mark_hash,'trade':print_hash,'funding':funding_hash,'intra_segment_funding_usdt':0}}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--research-root',type=Path,required=True)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    scratch=args.research_root
    pre=scratch/'round117/ghost-replay'
    script=(pre/'verify_4547_late_axs.py').read_bytes()
    assert sha256(script).hexdigest()==AXS_SCRIPT
    sys.path[:0]=[str(pre),str(scratch/'round116/ghost-replay'),str(scratch/'round115/ghost-session'),
                  str(args.repo/'research/round75-ghost4547')]
    import verify_4547_late_axs as late
    import verify_4547_next_segment as replay
    import verify_ghost4547 as exact
    from audit_4547_held_side import StatefulSelector
    previous=json.loads(late.checked(pre/'round117-4547-axs-through-810.json',AXS_REPORT))['collector_replay']
    ksm_validation=scratch/'round117/ksm4547/ksm-native-13h30-through-15h00.json'
    late.checked(ksm_validation,KSM_CUTS)
    ranks=json.loads(late.checked(scratch/'round112/ghost4547/june1-exact-selector.json',replay.RANKS))
    base=scratch/'round75/ghost4547/reproducibility'
    archive=json.loads(late.checked(base/'binance-archive-manifest.json',exact.ARCHIVE_SHA))
    code,defaults=exact.validate_source(base)
    tapes,quote_hash=build_tapes(scratch,replay,late)
    report=simulate(scratch,replay,exact,StatefulSelector(),late,base,archive,code,defaults,ranks,previous,tapes)
    proof=report['entry_proof']
    assert proof and report['orders'][1]['direction']=='buy'
    result={'strategy_id':4547,'reason':'Separate exchange-time execution scenario at the unchanged 40ms route.',
            'strict_common_clock_boundary':{'after':'13:30 AXS close','cash_usdt':previous['terminal_cash_usdt'],
              'position':0,'blocked':'KSM native BBO and depth differ between local-capture and venue clocks at the next entry.'},
            'input_sha256':{'previous_axs_replay':AXS_REPORT,'ksm_depth':KSM_DEPTH,'ksm_quote':quote_hash,'initial_ksm_chain_receipt':KSM_CUTS},
            'modeled_venue_branch':report}
    raw=(json.dumps(result,default=str,ensure_ascii=False,indent=2)+'\n').encode()
    path=Path(__file__).with_name('round117-4547-ksm-venue-state.json')
    path.write_bytes(raw)
    print(path.name,sha256(raw).hexdigest(),report['boundary'],report['gap'],report['terminal_cash_usdt'])
    for order in report['orders']:
        print(order['symbol'],order['direction'],order['quantity'],order['vwap'],order['cash_after'])


if __name__=='__main__':
    main()
