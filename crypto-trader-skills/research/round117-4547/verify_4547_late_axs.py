"""Replay the held-side AXS segment on hashed, streamed native depth."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal as D
from functools import lru_cache
from gzip import decompress
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import csv
import json
import sys

PREVIOUS = '302daf9d529dedb101502ecda6425881e901c2fa5ed48d6dc5847567c91446c1'
PREVIOUS_VERIFIER = '606112c90f1a02ad84599d76641bf69be6dc0a695dabd4c93b766cc3ce6b5f69'
LATE_DEPTH = 'a704d422bad4161b75d4fd53c7c6a1dbbb684509eb01b4e2e5b13dc0cc5ee1d6'
LATE_CUTS = 'c81e894b68488dd4f3b105491c3c96d7ca318d8b9fdf4f2ba8932be11669cb55'
LATE_QUOTE = '97ce3129d06b6ab2bdc5b5707d5a49a5630a894ea0ac4cb3a13f355f7ca725e4'
STOP_INPUT = 'cc90ed0a510953f8e06cae9ce02e6d5a00bf5155a0cdcda7bb4c920d8ffb39f5'
FUNDING = '8a3c75546cc50fd518e94d3ddbf1f6b74563f5054e2b9234023b1b7374bcba7b'
START_MS = 1654058700000
SEED_RECEIVED = 16540515620031538


def checked(file, expected):
    raw=file.read_bytes()
    assert sha256(raw).hexdigest()==expected, file.name
    return raw


def from_receipt(folder, row):
    digest=row.get('sha256',row.get('compressed_sha256'))
    payload=checked(folder/row['file'],digest)
    assert len(payload)==row.get('bytes',row.get('compressed_bytes'))
    return decompress(payload) if row['file'].endswith('.gz') else payload


def open_manifest(folder, name, digest, minimum=0, maximum=1440):
    return [(folder,row) for row in json.loads(checked(folder/name,digest))
            if minimum<=row['offset_min']<=maximum]


def signed_archive(folder, kind):
    digest, name=(folder/(kind+'-checksum.body')).read_text().split()
    raw=checked(folder/(kind+'-file.body'),digest)
    with ZipFile(BytesIO(raw)) as archive, archive.open(archive.namelist()[0]) as src:
        rows=[row for row in csv.reader(TextIOWrapper(src)) if row[0].isdigit()]
    return rows,digest,name


class StreamBook:
    def __init__(self, replay, descriptors, clock):
        self.clock=clock
        self.asks={}
        self.bids={}
        self.seq=self.applied=self.snapshot=self.clock_seen=0
        self.waiting=[]
        self.last_cut=0

        def events():
            for folder,row in descriptors:
                yield from replay.capture_rows(from_receipt(folder,row),'AXSUSDT')

        self.events=events()
        self.next=next(self.events,None)

    def apply(self, row):
        for book, key in ((self.asks,'a'),(self.bids,'b')):
            for px,amount in row[key]:
                price,quantity=D(px),D(amount)
                if quantity:
                    book[price]=quantity
                else:
                    book.pop(price,None)
        self.seq=row['u']
        self.applied+=1

    def advance(self, through):
        assert through>=self.last_cut
        self.last_cut=through
        while self.next is not None:
            stamp,channel,row=self.next
            if stamp<SEED_RECEIVED:
                self.next=next(self.events,None)
                continue
            event_time=stamp if self.clock=='collector' or channel=='disconnect' else row['T']*10_000
            if event_time>through*10_000:
                break
            self.next=next(self.events,None)
            if channel=='disconnect':
                self.seq=0
                self.waiting=[]
                continue
            if channel=='depthSnapshot':
                self.asks={D(p):D(q) for p,q in row['asks']}
                self.bids={D(p):D(q) for p,q in row['bids']}
                self.seq,self.applied,self.snapshot=row['lastUpdateId'],0,row['T']
                bridge=[event for event in self.waiting if event['u']>self.seq]
                self.waiting=[]
                if bridge:
                    assert bridge[0]['U']<=self.seq<=bridge[0]['u']
                    self.apply(bridge[0])
                    for event in bridge[1:]:
                        assert event['pu']==self.seq
                        self.apply(event)
                continue
            assert channel=='depth@0ms'
            if self.clock=='collector':
                assert row['T']<=through
            if not self.seq:
                self.waiting.append(row)
            elif row['u']>self.seq:
                assert row['pu']==self.seq, (self.seq,row['pu'],row['T'])
                if self.clock=='venue':
                    assert row['T']>=self.clock_seen
                    self.clock_seen=row['T']
                self.apply(row)
        assert self.seq and self.applied and min(self.asks)>max(self.bids)
        assert self.next is not None, 'No event after cut to establish stream coverage'
        return self.asks.copy(),self.bids.copy(),{'depth_last_update_id':self.seq,
               'depth_updates_since_snapshot':self.applied,'snapshot_exchange_ms':self.snapshot,'clock':self.clock}


def build_tapes(replay, scratch):
    pre=scratch/'round116/axs4547'
    late=scratch/'round116/axs-late-depth'
    depth=open_manifest(pre,'axs-depth-continuation-manifest.json',
                        'ec98a6b28684ba751b7613c2f761619558e464ff0ad86244d50ef081840c7a14',minimum=161)
    depth+=open_manifest(late,'axs-late-depth-manifest.json',LATE_DEPTH)
    coverage=[m for _,row in depth for m in range(row['offset_min'],row['offset_min']+row['span_min'])]
    assert coverage==list(range(161,811))

    class AxTape(replay.MarketTape):
        def __init__(self):
            super().__init__('AXSUSDT')
            self.cursors={}

        @lru_cache(maxsize=None)
        def book(self, now, clock):
            if clock not in self.cursors or self.cursors[clock].last_cut>now:
                self.cursors[clock]=StreamBook(replay,depth,clock)
            return self.cursors[clock].advance(now)

    def add_quotes(tape, descriptors):
        for folder,row in descriptors:
            slot=row['offset_min']
            assert slot not in tape.quote_minutes
            tape.quote_minutes.add(slot)
            tape.add(replay.capture_rows(from_receipt(folder,row),tape.symbol,False))
        tape.sort()

    axs,sushi=AxTape(),replay.MarketTape('SUSHIUSDT')
    quotes=open_manifest(pre,'axs-quotes-continuation-manifest.json',
                         'a5f6b9f23c67c8d692b3a4ce3c0042d981ef08ad1e6580ed1856f305546b66bc',minimum=285,maximum=285)
    quotes+=open_manifest(late,'axs-late-quotes-manifest.json',LATE_QUOTE)
    quotes+=open_manifest(scratch/'round117/axs-stop','axs-stop-quotes-manifest.json',STOP_INPUT)
    add_quotes(axs,quotes)
    add_quotes(sushi,open_manifest(scratch/'round116/ghost-native/SUSHIUSDT','sushi-continuation-quotes-manifest.json',
                                 'c94c25d763d75d3809439e1b5a60e1273523d5556610787a053af2c4791beca3',minimum=285))
    assert {285,315,345,375,758,810}<=axs.quote_minutes and sushi.quote_minutes=={285}
    return {'AXS_USDT':axs,'SUSHI_USDT':sushi}


def simulate(clock, replay, exact, selector, codes, defaults, archive, rank, source_folder,
             tapes, rules, prior, signed_prints, signed_bars, funding):
    modules,_,state,_=exact.runtime(codes,defaults)
    service=modules[4548]
    checkpoint=prior['stateful_selection'][-1]
    held=prior['order_ledger'][-2]
    assert (held['symbol'],held['direction'],held['position_after'])==('SUSHI_USDT','sell','-276.0')
    state.update(defaults,initPrice=checkpoint['init_price_before'],initSide=0,
                 num=held['amount_places'],num2=held['price_places'],
                 oldClose=checkpoint['old_reference'][0],oldBfOpen=checkpoint['old_reference'][1],
                 isUpdate=1,totalRevenue=0)
    starting={'sushi_orders':[None,None,{'sushi_after':held['position_after'],'price':held['vwap'],
                  'wallet_after':held['cash_after']}]}
    adapter=replay.ReplayMarket(tapes,rules,state,starting,810,clock)
    adapter.cost=abs(adapter.quantity)*adapter.basis
    for module in modules.values():
        module.update(exchange=adapter,exchanges=[adapter,adapter],LogProfit=lambda *_:None)
    stop_witnesses=[]
    funding_events=[]
    funding_ms=funding['funding_time_ms']
    boundary=None
    gap=None
    stop_from=None

    def apply_funding(until):
        if not funding_events and until>=funding_ms:
            assert adapter.symbol=='AXS_USDT' and adapter.quantity>0
            rate=D(funding['signed_rate'])
            mark=D(funding['mark_event_at_nominal_clock']['mark_price'])
            causal_mark=D(funding['latest_mark_received_by_funding_clock']['mark_price'])
            cash=-adapter.quantity*mark*rate
            adapter.cash+=cash
            funding_events.append({'event_ms':funding_ms,'quantity':adapter.quantity,'signed_rate':rate,
                     'exchange_time_public_mark':mark,'causal_capture_mark':causal_mark,'modeled_cash':cash,
                     'capture_mark_model_cash':-adapter.quantity*causal_mark*rate,'cash_after':adapter.cash})

    def run_stop(begins, ends):
        if not adapter.quantity or service['FLAGE']==1 or begins>=ends:
            return
        assert adapter.symbol=='AXS_USDT'
        is_long=adapter.quantity>0
        threshold=adapter.basis*(D('1.03') if is_long else D('0.97'))
        relevant=[r for r in signed_bars if int(r[0])<ends and int(r[6])+1>begins]
        best=max(D(r[2]) for r in relevant) if is_long else min(D(r[3]) for r in relevant)
        if best<threshold if is_long else best>threshold:
            before=len(adapter.orders)
            adapter.max_ticker=best
            service['StopSurplusService']()
            adapter.max_ticker=None
            assert len(adapter.orders)==before
            stop_witnesses.append({'from_ms':begins,'until_ms':ends,'favorable_signed_15m_bound':best,'threshold':threshold})
            return
        qualifying=[r for r in signed_prints if begins-60_000<=int(r[5])<ends+60_000
                    and (D(r[1])>=threshold if is_long else D(r[1])<=threshold)]
        if not qualifying:
            stop_witnesses.append({'from_ms':begins,'until_ms':ends,'threshold':threshold,
                                   'signed_trade_archive_crossing':False})
            return
        first=int(qualifying[0][5])
        seconds=defaults['tickInterval']
        # The public minute contains the independently matched first threshold trade.
        first_cut=first-first%60_000
        eligible_minute=(first_cut-replay.DAY)//60_000
        if eligible_minute not in tapes[adapter.symbol].quote_minutes:
            raise replay.TapeGap(f'Native trade and quotes needed at or before first possible stop minute {eligible_minute}')
        timer=begins+max(0,(first_cut-begins+seconds-1)//seconds)*seconds
        while timer<ends:
            apply_funding(timer)
            newest_native=[r for r in tapes[adapter.symbol].trades if r[2]['T']<=timer]
            if timer<first and not any((D(r[2]['p'])>=threshold if is_long else D(r[2]['p'])<=threshold)
                                       for r in newest_native if r[2]['T']>=first_cut):
                timer+=seconds
                continue
            adapter.now=timer
            count=len(adapter.orders)
            service['StopSurplusService']()
            stop_witnesses.append({'poll_ms':timer,'threshold':threshold,'ticker':adapter.tickers[-1],
                                   'executed':len(adapter.orders)>count,'first_qualifying_signed_print_ms':first})
            if len(adapter.orders)>count:
                assert service['FLAGE']==1
                return
            timer+=seconds

    for pick in rank[19:55]:
        arrive=pick['bar_open_ms']+900_000
        now=arrive+replay.SCAN
        try:
            if stop_from is not None:
                run_stop(stop_from,arrive)
            apply_funding(now)
            adapter.now=now
            state.update(isUpdate=1,symbolRecord=selector.run(pick,modules,state,exact,source_folder,archive))
            service['FirstSignalService']()
            stop_from=adapter.now
        except replay.ReachedBoundary:
            boundary=adapter.pending
            break
        except replay.TapeGap as exc:
            gap=str(exc)
            break
    assert adapter.orders[0]['cash_after']==D('998.197940')
    return {'clock':clock,'order_ledger':adapter.orders,'depth_sizings':adapter.sizings,
            'stateful_selections':selector.trace,'stop_witnesses':stop_witnesses,'ticker_observations':adapter.tickers,
            'modeled_funding':funding_events,'next_source_transition':boundary,'next_gap':gap,
            'terminal_cash_usdt':adapter.cash,'terminal_position':adapter.quantity}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--research-root',type=Path,required=True)
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    scratch=args.research_root
    pre=scratch/'round116/ghost-replay'
    checked(pre/'verify_4547_next_segment.py',PREVIOUS_VERIFIER)
    previous=json.loads(checked(pre/'round116-4547-axs-through-285.json',PREVIOUS))
    cuts=json.loads(checked(pre/'round116-4547-post-0445-cuts.json',LATE_CUTS))
    sys.path[:0]=[str(pre),str(scratch/'round115/ghost-session'),str(args.repo/'research/round75-ghost4547')]
    import verify_4547_next_segment as replay
    from audit_4547_held_side import StatefulSelector
    import verify_ghost4547 as exact
    ranks=json.loads(checked(scratch/'round112/ghost4547/june1-exact-selector.json',replay.RANKS))
    tapes=build_tapes(replay,scratch)
    rules=replay.issuer_rules(scratch)
    base=scratch/'round75/ghost4547/reproducibility'
    archive=json.loads(checked(base/'binance-archive-manifest.json',exact.ARCHIVE_SHA))
    codes,defaults=exact.validate_source(base)
    assert defaults['tickInterval']==3000 and defaults['stopSurplus']==3 and defaults['stopSurplusCount']==50
    key='AXSUSDT-15m-2022-06.zip'
    bars=list(exact.csv_rows(base,key,archive[key]['sha256']))
    prints,prints_hash,_=signed_archive(scratch/'round116/ghost-issuer/AXSUSDT','trades')
    assert prints_hash==cuts['first_conditional_take_profit_tape_cut']['signed_issuer_trade_archive_sha256']
    proxies=json.loads(checked(scratch/'round116/ghost-funding/round116-4547-funding-inputs.json',FUNDING))
    funding=next(x for x in proxies['held_clock_mark_proxies'] if x['symbol']=='AXSUSDT' and x['funding_time_ms']==1654070400011)
    selector=StatefulSelector()
    observed=simulate('collector',replay,exact,selector,codes,defaults,archive,ranks,base,tapes,rules,previous,prints,bars,funding)
    alternate=StatefulSelector()
    alternate.data,alternate.clocks=selector.data,selector.clocks
    venue=simulate('venue',replay,exact,alternate,codes,defaults,archive,ranks,base,tapes,rules,previous,prints,bars,funding)
    report={'strategy_id':4547,'previous_report_sha256':PREVIOUS,'cut_plan_sha256':LATE_CUTS,
            'funding_input_sha256':FUNDING,'stage_manifests':[LATE_DEPTH,LATE_QUOTE,STOP_INPUT],
            'scope':'Modeled exact unchanged source signals, declared 15s scans and 3s ticks between scans, 40ms per market route, dual-clock native crossing liquidity and dated 4bp taker fee. Public mark proxy for signed funding. The boundary is before KSM begins, with no account/admission claim.',
            'collector_replay':observed,'venue_last_sensitivity':venue}
    raw=(json.dumps(report,default=str,indent=2,ensure_ascii=False)+'\n').encode()
    path=Path(__file__).with_name('round117-4547-axs-through-810.json')
    path.write_bytes(raw)
    print(path.name,sha256(raw).hexdigest())
    for result in (observed,venue):
        print(result['clock'],result['terminal_cash_usdt'],result['next_source_transition'],result['next_gap'])
        for order in result['order_ledger']:
            print(order['symbol'],order['direction'],order['quantity'],order['vwap'],order['cash_after'])


if __name__=='__main__':
    main()
