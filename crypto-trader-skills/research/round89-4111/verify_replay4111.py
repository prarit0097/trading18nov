"""Independently reconcile Drexel's scoped order sequence and historical costs."""

import csv
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
STAGE = ROOT.parents[1] / 'round87' / 'drexel4111'
sys.path.insert(0, str(STAGE))
from stage4111 import H4, START, STOP, digest, market

CAP = D(50000)
FEE = D('.0005')
HOUR = H4 // 4
FUND_PERIOD = 8*HOUR
ARCHIVE = 'https://data.binance.vision/data/futures/um/monthly'


def compare(a,b):
    assert abs(D(a)-D(b)) < D('0.0000001'), (a,b)


def official_cost_inputs(symbol):
    costs = {}
    marks = {}
    manifest = []
    for month in ('2023-11','2023-12'):
        for family, dest, name, clock, field, interval in (
            ('fundingRate', costs, f'{symbol}-fundingRate-{month}.zip', 'calc_time', 'last_funding_rate', ''),
            ('markPriceKlines', marks, f'{symbol}-mark-1h-{month}.zip', 'open_time', 'open', '/1h'),
        ):
            file = STAGE / name
            expected, remote_name = file.with_suffix('.zip.CHECKSUM').read_text().split()
            assert digest(file)==expected
            url=f'{ARCHIVE}/{family}/{symbol}{interval}/{remote_name}'
            with ZipFile(file) as archive, io.TextIOWrapper(archive.open(archive.namelist()[0]),encoding='ascii') as stream:
                rows = list(csv.DictReader(stream))
            assert not ({int(r[clock]) for r in rows} & dest.keys())
            dest.update({int(r[clock]):D(r[field]) for r in rows})
            manifest.append({'url':url,'local_name':name,'sha256':expected,'count':len(rows)})
    funding = {}
    for event, rate in costs.items():
        if not START <= event < STOP:
            continue
        nominal = ((event+HOUR//2)//FUND_PERIOD)*FUND_PERIOD
        assert 0 <= event-nominal <= 10 and nominal not in funding
        funding[nominal] = {'raw_timestamp':event,'rate':rate,'archived_hour_open':marks[nominal]}
    assert len(funding)==90
    return funding, manifest


def transitions(candles, gates):
    direction = 0
    qty = D(1)
    entry = None
    closed = []
    for i, (candle, signal) in enumerate(zip(candles[1:],gates[:-1],strict=True),1):
        stamp = candle[0]
        price = D(candle[1])
        assert stamp == signal[0] + H4
        buy, sell = signal[1:3]
        if direction==0:
            assert i==1 and buy and not sell
            next_direction=1
        elif direction==1 and sell:
            assert buy
            next_direction=-1
        elif direction==-1 and buy:
            assert not sell
            next_direction=1
        else:
            continue
        if entry is not None:
            closed.append(dict(entry,exit_index=i,exit=stamp,exit_price=price))
        direction=next_direction
        entry={'entry_index':i,'entry':stamp,'entry_price':price,'direction':direction,'quantity':qty}
    assert entry is not None and entry['direction']==1
    return closed,entry


def funding_for(trade, event_map, use_nominal=False, post_boundary=False):
    start = trade['entry']; end = trade['exit']
    result = []
    for nominal, values in sorted(event_map.items()):
        stamp = nominal if use_nominal else values['raw_timestamp']
        active = (start <= stamp < end) if post_boundary else (start < stamp <= end)
        if active:
            result.append(dict(values,nominal=nominal,pnl=-D(trade['direction'])*values['rate']*values['archived_hour_open']))
    return result


def drawdown(amounts):
    peak=running=down=D(0)
    for x in amounts:
        running+=x
        peak=max(peak,running)
        down=max(down,peak-running)
    return down


def reconcile(symbol, active, sample):
    candles=active['chart']
    closed, terminal=transitions(candles,active['policies']['confirmed'])
    b=sample['backtest']
    assert sample['openCount']==1 and b['marginCalls']==0
    assert b['barsProcessed']==180 and len(b['closedTrades'])==len(closed)
    quarter={x[0]:x[1] for x in market(symbol,'15m')[0]}
    minute={x[0]:x[1] for x in market(symbol,'1m')[0]}
    funds, manifest = official_cost_inputs(symbol)
    total_after = D(0)
    for plan, broker in zip(closed,b['closedTrades'],strict=True):
        start, end = plan['entry'],plan['exit']
        assert start==broker['entryTime'] and end==broker['exitTime']
        assert plan['entry_index']==broker['entryBar'] and plan['exit_index']==broker['exitBar']
        assert broker['dir']==plan['direction'] and broker['qty']==1
        assert broker['entryId']==('Long' if plan['direction']==1 else 'Short')
        assert plan['entry_price']==D(broker['entryPrice'])==quarter[start]==minute[start]
        assert plan['exit_price']==D(broker['exitPrice'])==quarter[end]==minute[end]
        plan['funding_detail']=funding_for(plan,funds)
        plan['funding']=sum((x['pnl'] for x in plan['funding_detail']),D(0))
        plan['gross']=D(plan['direction'])*(plan['exit_price']-plan['entry_price'])
        plan['fee']=FEE*(plan['entry_price']+plan['exit_price'])
        plan['after_fees']=plan['gross']-plan['fee']
        plan['net']=plan['after_fees']+plan['funding']
        total_after += plan['after_fees']
        compare(plan['fee'],broker['commission'])
        compare(plan['after_fees'],broker['profit'])
        compare(total_after,broker['cumProfit'])
    assert terminal['entry_price']==quarter[terminal['entry']]==minute[terminal['entry']]
    terminal['exit']=STOP
    terminal['funding_detail']=funding_for(terminal,funds)
    terminal['funding']=sum((x['pnl'] for x in terminal['funding_detail']),D(0))
    terminal['mark_reference']=D(candles[-1][4])
    terminal['gross_mark']=terminal['mark_reference']-terminal['entry_price']
    terminal['entry_fee']=terminal['entry_price']*FEE
    terminal['net_mark_after_opening_fee']=terminal['gross_mark']+terminal['funding']-terminal['entry_fee']
    compare(sum(t['fee'] for t in closed)+terminal['entry_fee'],b['totalCommission'])
    compare(total_after-terminal['entry_fee'],b['netProfit'])
    for cohort in (*closed,terminal):
        assert cohort['entry_price'] < CAP
    marked_curve=[]
    for c in candles:
        end = c[0]+H4
        equity = CAP
        for trade in (*closed,terminal):
            if trade['entry']>=end:
                continue
            funding_now=sum((e['pnl'] for e in trade['funding_detail'] if e['raw_timestamp']<=end),D(0))
            if trade['exit']<end:
                equity += trade['after_fees']+funding_now
            else:
                equity += D(trade['direction'])*(D(c[4])-trade['entry_price'])-trade['entry_price']*FEE+funding_now
        marked_curve.append(equity)
    expected=CAP+sum(t['net'] for t in closed)+terminal['net_mark_after_opening_fee']
    compare(expected,marked_curve[-1])
    values={k:[x[k] for x in closed] for k in ('gross','fee','after_fees','funding','net')}
    totals={k:sum(v,D(0)) for k,v in values.items()}
    dd={k:drawdown(values[k]) for k in ('gross','after_fees','net')}
    result={'id':4111,'market':symbol,'currency':'USDT','group':'FMZ Pine / Drexel confirmed daily extrema',
            'period':'2023-11-10–2023-12-10 UTC','exit':'Source market close or reversal at next 4h open',
            'interval':'4h','archive_interval':'15m + 1m','pine_source_version':2,'order_family':'Market reversal',
            'repairs':'Last confirmed UTC daily high and low on each 4h close',
            'trades':len(closed),'unsettled':1,'execution':0,'gross':float(totals['gross']),'fees':float(totals['fee']),
            'after_fees':float(totals['after_fees']),'funding':float(totals['funding']),'net':float(totals['net']),
            'gross_wins':sum(x>0 for x in values['gross']),'fee_wins':sum(x>0 for x in values['after_fees']),
            'net_wins':sum(x>0 for x in values['net']),'gross_dd':float(dd['gross']),
            'fee_dd':float(dd['after_fees']),'net_dd':float(dd['net']),'net_dd_pct':float(dd['net']/CAP),
            'realized_gross':float(totals['gross']),'realized_after_fees':float(totals['after_fees']),
            'realized_net':float(totals['net'])}
    slippage={str(bp):str(totals['net']-D(bp)/10000*sum(t['entry_price']+t['exit_price'] for t in closed))
              for bp in (1,5)}
    return result, {'closed':closed, 'terminal_mark':terminal, 'cost_inputs':manifest, 'marked_close_drawdown':
        max(max(marked_curve[:i+1])-v for i,v in enumerate(marked_curve)), 'next_open_additive_slippage_bp':slippage,
        'nominal_boundary_funding_sensitivity':{
            mode:sum((x['pnl'] for t in closed for x in funding_for(t,funds,True,post)),D(0))
            for mode,post in [('pre_fill',False),('post_fill',True)]}}


def main():
    input_file=ROOT/'drexel4111-replay-inputs.json'
    inputs=json.loads(input_file.read_bytes())
    receipt=ROOT/'drexel4111-broker-receipt.json'
    assert receipt.read_bytes()==(ROOT/'drexel4111-broker-repeat.json').read_bytes()
    actual=json.loads(receipt.read_bytes(),parse_float=D)
    assert actual['inputSha256']==digest(input_file)
    assert actual['options']['initialCapital']==CAP and actual['options']['commissionValue']/100==FEE
    cases={}
    results=[]
    for symbol, in_market in inputs['markets'].items():
        candidates={r['policy']:r for r in actual['results'] if r['market']==symbol}
        row,meta=reconcile(symbol,in_market,candidates['confirmed'])
        results.append(row)
        meta['archives']=in_market['archive_receipts']
        meta['timing_controls']=[{'policy':p,'closed_lots':len(c['backtest']['closedTrades']),
            'margin_calls':c['backtest']['marginCalls'],'engine_net_before_historical_funding':c['backtest']['netProfit'],
            'open_lots':c['openCount']} for p,c in candidates.items()]
        cases[symbol]=meta
        print(symbol,row['trades'],row['net_wins'],row['net'],row['net_dd'],meta['next_open_additive_slippage_bp'])
    observations=json.loads((ROOT/'native-arrows4111.json').read_bytes())
    report={'coverage':[[4111,'Tested · Drexel confirmed-extrema historical replay',
        'The pinned FMZ order rules use bounded confirmed daily highs and lows on 4h bars. Both broker backends and an independent ledger match 30 closed BTC/ETH lots against 1m and 15m opens. Native decision and fill sequencing still differ from the portable scope.']],
        'results':results,'source':inputs['source'],'original_chart':inputs['original_chart'],
        'input_sha256':digest(input_file),'broker_receipt_sha256':digest(receipt),'native_raster':observations,
        'scope':{'public_chart':'4h and 15m FMZ export. Original unmodified legacy Pine v2 daily merge may access final day extremes ahead of time.',
            'causal_replay':'Use last complete 15m/30m/60m/120m/240m groups and most recent confirmed UTC daily high and low at each 4h close. Next 4h open execution and 0.05% fee per side on both assets. One unit modeled on each market. Prior warmup gated; six verified prefixes per market.',
            'funding':'Official published rates with the corresponding official hourly mark open as a price proxy. Exact time equality accrues to the prior position. Show two nominal-boundary assignments independently.',
            'native_limit':'Native FMZ original fee settings, strategy callback clocks and trade-by-trade order sequence remain unverified. The issuer screenshot shows 352 events. Raster witnesses support more active short annotations than any tested projected daily gate policy.'},
        'cases':cases}
    path=ROOT/'fmz-round89-4111-confirmed-extrema.json'
    path.write_text(json.dumps(report,default=str,indent=2)+'\n',encoding='utf8',newline='\n')
    print(digest(path))


if __name__=='__main__':
    main()
