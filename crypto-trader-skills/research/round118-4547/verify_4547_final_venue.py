"""Finish the #4547 UTC session using declared venue-time execution and original source."""
from argparse import ArgumentParser
from bisect import bisect_left
from decimal import Decimal as D
from functools import lru_cache
from gzip import decompress
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path
from types import SimpleNamespace
import sys

KSM_REPORT='d7dab3e9f2de7bb412391790e3f6566125f2e39241af50f666c2cee80aa8c7cb'
LATE_SCRIPT='c8698117c6f7ad3f607e37d9911cdb89aa7ebf5c84dc0c7d51f178b7e162f044'
DAY=1654041600000
END=DAY+86_400_000
BASE_RECEIPTS={
    'ENSUSDT':('ens4547','ens','393b6749698711b516baa4227a09f47bc1ecef691a193da4f0aaee476aa0e0f7',
               'de7f29d6ae41df6e04bea2a55f424f009d65bf4e99e8f96437fad3f34c3f58b8'),
    'PEOPLEUSDT':('people4547','people','231422bf67ba538575102e4873d73b54794a770863502a743136a12bdda62762',
                  '4d7b973835f91bc791a84c75366010faf28ee261c5e2bcc54e3d0b1e72744c1a'),
    'AXSUSDT':('axs-final','axs-final','e537bde24461f008b840329f8c6f4dfdbef8a8c293250c4ae6b7013db8e2c345',
               '33ed1cafc3619bd2c8cda69ff4914e628f6cebd32d0f839ca92cf6fb13694eda'),
}


def market_rules(scratch, late):
    folder=scratch/'round114/sushi4547-issuer'
    rules={}
    for stamp,digest in (('20220318130953','daf896e7a75b375e88d7b9abe5ace6d2bd9c8ea58df59442e30074e761a9a1a5'),
                         ('20220908123350','dd768217d89740e2fdf7a5a5617a2532e051d7ce5917706784f800e962c5fbe7')):
        raw=late.checked(folder/(stamp+'.body'),digest)
        body=json.loads(decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
        for symbol in (*BASE_RECEIPTS,'KSMUSDT'):
            market=next(m for m in body['symbols'] if m['symbol']==symbol)
            assert market['status']=='TRADING' and market['contractType']=='PERPETUAL'
            f={row['filterType']:row for row in market['filters']}
            lot=f['MARKET_LOT_SIZE']
            values=tuple(D(x) for x in (lot['minQty'],lot['maxQty'],lot['stepSize'],
                         f['PRICE_FILTER']['tickSize'],f['MIN_NOTIONAL']['notional']))
            bound=D(market['marketTakeBound'])
            if symbol in rules:
                assert rules[symbol][0]==values
                bound=min(bound,rules[symbol][1])
            rules[symbol]=(values,bound)
    return rules


def build_tapes(scratch,replay,late):
    receipts={}
    source=getsource(late.StreamBook)
    assert source.count("if event['u']>self.seq]")==1
    # A buffered packet ending exactly at the snapshot sequence bridges it.
    scope={'SEED_RECEIVED':late.SEED_RECEIVED,'D':D,'from_receipt':late.from_receipt}
    exec(compile(source.replace("if event['u']>self.seq]","if event['u']>=self.seq]"),
                 'inclusive-native-depth-cursor','exec'),scope)
    stream_book=scope['StreamBook']

    def manifest(folder,name,digest=None):
        digest=digest or sha256((folder/name).read_bytes()).hexdigest()
        receipts[name]=digest
        return late.open_manifest(folder,name,digest)

    class VenueTape(replay.MarketTape):
        def __init__(self,symbol,depth,quotes):
            super().__init__(symbol)
            self.descriptors=depth
            self.cursor=None
            self.read_native=SimpleNamespace(capture_rows=lambda raw,_:replay.capture_rows(raw,symbol))
            for folder,row in quotes:
                minutes=set(range(row['offset_min'],row['offset_min']+row['span_min']))
                assert not minutes & self.quote_minutes
                self.quote_minutes.update(minutes)
                self.add(replay.capture_rows(late.from_receipt(folder,row),symbol,False))
            self.sort()

        @lru_cache(maxsize=None)
        def book(self,now,clock):
            assert clock=='collector'
            if self.cursor is None or self.cursor.last_cut>now:
                self.cursor=stream_book(self.read_native,self.descriptors,clock)
            return self.cursor.advance(now)

        def venue_book(self,arrival):
            asks,bids,chain=self.book(arrival,'collector')
            asks,bids=asks.copy(),bids.copy()
            seq=chain['depth_last_update_id']
            frames=[]
            minute=(arrival-DAY)//60000
            relevant=[(folder,row) for folder,row in self.descriptors
                      if row['offset_min']<=minute+1 and minute<row['offset_min']+row['span_min']]
            assert relevant
            for folder,row in relevant:
                for stamp,channel,d in replay.capture_rows(late.from_receipt(folder,row),self.symbol):
                    if channel!='depth@0ms' or stamp<=arrival*10000 or d['T']>arrival or d['u']<=seq:
                        continue
                    assert d['pu']==seq
                    for levels,side in ((asks,'a'),(bids,'b')):
                        for raw_px,raw_q in d[side]:
                            p,q=D(raw_px),D(raw_q)
                            if q:
                                levels[p]=q
                            else:
                                levels.pop(p,None)
                    seq=d['u']
                    frames.append({'received_100ns':stamp,'exchange_ms':d['T'],'last_update_id':seq,'previous_update_id':d['pu']})
            return asks,bids,{'collector_depth':chain,'exchange_depth_last_update_id':seq,'linked_delayed_depth_packets':frames}

        def execution(self,arrival,quantity,buy):
            qs=self.observations(self.quotes,arrival,'u')
            side,field=('a','A') if buy else ('b','B')
            evidence=[{'clock':clock,'update_id':row['u'],'price':D(row[side]),'quantity':D(row[field]),
                       'received_100ns':stamp,'exchange_ms':row['T']} for clock,(stamp,row) in zip(('collector','venue'),qs)]
            venue=evidence[1]
            if venue['quantity']>=quantity:
                return [[venue['price'],quantity]],evidence,[]
            asks,bids,chain=self.venue_book(arrival)
            levels=sorted((asks if buy else bids).items(),reverse=not buy)
            if levels[0]!=(venue['price'],venue['quantity']):
                raise replay.TapeGap(f'{self.symbol} at {arrival} venue BBO and required depth tail disagree: {venue} vs {levels[:4]}')
            fills=[]
            for price,amount in levels:
                taken=min(amount,quantity)
                fills.append([price,taken])
                quantity-=taken
                if not quantity:
                    break
            assert not quantity
            return fills,evidence,[chain]

    all_tapes={}
    for symbol,(directory,stem,depth_hash,quote_hash) in BASE_RECEIPTS.items():
        folder=scratch/'round117'/directory
        depth=manifest(folder,stem+'-depth-manifest.json',depth_hash)
        assert [minute for _,r in depth for minute in range(r['offset_min'],r['offset_min']+r['span_min'])]
        quotes=manifest(folder,stem+'-quotes-manifest.json' if symbol=='AXSUSDT' else stem+'-quote-manifest.json',quote_hash)
        extra=scratch/'round118/stop-native'
        for addon in sorted(extra.glob(symbol+'*manifest.json')):
            quotes+=manifest(extra,addon.name)
        all_tapes[symbol.replace('USDT','_USDT')]=VenueTape(symbol,depth,quotes)
    ksm_folder=scratch/'round117/ksm4547'
    ksm_quotes=manifest(ksm_folder,'ksm-quote-manifest.json','499571772babfa10e63b7cf979fa03f31bea2e02dbad547000f8933a304854fc')
    all_tapes['KSM_USDT']=VenueTape('KSMUSDT',[],[(p,r) for p,r in ksm_quotes if r['offset_min']==900])
    return all_tapes,receipts


def collected_series(scratch, exact, source, archive, late):
    history={}
    for symbol in BASE_RECEIPTS:
        key=symbol+'-15m-2022-06.zip'
        bars=list(exact.csv_rows(source,key,archive[key]['sha256']))
        folder=scratch/'round116/ghost-issuer'/symbol
        prints,pdigest,_=late.signed_archive(folder,'trades')
        marks,mdigest,_=late.signed_archive(folder,'mark')
        timing=[int(r[5]) for r in prints]
        assert timing==sorted(timing) and len(marks)==1440
        history[symbol.replace('USDT','_USDT')]={'bars':bars,'trades':prints,'trade_times':timing,
                    'trade_id_end':[int(r[4]) for r in prints],'mark':marks,'sha256':{'trades':pdigest,'marks':mdigest}}
    return history


def simulate(scratch, replay, exact, selector, late, source, archive, codes, defaults, rank, previous, tapes, history):
    incoming=previous['orders'][-2]
    assert incoming['symbol']=='KSM_USDT' and D(incoming['position_after'])==D('-2.9')
    reference=previous['selector_trace'][-1]
    modules,_,state,_=exact.runtime(codes,defaults)
    service=modules[4548]
    service['FLAGE']=1
    state.update(defaults,initPrice=reference['init_price_before'],initSide=0,
                 num=incoming['amount_places'],num2=incoming['price_places'],
                 oldClose=reference['old_reference'][0],oldBfOpen=reference['old_reference'][1],isUpdate=1,totalRevenue=0)
    seed={'sushi_orders':[None,None,{'sushi_after':incoming['position_after'],'price':incoming['basis_after'],
                                   'wallet_after':incoming['cash_after']}]}
    market=replay.ReplayMarket(tapes,market_rules(scratch,late),state,seed,1440,'collector')
    market.symbol='KSM_USDT'
    market.cost=abs(market.quantity)*market.basis
    for module in modules.values():
        module.update(exchange=market,exchanges=[market,market],LogProfit=lambda *_:None)
    carries=[]
    funding=json.loads(late.checked(scratch/'round116/ghost-funding/round116-4547-funding-inputs.json',late.FUNDING))
    funding_clock=DAY+16*60*60_000

    def apply_funding(until):
        if carries or until<funding_clock:
            return
        symbol=market.symbol.replace('_','')
        assert symbol=='PEOPLEUSDT' and market.quantity
        record=next(r for r in funding['held_clock_mark_proxies'] if r['symbol']==symbol and r['funding_time_ms']==funding_clock)
        rate=D(record['signed_rate'])
        mark=D(record['mark_event_at_nominal_clock']['mark_price'])
        causal=D(record['latest_mark_received_by_funding_clock']['mark_price'])
        cash=-market.quantity*mark*rate
        market.cash+=cash
        carries.append({'symbol':market.symbol,'event_ms':funding_clock,'signed_position':market.quantity,'signed_rate':rate,
                        'public_mark_proxy':mark,'cash':cash,'receipt_mark_sensitivity_cash':-market.quantity*causal*rate,
                        'wallet_after':market.cash})

    stop_witnesses=[]
    stop_from=None
    pending=None

    def run_stops(begins,ends):
        if not market.quantity or service['FLAGE']==1 or begins>=ends:
            return
        series=history[market.symbol]
        is_long=market.quantity>0
        threshold=market.basis*(D('1.03') if is_long else D('0.97'))
        def qualifies(price):
            return price>=threshold if is_long else price<=threshold
        bars=[r for r in series['bars'] if int(r[0])<ends and int(r[6])+1>begins]
        best=max(D(r[2]) for r in bars) if is_long else min(D(r[3]) for r in bars)
        if not qualifies(best):
            before=len(market.orders)
            market.max_ticker=best
            service['StopSurplusService']()
            market.max_ticker=None
            assert len(market.orders)==before
            stop_witnesses.append({'symbol':market.symbol,'from_ms':begins,'through_ms':ends,'signed_extreme':best,'threshold':threshold})
            return
        times=series['trade_times']
        recent=series['trades'][bisect_left(times,begins-60000):bisect_left(times,ends+60000)]
        hits=[int(r[5]) for r in recent if qualifies(D(r[1]))]
        if not hits:
            stop_witnesses.append({'symbol':market.symbol,'from_ms':begins,'through_ms':ends,'signed_extreme':best,
                                   'threshold':threshold,'signed_trades_near_interval_crossed':False})
            return
        possible_minutes=sorted({(t-DAY)//60000 for t in hits if begins-60000<=t<ends})
        tape=tapes[market.symbol]
        step=defaults['tickInterval']
        for minute in possible_minutes:
            left=DAY+minute*60000
            first=min(t for t in hits if left<=t<left+60000)
            # Require provider evidence for each minute from the first eligible trade.
            # A one-second leading margin also covers signed trade aggregation latency.
            timer=begins+max(0,(first-1000-begins+step-1)//step)*step
            if timer>=min(ends,left+60000):
                continue
            if minute not in tape.quote_minutes:
                raise replay.TapeGap(f'{market.symbol} stop candidate offset {minute}, first signed eligible event {first}, threshold {threshold}, basis {market.basis}, current signed position {market.quantity}')
            while timer<min(ends,left+60000):
                if timer<left:
                    timer+=step
                    continue
                apply_funding(timer)
                market.now=timer
                count=len(market.orders)
                service['StopSurplusService']()
                stop_witnesses.append({'symbol':market.symbol,'poll_ms':timer,'ticker':market.tickers[-1],
                                       'threshold':threshold,'triggered':len(market.orders)>count})
                if service['FLAGE']==1:
                    return
                timer+=step
            # A triggerable terminal Last could carry into the next minute.
            last=min(ends,left+60000)-1
            if last>=left and qualifies(tape.ticker(last)['price']) and left+60000<ends and minute+1 not in tape.quote_minutes:
                raise replay.TapeGap(f'{market.symbol} possible stop ticker carry requires offset {minute+1}, from qualifying minute {minute}')

    try:
        for selected in rank[60:]:
            update=selected['bar_open_ms']+900000
            if stop_from is not None:
                run_stops(stop_from,update)
            apply_funding(update+replay.SCAN)
            market.now=update+replay.SCAN
            state.update(isUpdate=1,symbolRecord=selector.run(selected,modules,state,exact,source,archive))
            service['FirstSignalService']()
            stop_from=market.now
        run_stops(stop_from,END)
    except replay.TapeGap as error:
        pending=str(error)

    assert market.orders[0]['cash_after']==D(previous['terminal_cash_usdt'])
    for order in market.orders[1:]:
        series=history[order['symbol']]
        r=next(row for row in series['mark'] if int(row[0])<=order['arrival_ms']<=int(row[6]))
        mark=max(abs(price/D(r[i])-1) for price,_ in order['fills'] for i in (2,3))
        assert mark<order['conservative_market_take_bound']
        order['max_displacement_vs_signed_minute_mark']=mark
    for tick in market.tickers:
        if tick['symbol'] not in history:
            continue
        series=history[tick['symbol']]
        entry=series['trades'][bisect_left(series['trade_id_end'],tick['trade_id'])]
        assert int(entry[3])<=tick['trade_id']<=int(entry[4])
        assert D(entry[1])==tick['price'] and abs(int(entry[5])-tick['exchange_ms'])<=100
    terminal=None
    if pending is None:
        assert len(selector.trace)==36
        mark_row=history[market.symbol]['mark'][-1]
        assert int(mark_row[0])==END-60000 and int(mark_row[6])==END-1
        mark=D(mark_row[4]); unrealized=(mark-market.basis)*market.quantity
        terminal={'utc_boundary_ms':END,'symbol':market.symbol,'position_signed_base':market.quantity,
                  'average_open_price':market.basis,'wallet_usdt':market.cash,'signed_23_59_minute_mark':mark,
                  'unrealized_usdt':unrealized,'equity_usdt':market.cash+unrealized,
                  'pnl_from_1000_usdt':market.cash+unrealized-D(1000),'forced_liquidation':False}
    return {'orders':market.orders,'funding':carries,'selector_trace':selector.trace,'stop_witnesses':stop_witnesses,
            'ticker_observations':market.tickers,'depth_sizings':market.sizings,'next_gap':pending,
            'current_position':market.quantity,'current_symbol':market.symbol,'terminal_valuation':terminal}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--research-root',type=Path,required=True)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    scratch=args.research_root
    pre=scratch/'round117/ghost-replay'
    assert sha256((pre/'verify_4547_late_axs.py').read_bytes()).hexdigest()==LATE_SCRIPT
    sys.path[:0]=[str(pre),str(scratch/'round116/ghost-replay'),str(scratch/'round115/ghost-session'),
                  str(args.repo/'research/round75-ghost4547')]
    import verify_4547_late_axs as late
    import verify_4547_next_segment as replay
    import verify_ghost4547 as exact
    from audit_4547_held_side import StatefulSelector
    prior=json.loads(late.checked(scratch/'round117/ksm-replay/round117-4547-ksm-venue-state.json',KSM_REPORT))
    ranks=json.loads(late.checked(scratch/'round112/ghost4547/june1-exact-selector.json',replay.RANKS))
    assert len(ranks)==96
    base=scratch/'round75/ghost4547/reproducibility'
    archive=json.loads(late.checked(base/'binance-archive-manifest.json',exact.ARCHIVE_SHA))
    codes,defaults=exact.validate_source(base)
    assert defaults['tickInterval']==3000 and defaults['stopSurplus']==3 and defaults['stopSurplusCount']==50
    tapes,receipts=build_tapes(scratch,replay,late)
    history=collected_series(scratch,exact,base,archive,late)
    run=simulate(scratch,replay,exact,StatefulSelector(),late,base,archive,codes,defaults,ranks,
                 prior['modeled_venue_branch'],tapes,history)
    report={'strategy_id':4547,'stage':'late continuation of separately declared venue-execution scenario',
            'previous_ksm_report_sha256':KSM_REPORT,'previous_strict_boundary':prior['strict_common_clock_boundary'],
            'unchanged_first_source_decisions':60,'cumulative_selector_decisions':60+len(run['selector_trace']),
            'issuer_inputs':{k:s['sha256'] for k,s in history.items()},'native_manifests':receipts,
            'scope':'Receipt-clock source ticker, 15-second selector scan, original 3-second polling cadence between scans, 40 ms execution route, native exchange-time quote and depth, 4bp taker fees, signed funding rate with public mark proxy. Terminal sampled mark is separate from the order ledger.',**run}
    if run['terminal_valuation'] is not None:
        assert report['cumulative_selector_decisions']==96
    raw=(json.dumps(report,default=str,indent=2,ensure_ascii=False)+'\n').encode()
    output=Path(__file__).with_name('round118-4547-final-venue-session.json')
    output.write_bytes(raw)
    print(output.name,sha256(raw).hexdigest(),report['cumulative_selector_decisions'],run['next_gap'],run['terminal_valuation'])
    for o in run['orders']:
        print(o['symbol'],o['direction'],o['quantity'],o['fills'],o['cash_after'])


if __name__=='__main__':
    main()
