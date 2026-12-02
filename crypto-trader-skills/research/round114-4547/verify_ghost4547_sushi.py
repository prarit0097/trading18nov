"""Continue the exact #4547 AXS replay through the June 1 SUSHI handoff and exit."""
from argparse import ArgumentParser
from decimal import Decimal as D
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS

PREVIOUS = '1fb6025a25c25cd76debf72e4c60ba49167f0e29656236d48df076567ac4c9fb'
QUOTES = 'f859e84f439ebdcc5dee555a93e4285cc2aa0ae349539bd9e4a815d576d69aaf'
DEPTH = 'db181220f8ec0b127843b926111712be050f3e750248b4a2e9b6b057c2519e63'
DAY = 1654041600000
ROUTE = 40
FEE = D('0.0004')


def read_feed(folder, name, expected, old):
    manifest = (folder / name).read_bytes()
    assert sha256(manifest).hexdigest() == expected
    output = {}
    for entry in json.loads(manifest):
        raw = (folder / entry['file']).read_bytes()
        assert len(raw) == entry['bytes'] and sha256(raw).hexdigest() == entry['sha256']
        offset = entry['offset_min']
        lower = DAY + 60_000 * offset
        upper = lower + 60_000 * entry['span_min']
        feed = []
        for line in raw.splitlines():
            assert line, 'Capture disconnect'
            stamp, packet = line.decode().split(' ', 1)
            clock = old.milliseconds(stamp)
            assert lower*1000 <= clock < upper*1000
            event = json.loads(packet)
            market, kind = event['stream'].split('@', 1)
            assert market == 'sushiusdt'
            feed.append((clock, kind, event['data']))
        assert all(a[0] <= b[0] for a, b in zip(feed, feed[1:]))
        output[offset] = feed
    return output


class BasketRotation(Exception):
    pass


def extend_source(parent, modules, state, run_decision, ranks, old, exact, base, defaults,
                  args, bbo_at, mark_drawdown):
    folder = Path(__file__).resolve().parent
    quote_tape = read_feed(folder, 'sushi-quotes-manifest.json', QUOTES, old)
    depth_tape = read_feed(folder, 'sushi-entry-depth-manifest.json', DEPTH, old)
    assert list(quote_tape) == [90, 105, 120] and list(depth_tape) == list(range(0, 91, 10))
    depth = [row for events in depth_tape.values() for row in events]
    assert all(a[0] <= b[0] for a, b in zip(depth, depth[1:]))
    market_record = args.issuer / 'issuer-sushi-receipts.json'
    issuer_raw = market_record.read_bytes()
    assert sha256(issuer_raw).hexdigest() == '4f32d8aea991fdfb2b15d4ca116fb5a700c3e03f3373f095dc7f59f74a69169e'
    issuer = json.loads(issuer_raw)
    rules = []
    examined = ('PRICE_FILTER', 'MARKET_LOT_SIZE', 'MIN_NOTIONAL')
    for stamp, record in sorted(issuer.items()):
        raw_market = (args.issuer/(stamp+'.body')).read_bytes()
        assert sha256(raw_market).hexdigest() == record['sha256']
        exchange_info = json.loads(decompress(raw_market) if raw_market.startswith(b'\x1f\x8b') else raw_market)
        market = next(m for m in exchange_info['symbols'] if m['symbol']=='SUSHIUSDT')
        assert exchange_info['serverTime']==record['serverTime'] and market==record['market']
        assert market['status']=='TRADING' and market['contractType']=='PERPETUAL' and market['quoteAsset']=='USDT'
        rules.append({'url':f'https://web.archive.org/web/{stamp}id_/https://fapi.binance.com/fapi/v1/exchangeInfo',
                      'server_time_ms':exchange_info['serverTime'], 'sha256':record['sha256'],
                      'filters':{f['filterType']:f for f in market['filters'] if f['filterType'] in examined},
                      'market_take_bound':D(market['marketTakeBound'])})
    assert len(rules)==2 and rules[0]['filters']==rules[1]['filters']
    assert rules[0]['server_time_ms']<DAY<rules[1]['server_time_ms']
    filters=rules[0]['filters']
    tick = D(filters['PRICE_FILTER']['tickSize'])
    minimum = D(filters['MIN_NOTIONAL']['notional'])
    low_price, high_price = (D(filters['PRICE_FILTER'][name]) for name in ('minPrice','maxPrice'))
    lot = filters['MARKET_LOT_SIZE']
    qty_min, qty_max, qty_step = (D(lot[field]) for field in ('minQty', 'maxQty', 'stepSize'))
    archive = json.loads((base / 'binance-archive-manifest.json').read_bytes())
    key = 'SUSHIUSDT-15m-2022-06.zip'
    bars = list(exact.csv_rows(base, key, archive[key]['sha256']))
    bound = max(D(row[2]) for row in bars if DAY+90*60_000 <= int(row[0]) <= DAY+120*60_000)
    assert bound == D('1.839')

    class Handoff:
        symbol = 'AXS_USDT'
        quantity = D(0)
        basis = D(0)
        orders = []
        ticks = []
        sizing = []
        upper_bound = None

        def __getattr__(self, name):
            return getattr(parent, name)

        def SetCurrency(self, symbol):
            if symbol == 'SUSHI_USDT':
                assert len(parent.orders) == 4 and parent.quantity == 0
                self.symbol = symbol
            elif self.symbol == 'SUSHI_USDT':
                assert symbol == 'AXS_USDT' and self.quantity == 0 and len(self.orders) == 2
                raise BasketRotation
            else:
                parent.SetCurrency(symbol)

        def GetPosition(self):
            if self.symbol == 'AXS_USDT':
                return parent.GetPosition()
            if not self.quantity:
                return []
            return [NS(Info=NS(entryPrice=str(self.basis), markPrice=str(self.basis),
                               leverage='1', liquidationPrice='0', marginType='cross',
                               positionAmt=str(self.quantity), symbol='SUSHIUSDT',
                               unRealizedProfit='0', positionSide='LONG'))]

        def GetTicker(self):
            if self.symbol == 'AXS_USDT':
                return parent.GetTicker()
            if self.upper_bound is not None:
                return NS(Last=float(self.upper_bound), Buy=None, Sell=None)
            now = parent.now
            anchor = (now-DAY)//60_000
            trades = [(stamp, row) for stamp, kind, row in quote_tape[anchor] if kind == 'trade']
            local = max(((stamp, row) for stamp,row in trades if stamp<=now*1000 and row['T']<=now),
                        key=lambda pair: pair[1]['t'])
            exchange = max(((stamp, row) for stamp,row in trades if row['T']<=now), key=lambda pair: pair[1]['t'])
            assert local[1]['p'] == exchange[1]['p']
            self.ticks.append({'poll_ms':now, 'last':local[1]['p'], 'collector_trade_id':local[1]['t'],
                               'exchange_trade_id':exchange[1]['t'], 'received_us':local[0],
                               'exchange_ms':local[1]['T']})
            return NS(Last=float(local[1]['p']), Buy=None, Sell=None)

        def GetDepth(self):
            if self.symbol == 'AXS_USDT':
                return parent.GetDepth()
            assert parent.now == DAY + 90*60_000 + 15_040
            asks, _, chain = old.book_at(depth, parent.now)
            self.sizing.append({'poll_ms':parent.now, 'asks':len(asks), 'best_ask':asks[0],
                                'wallet_usdt':parent.wallet, **chain})
            numeric = lambda x: json.loads(format(x.normalize(), 'f'))
            return {'Asks':[{'Price':numeric(p), 'Amount':numeric(q)} for p, q in asks]}

        def Buy(self, price, amount, message):
            if self.symbol == 'AXS_USDT':
                return parent.Buy(price, amount, message)
            return self.submit(price, amount, 'buy')

        def Sell(self, price, amount, message):
            if self.symbol == 'AXS_USDT':
                return parent.Sell(price, amount, message)
            return self.submit(price, amount, 'closebuy')

        def submit(self, market, amount, direction):
            assert market == -1 and parent.direction == direction
            quantity = D(str(amount))
            now = parent.now
            anchor = (now-DAY)//60_000
            book = bbo_at(quote_tape[anchor], anchor, now+ROUTE)
            side = 'ask' if direction == 'buy' else 'bid'
            shown_qty = min(quote[side+'_size'] for quote in book.values())
            price = book['exchange_clock'][side]
            assert qty_min<=quantity<=qty_max and quantity%qty_step==0
            assert quantity<=shown_qty and low_price<=price<=high_price and price%tick==0 and price*quantity>=minimum
            pnl = D(0)
            if direction == 'buy':
                assert not self.quantity and price*quantity<=parent.wallet
                self.quantity, self.basis = quantity, price
            else:
                assert self.quantity == quantity
                pnl = (price-self.basis)*quantity
                self.quantity, self.basis = D(0), D(0)
            fee = price*quantity*FEE
            parent.wallet += pnl-fee
            self.orders.append({'direction':direction, 'submitted_ms':now, 'arrival_ms':now+ROUTE,
                                'quantity':quantity, 'price':price, 'basis_places':state['num2'],
                                'quantity_places':state['num'], 'gross_usdt':pnl, 'fee_usdt':fee,
                                'sushi_after':self.quantity, 'wallet_after':parent.wallet,
                                'minimum_displayed_size':shown_qty, 'native_bbo':book})
            parent.now += ROUTE
            return 100+len(self.orders)

    handoff = Handoff()
    for module in modules.values():
        module.update(exchange=handoff, exchanges=[handoff, handoff])
    enter, repeat, leave = ranks[6:9]
    assert [pick['symbol'] for pick in (enter, repeat, leave)] == ['SUSHI_USDT', 'SUSHI_USDT', 'AXS_USDT']
    run_decision(enter)
    assert state['initPrice'] == 1.814 and state['initSide'] == 1
    assert len(handoff.orders) == 1 and handoff.orders[0]['price'] == D('1.815')
    assert parent.wallet == D('986.6709')-handoff.orders[0]['fee_usdt']
    assert handoff.orders[0]['arrival_ms']-parent.orders[-1]['arrival_ms'] == ROUTE
    run_decision(repeat)
    assert len(handoff.orders) == 1 and repeat['close']>state['initPrice']
    assert bound < handoff.basis*(1+D(str(defaults['stopSurplus']))/100)
    handoff.upper_bound = bound
    modules[4548]['StopSurplusService']()
    assert len(handoff.orders) == 1 and modules[4548]['FLAGE'] == 0
    handoff.upper_bound = None
    try:
        run_decision(leave)
    except BasketRotation:
        pass
    else:
        raise AssertionError('Expected switch to AXS after SUSHI exit')
    opening, closing = handoff.orders
    assert closing['price'] == D('1.831') and parent.quantity == handoff.quantity == 0

    mbase = 'SUSHIUSDT-1m-2022-06-01.zip'
    marks, mark_sha = old.signed_rows(args.issuer, 'mark-file.body', 'mark-checksum.body', mbase)
    fbase = 'SUSHIUSDT-fundingRate-2022-06.zip'
    funding, funding_sha = old.signed_rows(args.issuer, 'funding-file.body', 'funding-checksum.body', fbase)
    tbase = 'SUSHIUSDT-aggTrades-2022-06-01.zip'
    trades, trades_sha = old.signed_rows(args.issuer, 'trades-file.body', 'trades-checksum.body', tbase)
    for observed in handoff.ticks:
        trade_id = observed['collector_trade_id']
        matched = next(row for row in trades if int(row[3])<=trade_id<=int(row[4]))
        assert D(matched[1])==D(observed['last']) and abs(int(matched[5])-observed['exchange_ms'])<=100
        observed['issuer_aggregate_id'] = int(matched[0])
    for order in handoff.orders:
        row = next(r for r in marks if int(r[0])<=order['arrival_ms']<=int(r[6]))
        low, high = D(row[3]), D(row[2])
        gap = max(abs(order['price']/mark-1) for mark in (low, high))
        assert gap < min(r['market_take_bound'] for r in rules)
        order['issuer_arrival_minute_mark_range'] = [low, high]
        order['maximum_mark_price_displacement_fraction'] = gap
    funding_ms = sorted(int(row[0]) for row in funding)
    assert not any(opening['arrival_ms']<=clock<=closing['arrival_ms'] for clock in funding_ms)
    selected = [r for r in marks if opening['arrival_ms']<=int(r[0]) and int(r[6])+1<closing['arrival_ms']]
    assert len(selected) == 29
    cash_before = parent.orders[-1]['wallet_after']
    points = [(opening['submitted_ms'], cash_before), (opening['arrival_ms'], opening['wallet_after'])]
    points += [(int(r[6])+1, opening['wallet_after']+(D(r[4])-opening['price'])*opening['quantity']) for r in selected]
    points.append((closing['arrival_ms'], closing['wallet_after']))
    return {'strategy_id':4547, 'source_replay_sha256':PREVIOUS,
            'scope':'Original 51-contract selector and exact order callbacks. Modeled displayed liquidity, 15s scan and 40ms route with state updating at arrival, dormant zero BUSD, $1,000 USDT and dated 4bp no-discount fee; no actual account, fills, or subsequent AXS entry corroborated.',
            'coverage':[[4547,'Pending · native quotes witness modeled AXS and SUSHI exits',
                         'Original basket callbacks now return AXS and SUSHI to zero at the next rotation using dated native books. BTC/ETH and actual deployment, account acceptance and realized results remain unverified.']], 'results':[],
            'quote_manifest_sha256':QUOTES, 'entry_depth_manifest_sha256':DEPTH,
            'issuer_filter_manifest_sha256':sha256(issuer_raw).hexdigest(),
            'mark_sha256':mark_sha, 'funding_sha256':funding_sha, 'agg_trades_sha256':trades_sha,
            'trade_archive_sha256':archive[key]['sha256'],
            'sushi_rules':rules,
            'selection':[enter, repeat, leave], 'sushi_tickers':handoff.ticks, 'sushi_sizing':handoff.sizing,
            'prior_axs_exit':parent.orders[-1], 'sushi_orders':handoff.orders,
            'sushi_same_symbol_reversal':{'entry_reference_ticker':'1.814','next_rank_reference':'1.817','triggered':False},
            'sushi_take_profit':{'signed_intrabar_trade_upper_bound':bound,
                                 'threshold_price':opening['price']*(1+D(str(defaults['stopSurplus']))/100),'triggered':False},
            'sushi_summary':{'gross_usdt':closing['gross_usdt'], 'fees_usdt':opening['fee_usdt']+closing['fee_usdt'],
                             'funding_usdt':0, 'net_usdt':parent.wallet-cash_before, 'end_usdt':parent.wallet,
                             'complete_mark_bars':len(selected), **mark_drawdown(points)},
            'combined_net_usdt':parent.wallet-D(1000), 'terminal_axs_quantity':parent.quantity,
            'terminal_sushi_quantity':handoff.quantity, 'next_selection':'AXS_USDT', 'whole_strategy_ends_here':False}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--research-root', required=True, type=Path)
    parser.add_argument('--issuer', required=True, type=Path)
    args = parser.parse_args()
    previous = args.research_root / 'round113/ghost-next/verify_ghost4547_reversal.py'
    content = previous.read_bytes()
    assert sha256(content).hexdigest() == PREVIOUS
    source = content.decode().replace('\r\n', '\n')
    marker = '    try:\n        run_decision(rotation)'
    assert source.count(marker) == 1
    end = ('    return extend_source(adapter,modules,state,run_decision,ranks,old,exact,base,defaults,\n'
           '                         extended_args,bbo_at,mark_drawdown)\n')
    scope = {'__file__':str(previous), '__name__':'baseline_round113', 'extend_source':extend_source, 'extended_args':args}
    exec(compile(source.split(marker)[0]+end, previous.name, 'exec'), scope)
    sys.argv = [str(previous), '--repo', str(args.repo), '--research-root', str(args.research_root)]
    report = scope['main']()
    output = Path(__file__).with_name('fmz-native-round114-4547-sushi-rotation.json')
    payload = (json.dumps(report, default=str, indent=2, ensure_ascii=False)+'\n').encode()
    output.write_bytes(payload)
    print(output.name, sha256(payload).hexdigest(), json.dumps(report['sushi_summary'], default=str))


if __name__ == '__main__':
    main()
