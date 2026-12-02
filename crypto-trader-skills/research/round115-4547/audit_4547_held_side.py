"""Replay original selection with held-side inheritance through the SUSHI round trip."""
from argparse import ArgumentParser
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json
import sys

R113 = '1fb6025a25c25cd76debf72e4c60ba49167f0e29656236d48df076567ac4c9fb'
R114 = '7b6c069bca16ea57f5f01a5b042c408e981cb3c2910a8767eb420289b0a33651'
REVERSAL_DEPTH = 'cfd7b717111196b9f22a31f367802561d2f249f2a79b616a06b4c0007fc9ebcd'
DAY = 1654041600000


def read_pinned(path, expected):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected, path.name
    return raw.decode().replace('\r\n', '\n')


def replace(source, before, after):
    assert source.count(before) == 1, before
    return source.replace(before, after)


class StatefulSelector:
    def __init__(self):
        self.data = None
        self.trace = []

    def run(self, cached, modules, state, exact, base, archive):
        service = modules[4548]
        symbols = modules[4547]['SYMBOLS']
        if self.data is None:
            assert len(symbols) == 51
            self.data, times = exact.market_set(base, archive, '15m', ('2022-05','2022-06'), symbols, 900_000)
            self.clocks = {clock:index for index,clock in enumerate(times)}
        index = self.clocks[cached['bar_open_ms']]
        service['RECORDS'] = {symbol:self.data[symbol][index-168:index+1] for symbol in symbols}
        assert all(len(window)==169 and window[0]['Trades']>0 and window[-1]['Trades']>0
                   for window in service['RECORDS'].values())
        state['symbols'] = symbols
        before = service['exchange'].GetPosition()
        old_direction_reference = [state.get('oldClose'), state.get('oldBfOpen')]
        service['GetMaxSymbolService']()
        choice = state['symbolRecord']
        assert all(choice[key]==cached[key] for key in ('symbol','initPrice','close','chg'))
        self.trace.append({'decision_bar_open_ms':cached['bar_open_ms'], 'winner':choice['symbol'],
                           'held_position':[(p.Info.symbol,p.Info.positionAmt) for p in before],
                           'flat_fixture_side':cached['side'], 'original_stateful_side':choice['side'],
                           'new_reference':[choice['close'],choice['initPrice']],
                           'old_reference':old_direction_reference, 'init_price_before':state.get('initPrice')})
        return choice


def complete_handoff(handoff, parent, modules, state, run_decision, ranks, defaults, bound,
                     stop_exception, old, args, mark_drawdown, trace, rules, archive_sha):
    service = modules[4548]
    enter, repeat, leave = ranks[6:9]
    run_decision(enter)
    assert state['initPrice']==1.814 and state['initSide']==0 and handoff.quantity<0
    assert len(handoff.orders)==1 and handoff.orders[0]['price']==D('1.814')
    assert parent.orders[-1]['wallet_after']==D('986.6709')
    assert handoff.orders[0]['arrival_ms']-parent.orders[-1]['arrival_ms']==40
    short_best = D('1.801')
    handoff.upper_bound = short_best
    service['StopSurplusService']()
    assert len(handoff.orders)==1 and service['FLAGE']==0
    handoff.upper_bound = None
    run_decision(repeat)
    assert state['initPrice']==1.814 and state['initSide']==1 and handoff.quantity>0
    assert len(handoff.orders)==3
    handoff.upper_bound = bound
    service['StopSurplusService']()
    assert len(handoff.orders)==3 and service['FLAGE']==0
    handoff.upper_bound = None
    try:
        run_decision(leave)
    except stop_exception:
        pass
    else:
        raise AssertionError('Expected return to AXS after closing SUSHI')
    short_open, short_close, long_open, long_close = handoff.orders
    assert [row['direction'] for row in handoff.orders]==['sell','closesell','buy','closebuy']
    assert [row['sushi_after'] for row in handoff.orders]==[-269,0,269,0]
    assert [row['price'] for row in handoff.orders]==[D('1.814'),D('1.805'),D('1.805'),D('1.831')]
    assert trace[6]['held_position']==[('AXSUSDT','-21.0')] and trace[6]['original_stateful_side']==0
    assert trace[7]['held_position']==[('SUSHIUSDT','-269.0')] and trace[7]['original_stateful_side']==1
    assert trace[8]['original_stateful_side']==1
    assert [order['direction'] for order in parent.orders]==['buy','closebuy','sell','closesell']
    assert handoff.quantity==parent.quantity==0
    fee = sum(order['fee_usdt'] for order in handoff.orders)
    net = parent.wallet-parent.orders[-1]['wallet_after']
    assert net==D('8.6343620') and parent.wallet==D('995.3052620')

    marks, mark_hash = old.signed_rows(args.issuer,'mark-file.body','mark-checksum.body','SUSHIUSDT-1m-2022-06-01.zip')
    funding, funding_hash = old.signed_rows(args.issuer,'funding-file.body','funding-checksum.body','SUSHIUSDT-fundingRate-2022-06.zip')
    assert not any(short_open['arrival_ms']<=int(row[0])<=long_close['arrival_ms'] for row in funding)
    points = [(short_open['submitted_ms'],parent.orders[-1]['wallet_after'])]
    legs = []
    for opening,closing in ((short_open,short_close),(long_open,long_close)):
        rows = [r for r in marks if opening['arrival_ms']<=int(r[0]) and int(r[6])+1<closing['arrival_ms']]
        points.append((opening['arrival_ms'],opening['wallet_after']))
        points.extend((int(r[6])+1,opening['wallet_after']+(D(r[4])-opening['price'])*opening['sushi_after']) for r in rows)
        points.append((closing['arrival_ms'],closing['wallet_after']))
        legs.append({'direction':opening['direction'],'net_usdt':closing['gross_usdt']-opening['fee_usdt']-closing['fee_usdt'],
                     'complete_mark_bars':len(rows)})
    for order in handoff.orders:
        row = next(r for r in marks if int(r[0])<=order['arrival_ms']<=int(r[6]))
        relative = max(abs(order['price']/D(row[i])-1) for i in (2,3))
        assert relative<min(record['market_take_bound'] for record in rules)
        order['maximum_arrival_minute_mark_displacement_fraction'] = relative
    return {'strategy_id':4547, 'coverage':[[4547,'Pending · stateful source direction corrected',
             'The held AXS short passes a short direction to SUSHI at 01:30. The original SUSHI branch reverses long at 01:45 and closes on rotating to AXS at 02:00. Both modeled assets are flat before the next AXS entry. Full session and BTC/ETH remain untested.']],
            'results':[], 'source_replay_hashes':[R113,R114], 'selector_trace':trace,
            'axs_orders':parent.orders, 'sushi_orders':handoff.orders, 'sushi_sizing':handoff.sizing,
            'sushi_tickers':handoff.ticks, 'sushi_reversal_depth_manifest_sha256':REVERSAL_DEPTH,
            'issuer_marks_sha256':mark_hash,'issuer_funding_sha256':funding_hash,'issuer_trade_archive_sha256':archive_sha,
            'sushi_stop_surplus_bounds':{'short_low':short_best,'short_trigger_at_or_below':short_open['price']*D('0.97'),
                                         'long_high':bound,'long_trigger_at_or_above':long_open['price']*D('1.03')},
            'sushi_legs':legs,'sushi_fee_usdt':fee,'sushi_funding_usdt':0,'sushi_net_usdt':net,
            'sushi_sampled_drawdown':mark_drawdown(points), 'final_equity_usdt':parent.wallet,
            'combined_net_usdt':parent.wallet-D(1000),'terminal_axs_quantity':parent.quantity,
            'terminal_sushi_quantity':handoff.quantity,'next_signal':'AXS_USDT long',
            'scope':'Conditional native-market backtest with 1,000 USDT starting cash, 15s scan clock, 40ms routing and 4bp taker fee. Stops before the next AXS buy. The existing Round114 SUSHI long-only diagnostic used a flat selector side and is superseded.'}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--research-root',type=Path,required=True)
    parser.add_argument('--issuer',type=Path,required=True)
    args = parser.parse_args()
    r113 = args.research_root/'round113/ghost-next/verify_ghost4547_reversal.py'
    r114 = args.research_root/'round114/ghost-qualification/verify_ghost4547_sushi.py'
    selector = StatefulSelector()
    source = read_pinned(r114,R114).split('    run_decision(enter)\n',1)[0]
    edits = (
        ('    depth = [row', "    depth_tape.update(read_feed(folder, 'sushi-reversal-depth-manifest.json', REVERSAL_DEPTH, old))\n    depth = [row"),
        ('len(self.orders) == 2', 'len(self.orders) == 4'),
        ('        def GetPosition(self):', '        def GetCurrency(self):\n            return self.symbol\n\n        def GetPosition(self):'),
        ("positionSide='LONG'", "positionSide=('LONG' if self.quantity>0 else 'SHORT')"),
        ('assert parent.now == DAY + 90*60_000 + 15_040', 'assert parent.now in (DAY+90*60_000+15_040,DAY+105*60_000+15_040)'),
        ("return self.submit(price, amount, 'buy')", 'return self.submit(price, amount, parent.direction)'),
        ("return self.submit(price, amount, 'closebuy')", 'return self.submit(price, amount, parent.direction)'),
        ("side = 'ask' if direction == 'buy' else 'bid'", "side = 'ask' if direction in ('buy','closesell') else 'bid'"),
        ("if direction == 'buy':", "if direction in ('buy','sell'):"),
        ('self.quantity, self.basis = quantity, price', "self.quantity, self.basis = (quantity if direction=='buy' else -quantity), price"),
        ('assert self.quantity == quantity', "assert self.quantity == (quantity if direction=='closebuy' else -quantity)"),
        ('pnl = (price-self.basis)*quantity', 'pnl = (price-self.basis)*self.quantity'),
    )
    for before,after in edits:
        source = replace(source,before,after)
    source += ('    return complete_handoff(handoff,parent,modules,state,run_decision,ranks,defaults,bound,\n'
               '                            BasketRotation,old,args,mark_drawdown,selector.trace,rules,archive[key]["sha256"])\n')
    helpers = {'__file__':str(r114),'__name__':'sushi_handoff','REVERSAL_DEPTH':REVERSAL_DEPTH,
               'complete_handoff':complete_handoff,'selector':selector}
    exec(compile(source,r114.name,'exec'),helpers)
    baseline = read_pinned(r113,R113)
    baseline = replace(baseline,'        def SetCurrency(self,symbol):',
                       '        def GetCurrency(self):\n            return "AXS_USDT"\n\n        def SetCurrency(self,symbol):')
    baseline = replace(baseline,'        state.update(isUpdate=1,symbolRecord=pick)',
                       '        state.update(isUpdate=1,symbolRecord=selector.run(pick,modules,state,exact,base,established))')
    marker = '    try:\n        run_decision(rotation)'
    assert baseline.count(marker)==1
    end = ('    return extend_source(adapter,modules,state,run_decision,ranks,old,exact,base,defaults,\n'
           '                         extended_args,bbo_at,mark_drawdown)\n')
    scope = {'__file__':str(r113),'__name__':'replay','extended_args':args,'selector':selector,
             'extend_source':helpers['extend_source']}
    exec(compile(baseline.split(marker)[0]+end,r113.name,'exec'),scope)
    sys.argv = [str(r113),'--repo',str(args.repo),'--research-root',str(args.research_root)]
    report = scope['main']()
    raw = (json.dumps(report,default=str,indent=2,ensure_ascii=False)+'\n').encode()
    path = Path(__file__).with_name('fmz-round115-4547-stateful-direction-correction.json')
    path.write_bytes(raw)
    print(path.name, sha256(raw).hexdigest(), report['sushi_net_usdt'], report['final_equity_usdt'])


if __name__ == '__main__':
    main()
