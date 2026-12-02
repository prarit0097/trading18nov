"""Continue the held-side #4547 replay on chronological public Binance tapes."""
from argparse import ArgumentParser
from datetime import datetime
from decimal import Decimal as D
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace as NS
import sys

DAY = 1654041600000
SCAN = 15_000
ROUTE = 40
TAKER = D('0.0004')
PREVIOUS = 'f3f0d31baf251b50eaf31664d8ed1366fd8ba47f7c3ca359cbaf01864829b3df'
RANKS = '4eb556c56bd733b360a0dc8dfa476c4f0fecc0766c21665c11498ed157de4a3a'


def checked(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest, path.name
    return raw


def capture_rows(payload, symbol, track_depth=True):
    result = []
    for line in payload.splitlines():
        if not line:
            if track_depth:
                assert result, f'{symbol} begins with an undated disconnect'
                result.append((result[-1][0]+1,'disconnect',{}))
            continue
        stamp, packet = line.decode().split(' ', 1)
        row = json.loads(packet)
        market, channel = row['stream'].split('@',1)
        assert market == symbol.lower()
        second, remainder = stamp.split('.')
        clock = int(datetime.fromisoformat(second+'+00:00').timestamp())*10_000_000+int(remainder[:-1].ljust(7,'0'))
        result.append((clock,channel,row['data']))
    assert all(a[0]<=b[0] for a,b in zip(result,result[1:]))
    return result


class TapeGap(Exception):
    pass


class ReachedBoundary(Exception):
    pass


class MarketTape:
    def __init__(self, symbol):
        self.symbol = symbol
        self.depth = []
        self.quotes = []
        self.trades = []
        self.receipts = []
        self.depth_minutes = set()
        self.quote_minutes = set()

    def add(self, rows):
        for row in rows:
            if row[1] in ('depth@0ms','depthSnapshot','disconnect'):
                self.depth.append(row)
            elif row[1]=='bookTicker':
                self.quotes.append(row)
            elif row[1]=='trade':
                self.trades.append(row)

    def manifest(self, folder, name, kind, digest=None):
        path = folder/name
        if not path.exists():
            return
        raw = checked(path,digest) if digest else path.read_bytes()
        self.receipts.append({'name':name, 'sha256':sha256(raw).hexdigest()})
        for row in json.loads(raw):
            offset = row.get('offset_min',row.get('offset'))
            span = row.get('span_min',row.get('minutes'))
            available = self.depth_minutes if kind=='depth' else self.quote_minutes
            slots = set(range(offset,offset+span))
            assert not slots & available
            available.update(slots)
            body = checked(folder/row['file'],row['sha256'])
            assert len(body)==row['bytes']
            received = capture_rows(body,self.symbol,track_depth=kind=='depth')
            assert all(DAY*10000+offset*600_000_000<=r[0]<DAY*10000+(offset+span)*600_000_000 for r in received)
            self.add(received)

    def sort(self):
        for rows in (self.quotes,self.trades,self.depth):
            rows.sort(key=lambda r:r[0])

    def observations(self, rows, now, key):
        minute = (now-DAY)//60_000
        if minute not in self.quote_minutes:
            raise TapeGap(f'{self.symbol} native trade/bookTicker missing in minute {minute}')
        start = (DAY+minute*60_000)*10000
        candidates = [(ts,r) for ts,_,r in rows if start<=ts and r['T']<=now]
        venue = max(candidates,key=lambda pair:pair[1][key],default=None)
        observer = max((pair for pair in candidates if pair[0]<=now*10000),key=lambda pair:pair[1][key],default=None)
        if observer is None or venue is None:
            raise TapeGap(f'{self.symbol} no causal observation in minute {minute} at {now}')
        return observer,venue

    def ticker(self, now):
        observed, venue = self.observations(self.trades,now,'t')
        return {'price':D(observed[1]['p']),'trade_id':observed[1]['t'],'exchange_ms':observed[1]['T'],
                'received_100ns':observed[0],'venue_clock_price':D(venue[1]['p']),'venue_clock_trade_id':venue[1]['t'],
                'venue_clock_exchange_ms':venue[1]['T'],'venue_clock_received_100ns':venue[0]}

    def book(self, now, clock):
        minute = (now-DAY)//60_000
        missing = set(range(minute+1))-self.depth_minutes
        if missing:
            raise TapeGap(f'{self.symbol} absent depth minute {min(missing)} through sizing minute {minute}')
        asks,bids = {},{}
        last_id = applied = 0
        pending=[]

        def apply(row):
            for levels,side in ((asks,'a'),(bids,'b')):
                for price,quantity in row[side]:
                    p,q = D(price),D(quantity)
                    if q:
                        levels[p] = q
                    else:
                        levels.pop(p,None)

        for received,channel,row in self.depth:
            if clock=='collector' and received>now*10000:
                break
            if channel=='disconnect':
                if received<=now*10000:
                    last_id=0
                    pending=[]
                continue
            if row['T']>now:
                continue
            if channel=='depthSnapshot':
                asks = {D(p):D(q) for p,q in row['asks']}
                bids = {D(p):D(q) for p,q in row['bids']}
                last_id, snapshot = row['lastUpdateId'], row['T']
                applied = 0
                bridge = [r for r in pending if r['u']>last_id]
                if bridge:
                    assert bridge[0]['U']<=last_id<=bridge[0]['u'], (self.symbol,'snapshot bridge',last_id)
                    for i,update in enumerate(bridge):
                        assert i==0 or update['pu']==last_id
                        apply(update)
                        last_id=update['u']
                        applied+=1
                pending=[]
                continue
            if not last_id:
                pending.append(row)
                continue
            if row['u']<=last_id:
                continue
            if row['pu']!=last_id:
                raise TapeGap(f'{self.symbol} depth sequence jumps from {last_id} to {row["pu"]} at {row["T"]}')
            apply(row)
            last_id = row['u']
            applied += 1
        if not last_id or not applied:
            raise TapeGap(f'{self.symbol} depth has no active continuous snapshot at {now}')
        assert min(asks)>max(bids)
        return asks,bids,{'depth_last_update_id':last_id,'depth_updates_since_snapshot':applied,
                          'snapshot_exchange_ms':snapshot,'clock':clock}

    def execution(self, arrival, quantity, buy):
        rows = self.observations(self.quotes,arrival,'u')
        key, amount = ('a','A') if buy else ('b','B')
        prices = [D(q[key]) for _,q in rows]
        amounts = [D(q[amount]) for _,q in rows]
        evidence = [{'clock':clock,'update_id':q['u'],'price':D(q[key]),'quantity':D(q[amount]),
                     'received_100ns':stamp,'exchange_ms':q['T']} for clock,(stamp,q) in zip(('collector','venue'),rows)]
        if prices[0]!=prices[1]:
            raise TapeGap(f'{self.symbol} crossing BBO differs at {arrival}: {evidence}')
        if min(amounts)>=quantity:
            return [[prices[0],quantity]], evidence, []
        splits, books = [], []
        for clock,price,amount in zip(('collector','venue'),prices,amounts):
            asks,bids,chain = self.book(arrival,clock)
            levels = asks if buy else bids
            ordered = sorted(levels.items(),reverse=not buy)
            assert ordered[0][0]==price, (self.symbol,arrival,clock,'depth and quote first price disagree',ordered[0],price)
            fills = []
            remaining = quantity
            for p,shown in ordered:
                available = min(amount,shown) if p==price else shown
                consumed = min(available,remaining)
                if consumed:
                    fills.append([p,consumed])
                remaining -= consumed
                if not remaining:
                    break
            assert not remaining
            splits.append(fills)
            books.append(chain)
        if splits[0]!=splits[1]:
            raise TapeGap(f'{self.symbol} modeled depth walks differ at {arrival}: {splits}')
        return splits[0],evidence,books


def build_tapes(research, ax_dir, sushi_dir):
    prior = research/'round112/ghost4547'
    axs, sushi = MarketTape('AXSUSDT'), MarketTape('SUSHIUSDT')
    for minute,digest in ((0,'333956d68f12b83e73213425e747b794c73ad748cdf40d9f7cddb4319ca17840'),
                          (30,'f1081d0af54081ddcd06b222dfa9d5c7f2317b260529634807d36b1743fa5543'),
                          (90,'93baa3e722cc3269fa9d5d963f161e089834e4ff6f93e7f03adc7c4aaf1cf87f')):
        file = f'tardis-axsusdt-20220601-minute{minute:03}.jsonl'
        axs.add(capture_rows(checked(prior/file,digest),axs.symbol))
        axs.depth_minutes.add(minute)
        axs.quote_minutes.add(minute)
        axs.receipts.append({'name':file,'sha256':digest})
    axs.manifest(research/'round113/ghost-next','axs-continuity-00-01-through-00-29.json','depth',
                 'd9d10723dd41a9edd0326022f406b3375c477ea004fd74ab14647772e35d3b2b')
    axs.manifest(ax_dir,'axs-depth-manifest.json','depth','91c9b03ebe1b159853cd09fc027631a59a310fc7f7e0f6ff129fbb51a6c5a7ed')
    axs.manifest(ax_dir,'axs-quotes-manifest.json','quotes','dbe4f92a5e7e2cf4e3ad45a9536e0fe136a6b923aa8926bf2f655d7d202a296a')
    axs.manifest(ax_dir,'axs-depth-continuation-manifest.json','depth','ec98a6b28684ba751b7613c2f761619558e464ff0ad86244d50ef081840c7a14')
    axs.manifest(ax_dir,'axs-quotes-continuation-manifest.json','quotes','a5f6b9f23c67c8d692b3a4ce3c0042d981ef08ad1e6580ed1856f305546b66bc')
    base = research/'round114/ghost-qualification'
    sushi.manifest(base,'sushi-quotes-manifest.json','quotes','f859e84f439ebdcc5dee555a93e4285cc2aa0ae349539bd9e4a815d576d69aaf')
    sushi.manifest(base,'sushi-entry-depth-manifest.json','depth','db181220f8ec0b127843b926111712be050f3e750248b4a2e9b6b057c2519e63')
    sushi.manifest(base,'sushi-reversal-depth-manifest.json','depth','cfd7b717111196b9f22a31f367802561d2f249f2a79b616a06b4c0007fc9ebcd')
    sushi.manifest(sushi_dir,'sushi-continuation-depth-manifest.json','depth','1b581f4f237f2e802733cd3f7d4477a8c09ef096fda0a5b9cd36cd95a8d38fb1')
    sushi.manifest(sushi_dir,'sushi-continuation-quotes-manifest.json','quotes','c94c25d763d75d3809439e1b5a60e1273523d5556610787a053af2c4791beca3')
    for tape in (axs,sushi):
        tape.sort()
    return {'AXS_USDT':axs,'SUSHI_USDT':sushi}


def issuer_rules(research):
    folder = research/'round114/sushi4547-issuer'
    selected = {}
    for stamp,digest in (('20220318130953','daf896e7a75b375e88d7b9abe5ace6d2bd9c8ea58df59442e30074e761a9a1a5'),
                         ('20220908123350','dd768217d89740e2fdf7a5a5617a2532e051d7ce5917706784f800e962c5fbe7')):
        raw = checked(folder/(stamp+'.body'),digest)
        body = json.loads(decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
        for market in body['symbols']:
            if market['symbol'] not in ('AXSUSDT','SUSHIUSDT'):
                continue
            assert market['status']=='TRADING' and market['contractType']=='PERPETUAL'
            f = {row['filterType']:row for row in market['filters']}
            lot, tick = f['MARKET_LOT_SIZE'], f['PRICE_FILTER']
            values = (D(lot['minQty']),D(lot['maxQty']),D(lot['stepSize']),D(tick['tickSize']),D(f['MIN_NOTIONAL']['notional']))
            prior = selected.setdefault(market['symbol'],(values,D(market['marketTakeBound'])))
            assert prior[0]==values
            selected[market['symbol']] = (values,min(prior[1],D(market['marketTakeBound'])))
    return selected


class ReplayMarket:
    def __init__(self, tapes, rules, state, prior, through, ticker_clock):
        self.tapes,self.rules,self.state,self.through = tapes,rules,state,through
        self.ticker_clock=ticker_clock
        self.symbol = 'SUSHI_USDT'
        held = prior['sushi_orders'][2]
        self.quantity,self.basis,self.cash = map(D,(held['sushi_after'],held['price'],held['wallet_after']))
        self.cost=self.quantity*self.basis
        self.orders,self.sizings,self.tickers,self.stop_bounds = [],[],[],[]
        self.max_ticker = None
        self.pending = None

    def GetCurrency(self):
        return self.symbol

    def SetCurrency(self, new_symbol):
        assert not self.quantity
        minute = (self.now-DAY)//60_000
        if minute==self.through:
            self.pending = {'symbol':new_symbol,'minute':minute,'stateful_side':self.state['symbolRecord']['side'],
                            'intended_after_ms':self.now}
            raise ReachedBoundary
        self.symbol = new_symbol

    def SetDirection(self, direction):
        self.direction = direction

    def SetMarginLevel(self, leverage):
        assert leverage==1

    def GetPosition(self):
        if not self.quantity:
            return []
        return [NS(Info=NS(entryPrice=str(self.basis),markPrice=str(self.basis),leverage='1',liquidationPrice='0',
                           marginType='cross',positionAmt=str(self.quantity),symbol=self.symbol.replace('_',''),
                           unRealizedProfit='0',positionSide='LONG' if self.quantity>0 else 'SHORT'))]

    def GetTicker(self):
        if self.max_ticker is not None:
            return NS(Last=float(self.max_ticker),Buy=None,Sell=None)
        record = self.tapes[self.symbol].ticker(self.now)
        self.tickers.append({'symbol':self.symbol,'poll_ms':self.now,**record})
        return NS(Last=float(record['price'] if self.ticker_clock=='collector' else record['venue_clock_price']),
                  Buy=None,Sell=None)

    def GetDepth(self):
        asks,_,chain = self.tapes[self.symbol].book(self.now,'collector')
        self.sizings.append({'symbol':self.symbol,'poll_ms':self.now,'levels':len(asks),
                             'top_ask':min(asks),'cash_usdt':self.cash,**chain})
        def numeric(x):
            return json.loads(format(x.normalize(),'f'))
        return {'Asks':[{'Price':numeric(p),'Amount':numeric(q)} for p,q in sorted(asks.items())]}

    def GetAccount(self):
        assert not self.quantity
        def balance(asset, amount):
            return {'asset':asset,'walletBalance':str(amount),'marginBalance':str(amount),
                    'positionInitialMargin':'0','openOrderInitialMargin':'0','availableBalance':str(amount)}
        return NS(Info=NS(assets=[balance('USDT',self.cash),balance('BUSD',0)]))

    def Buy(self, price, quantity, message):
        assert self.direction in ('buy','closesell')
        return self.submit(price,quantity)

    def Sell(self, price, quantity, message):
        assert self.direction in ('sell','closebuy')
        return self.submit(price,quantity)

    def submit(self, market, quantity):
        assert market==-1
        q = D(str(quantity))
        direction = self.direction
        tape = self.tapes[self.symbol]
        bounds, limit = self.rules[tape.symbol]
        minimum,maximum,step,tick,notional = bounds
        assert minimum<=q<=maximum and q%step==0
        arrival = self.now+ROUTE
        fills,bbo,books = tape.execution(arrival,q,direction in ('buy','closesell'))
        assert all(price%tick==0 and amount>0 for price,amount in fills)
        value = sum(price*amount for price,amount in fills)
        assert value>=notional and sum(amount for _,amount in fills)==q
        vwap = value/q
        gross = D(0)
        if direction in ('buy','sell'):
            assert not self.quantity and value<=self.cash
            self.quantity,self.basis = (q if direction=='buy' else -q),vwap
            self.cost=value
        else:
            sign = D(1) if direction=='closebuy' else D(-1)
            assert 0<q<=self.quantity*sign
            cost = self.cost if q==abs(self.quantity) else self.basis*q
            gross = (value-cost)*sign
            self.cost-=cost
            self.quantity -= q*sign
            if not self.quantity:
                self.basis = D(0)
        fee = value*TAKER
        self.cash += gross-fee
        self.orders.append({'symbol':self.symbol,'direction':direction,'quantity':q,'fees':fee,'gross':gross,
                            'submitted_ms':self.now,'arrival_ms':arrival,'vwap':vwap,'fills':fills,
                            'bbo':bbo,'walk_depth':books,'conservative_market_take_bound':limit,
                            'amount_places':self.state['num'],'price_places':self.state['num2'],
                            'position_after':self.quantity,'basis_after':self.basis,'cash_after':self.cash})
        self.now = arrival
        return len(self.orders)


def simulate(through, ticker_clock, tapes, rules, prior, ranks, exact, codes, defaults, selector, base, archive, bars):
    modules,_,state,_=exact.runtime(codes,defaults)
    service=modules[4548]
    checkpoint=prior['selector_trace'][8]
    assert checkpoint['held_position']==[['SUSHIUSDT','269.0']]
    assert prior['sushi_orders'][2]['direction']=='buy'
    state.update(defaults,initPrice=checkpoint['init_price_before'],initSide=1, num=0,num2=3,
                 oldClose=checkpoint['old_reference'][0],oldBfOpen=checkpoint['old_reference'][1],
                 isUpdate=1,totalRevenue=0)
    adapter=ReplayMarket(tapes,rules,state,prior,through,ticker_clock)
    for module in modules.values():
        module.update(exchange=adapter,exchanges=[adapter,adapter],LogProfit=lambda *_:None)
    held_since=prior['sushi_orders'][2]['arrival_ms']
    final_boundary=None
    gap=None
    for pick in ranks[8:]:
        now=pick['bar_open_ms']+900_000+SCAN
        minute=(now-DAY)//60_000
        if minute>through:
            break
        adapter.now=now
        if adapter.quantity:
            rows=[row for row in bars[adapter.symbol] if int(row[0])<=now and int(row[6])+1>held_since]
            longs=adapter.quantity>0
            bound=(max(D(row[2]) for row in rows) if longs else min(D(row[3]) for row in rows))
            threshold=adapter.basis*(1+D(str(defaults['stopSurplus']))/100*(1 if longs else -1))
            if not (bound<threshold if longs else bound>threshold):
                gap=f'{adapter.symbol} candidate intrabar source reduction not excluded before minute {minute}'
                break
            adapter.max_ticker=bound
            count=len(adapter.orders)
            service['StopSurplusService']()
            assert len(adapter.orders)==count
            adapter.max_ticker=None
            adapter.stop_bounds.append({'symbol':adapter.symbol,'interval_at_ms':now,'favorable_bound':bound,
                                        'threshold':threshold,'sign':'long' if longs else 'short'})
        state.update(isUpdate=1,symbolRecord=selector.run(pick,modules,state,exact,base,archive))
        count=len(adapter.orders)
        try:
            service['FirstSignalService']()
        except ReachedBoundary:
            final_boundary=adapter.pending
            break
        except TapeGap as exc:
            gap=str(exc)
            break
        for order in adapter.orders[count:]:
            if order['direction'] in ('buy','sell'):
                held_since=order['arrival_ms']
            if not order['position_after'] and minute==through==150:
                final_boundary={'minute':150,'symbol':adapter.symbol,'flat_ms':order['arrival_ms'],
                                'same_callback_reopened':bool(adapter.quantity)}
    assert adapter.orders[0]['cash_after']==D('995.305262')
    return {'strategy_id':4547,'checkpoint_sha256':PREVIOUS,'clock':{'scan_ms':SCAN,'route_ms':ROUTE,'source_last':ticker_clock},
            'through_minute_requested':through,'stateful_selection':selector.trace,'order_ledger':adapter.orders,
            'depth_sizings':adapter.sizings,'ticker_observations':adapter.tickers,'stop_bounds':adapter.stop_bounds,
            'source_flat_boundary':final_boundary,'next_gap':gap,'terminal_cash_usdt':adapter.cash,
            'terminal_symbol':adapter.symbol,'terminal_position':adapter.quantity,
            'staged_tapes':{k:t.receipts for k,t in tapes.items()},
            'scope':'Modeled fills against causal native books with 4bp regular taker fee. Market-order walks must agree under both clocks. Issuer marks and any funding settlement need separate reconciliation. Current end is a bounded source transition rather than the whole June session.'}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--research-root',type=Path,required=True)
    parser.add_argument('--through',type=int,default=165)
    args = parser.parse_args()
    assert args.through in (150,165,180,225,255,270,285)
    sys.dont_write_bytecode = True
    research=args.research_root
    sys.path.insert(0,str(args.repo/'research/round75-ghost4547'))
    sys.path.insert(0,str(research/'round115/ghost-session'))
    import verify_ghost4547 as exact
    from audit_4547_held_side import StatefulSelector
    prior=json.loads(checked(research/'round115/ghost-session/fmz-round115-4547-stateful-direction-correction.json',PREVIOUS))
    ranks=json.loads(checked(research/'round112/ghost4547/june1-exact-selector.json',RANKS))
    tapes=build_tapes(research,research/'round116/axs4547',research/'round116/ghost-native/SUSHIUSDT')
    rules=issuer_rules(research)
    base=research/'round75/ghost4547/reproducibility'
    archive=json.loads(checked(base/'binance-archive-manifest.json',exact.ARCHIVE_SHA))
    codes,defaults=exact.validate_source(base)
    selector=StatefulSelector()
    bars={symbol:list(exact.csv_rows(base, key, archive[key]['sha256'])) for symbol in tapes
          for key in (symbol.replace('_','')+'-15m-2022-06.zip',)}
    report=simulate(args.through,'collector',tapes,rules,prior,ranks,exact,codes,defaults,selector,base,archive,bars)
    differences=[row for row in report['ticker_observations'] if row['price']!=row['venue_clock_price']]
    if differences:
        alternate=StatefulSelector()
        alternate.data,alternate.clocks=selector.data,selector.clocks
        compare=simulate(args.through,'venue',tapes,rules,prior,ranks,exact,codes,defaults,alternate,base,archive,bars)
        report['source_last_clock_sensitivity']={
            'differences':differences,'venue_last_replay_same_orders':report['order_ledger']==compare['order_ledger'],
            'venue_last_replay_same_boundary':report['source_flat_boundary']==compare['source_flat_boundary'],
            'venue_last_cash_usdt':compare['terminal_cash_usdt'],'venue_last_position':compare['terminal_position'],
            'venue_last_next_gap':compare['next_gap']}
        if report['order_ledger']!=compare['order_ledger']:
            report['source_last_clock_sensitivity']['alternate_orders']=compare['order_ledger']
    raw=(json.dumps(report,default=str,indent=2,ensure_ascii=False)+'\n').encode()
    name=f'round116-4547-axs-through-{args.through:03}.json'
    Path(__file__).with_name(name).write_bytes(raw)
    print(name,sha256(raw).hexdigest(),report['terminal_cash_usdt'],report['terminal_position'],
          report['source_flat_boundary'],report['next_gap'])
    print(report.get('source_last_clock_sensitivity',{}))
    for order in report['order_ledger']:
        print(order['symbol'],order['direction'],order['quantity'],order['fills'],order['cash_after'])


if __name__ == '__main__':
    main()
