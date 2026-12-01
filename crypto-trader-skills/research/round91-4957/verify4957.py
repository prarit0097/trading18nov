"""Reconcile the full public author BTC report and price its fixed signal path."""

from bisect import bisect_right
from collections import Counter
import csv
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
HOUR = 3_600_000
SEED = D(1_000_000)
FEE = D('.0005')
TICK = D('.1')


def digest(name):
    return sha256((ROOT/name).read_bytes()).hexdigest()


def load(name):
    return json.loads((ROOT/name).read_bytes(),parse_float=D)


def author():
    path = 'tradingview-author.html'
    assert digest(path) == 'eb8aaf498e2c5e9a0fd32c8a282c8b84947d4af0dc12bfb7b9803c1f54a321ef'
    soup = BeautifulSoup((ROOT/path).read_text(encoding='utf8'),'html.parser')
    [idea] = [v['ssrIdeaData'] for n in soup.select('script[type="application/prs.init-data+json"]')
              for v in json.loads(n.string or n.get_text()).values() if isinstance(v,dict) and 'ssrIdeaData' in v]
    assert idea['uuid']=='4HXzjfjl' and idea['symbol']['pro_symbol']=='BINANCE:BTCUSDT.P'
    chart=json.loads(idea['content'],parse_float=D)
    sources=[s for pane in chart['panes'] for s in pane['sources']]
    market=next(s for s in sources if s['type']=='MainSeries')
    strategy=next(s for s in sources if s['type']=='StudyStrategy')
    assert market['state']['interval']=='60'
    assert market['symbolInfo']['currency_code']=='USDT' and market['symbolInfo']['pricescale']==10
    inputs=strategy['state']['inputs']
    expected={6:4, 7:1, 8:'CRYPTOCAP:TOTAL2', 9:'120', 14:0, 15:'percent_of_equity', 16:100,
              17:SEED, 19:0, 20:'percent', 21:0, 22:False}
    assert all(inputs[f'in_{k}']==v for k,v in expected.items())
    response=load('tradingview-source-response.json')
    assert response['scriptAccess']=='open_no_auth' and response['version']=='1.0'
    code=response['source'].strip()
    source_hash=sha256(response['source'].encode()).hexdigest()
    assert source_hash=='590383494efdc46ae4cfab1b51f639d2698d4611e4b0b9732953ef06a4342100'
    raw=(ROOT/'4957.md').read_text(encoding='utf8')
    assert digest('4957.md')=='df33a6ce2ba1b7113244125800abe0dd064bf94b49121effdf22f78d8cdfc0fd'
    fmz=re.search(r'(?ms)^```\s*pinescript[^\n]*\n(.*?)^```',raw)[1]
    fmz=re.sub(r'(?ms)^/\*backtest.*?^\*/\s*','',fmz).strip()
    assert [s.strip() for s in code.splitlines()]==[s.strip() for s in fmz.splitlines()]
    return strategy['data']['reportData'], {'html_sha256':digest(path), 'pine_source_sha256':source_hash,
                'pine_response_sha256':digest('tradingview-source-response.json'),'fmz_export_sha256':digest('4957.md'),
                'saved_chart':'BINANCE:BTCUSDT.P 1h (displayed as BTCUSDTPERP)','reference':'CRYPTOCAP:TOTAL2 2h'}, strategy['data']['data']


def archives(file='verified-archive4957.json', count=89):
    receipts=load(file)
    assert len(receipts)==count
    data={key:{} for key in ('trade','funding','mark')}
    for item in receipts:
        assert digest(item['file'])==item['sha256']
        with ZipFile(ROOT/item['file']) as z, io.TextIOWrapper(z.open(z.namelist()[0]),encoding='ascii') as stream:
            for row in csv.reader(stream):
                if not row[0].isdigit():
                    continue
                stamp=int(row[0]); kind=item['kind']
                assert stamp not in data[kind]
                data[kind][stamp]=D(row[2]) if kind=='funding' else (D(row[1]),D(row[4]))
    return data,receipts


def native_order_check(r, tape):
    trades=r['trades']; orders=r['filledOrders']; perf=r['performance']['all']
    assert len(trades)==len(orders)==6082 and len(r['equity'])==6081
    assert perf['totalTrades']==6081 and perf['totalOpenTrades']==1 and perf['commissionPaid']==0
    raw=[]; prior=None; max_pf_gap=D(0); max_cum_gap=D(0); equity=SEED
    error_bins=Counter()
    alternate=[]
    for i,(leg,order) in enumerate(zip(trades,orders,strict=True)):
        entry,exit=leg['e'],leg['x']; qty=leg['q']; up=entry['tp']=='le'
        assert (entry['tp'],exit['tp'])==(('le','lx') if up else ('se','sx'))
        assert entry['tm'] in tape and entry['tm']<exit['tm'] and qty>0
        assert order['b']==up and order['e'] is True and order['tp']=='MARKET' and order['tm']==i
        assert order['p']==entry['p'] and order['q']==qty+(prior['q'] if prior else 0)
        if prior is not None:
            assert prior['x']['tm']==entry['tm'] and prior['x']['p']==entry['p']
            assert prior['e']['tp']!=entry['tp']
        prior=leg
        market=tape[entry['tm']][0]
        if market==order['p']:
            error_bins['exact']+=1
        elif market.quantize(TICK,rounding=ROUND_HALF_UP)==order['p']:
            error_bins['exact_after_rounding']+=1
        else:
            error_bins['within_one_tick_boundary']+=1
            assert abs(market-order['p'])<=TICK
            alternate.append({'date':entry['tm'],'venue_price':market,'author_price':order['p']})
        side=1 if up else -1
        if i==6081:
            assert exit['c']==''
            ending={'entry':entry['tm'],'direction':side,'author_qty':qty,'entry_price':entry['p'],
                    'report_terminal_valuation':exit['p'],'report_terminal_time':exit['tm']}
            break
        pn=(exit['p']-entry['p'])*qty*side
        max_pf_gap=max(max_pf_gap,abs(pn-leg['pf']))
        record={'entry':entry['tm'],'exit':exit['tm'],'direction':side,'quantity':qty,
                'author_entry':D(entry['p']),'author_exit':D(exit['p']),'before':equity,'gross':pn}
        equity += pn
        max_cum_gap=max(max_cum_gap,abs(r['equity'][i]-equity))
        raw.append(record)
    assert max_pf_gap<D('.03') and max_cum_gap<D('.25')
    assert abs(equity-SEED-perf['netProfit'])<D('.000001')
    assert sum(x['gross']>0 for x in raw)==perf['numberOfWiningTrades']==3456
    return raw,ending,{'fills':len(orders),'closed':len(raw),'price_tolerance':dict(error_bins),
                        'separate_within_tick_cases':alternate,'max_display_rounding_per_lot':max_pf_gap,
                        'max_display_rounding_equity':max_cum_gap,'total_report_closed_gross':perf['netProfit']}


def maximum_drawdown(values):
    high=balance=SEED
    large,peak_relative=D(0),D(0)
    for value in values:
        balance+=value
        high=max(high,balance)
        decline=high-balance
        large=max(large,decline)
        peak_relative=max(peak_relative,decline/high)
    return large,peak_relative


def settle(positions, market, fee, apply_funding, resize, use_venue_open):
    balance=SEED
    rows=[]
    times=sorted(market['funding'])
    first_below_zero=None
    settlements=0
    for index,lot in enumerate(positions,1):
        t1,t2=lot['entry'],lot['exit']
        if use_venue_open:
            p1,p2 = (market['trade'][t][0] for t in (t1,t2))
        else:
            p1,p2 = lot['author_entry'],lot['author_exit']
        qty=lot['quantity']*balance/lot['before'] if resize else lot['quantity']
        assert qty>0
        gross=(p2-p1)*qty*lot['direction']
        fees=(p1+p2)*qty*fee
        first,last=bisect_right(times,t1),bisect_right(times,t2)
        events=times[first:last] if apply_funding else []
        settlements+=len(events)
        funding=-qty*lot['direction']*sum((market['funding'][t]*market['mark'][t//HOUR*HOUR][0] for t in events),D(0))
        net=gross-fees+funding
        balance+=net
        if balance<0 and first_below_zero is None:
            first_below_zero=index
        rows.append((gross,fees,gross-fees,funding,net))
    gross,fees,after,funding,net=(sum(r[i] for r in rows) for i in range(5))
    gdd,fd,nd=(maximum_drawdown(r[i] for r in rows) for i in (0,2,4))
    return {'gross':gross,'fees':fees,'after_fees':after,'funding':funding,'net':net,
            'gross_wins':sum(r[0]>0 for r in rows),'fee_wins':sum(r[2]>0 for r in rows),'net_wins':sum(r[4]>0 for r in rows),
            'gross_dd':gdd[0],'fee_dd':fd[0],'net_dd':nd[0],'net_dd_pct':nd[0]/SEED,'net_dd_peak_fraction':nd[1],
            'first_closed_equity_below_zero':first_below_zero,'allocated_funding_events':settlements}


def wilder_rsi(closes):
    previous=None
    gain=loss=D(0)
    increments=0
    result={}
    for stamp,price in sorted(closes.items()):
        if previous is not None:
            rise=max(price-previous,D(0))
            fall=max(previous-price,D(0))
            if increments<4:
                gain+=rise/4
                loss+=fall/4
            else:
                gain=(gain*3+rise)/4
                loss=(loss*3+fall)/4
            increments+=1
            if increments>=4:
                result[stamp]=100*gain/(gain+loss) if gain+loss else D(50)
        previous=price
    return result


def crossings(values):
    return [(stamp+HOUR,1 if value>1 else -1)
            for (_,prior),(stamp,value) in zip(values,values[1:])
            if value>1>=prior or value<1<=prior]


def transfer_4957(native_positions, btc, archive_plots):
    market, manifests=archives('verified-eth-archive4957.json',6)
    samples=[(x['value'][0]*1000,x['value'][1]) for x in archive_plots]
    assert len(samples)==300 and all(t2-t1==HOUR for (t1,_),(t2,_) in zip(samples,samples[1:]))
    native_orders=[(r['entry'],r['direction']) for r in native_positions
                   if samples[0][0]+HOUR<r['entry']<=samples[-1][0]+HOUR]
    assert crossings(samples)==native_orders and len(native_orders)==87
    btc_rsi=wilder_rsi({t:c for t,(_,c) in btc['trade'].items()})
    eth_rsi=wilder_rsi({t:c for t,(_,c) in market['trade'].items()})
    inferred=[(t,v*btc_rsi[t]) for t,v in samples]
    assert all(0<=v<=100 for _,v in inferred)
    same_period=[abs(v2-v1) for (t1,v1),(t2,v2) in zip(inferred,inferred[1:]) if t1//(2*HOUR)==t2//(2*HOUR)]
    assert len(same_period)==149 and max(same_period)<D('0.000000001')
    available={}
    causal=[]
    for t,v in inferred:
        first_known=available.setdefault(t//(2*HOUR),v)
        causal.append((t,first_known/eth_rsi[t]))
    trade_times=crossings(causal)
    assert trade_times==crossings([(t,v/eth_rsi[t]) for t,v in inferred])
    assert all(crossings(causal[:n])==[(t,d) for t,d in trade_times if t<=causal[n-1][0]+HOUR]
               for n in (29,70,126,171,221,270,299))
    boundary=samples[-1][0]+HOUR
    executable=[(t,d) for t,d in trade_times if t<boundary]
    before=SEED
    positions=[]
    for (start,side),(end,other) in zip(executable,executable[1:]):
        assert side != other
        p1=market['trade'][start][0]
        p2=market['trade'][end][0]
        qty=before/market['trade'][start-HOUR][1]
        gross=(p2-p1)*qty*side
        positions.append({'entry':start,'exit':end,'direction':side,'quantity':qty,
                          'author_entry':p1,'author_exit':p2,'before':before,'gross':gross})
        before+=gross
    model=settle(positions,market,FEE,True,True,False)
    after=SEED+model['net']
    start,side=executable[-1]
    final_size=after/market['trade'][start-HOUR][1]
    p1=market['trade'][start][0]
    mark=market['trade'][boundary][0]
    terminal={'entry':start,'direction':side,'quantity':final_size,'entry_price':p1,'valuation':mark,
              'gross_mark':final_size*side*(mark-p1),'entry_fee':final_size*p1*FEE,
              'end_boundary_signal_unfilled': any(t==boundary for t,d in trade_times)}
    return model, {'period_epoch_ms':[samples[0][0],boundary],'archived_chart_samples':len(samples),
        'btc_published_order_witnesses':len(native_orders),'same_2h_pairs':len(same_period),
        'maximum_paired_rsi_difference':max(same_period),'verified_causal_prefixes':7,
        'eligible_model_orders':len(executable),'closed_positions':len(positions),'open_position':terminal,
        'input_sources':manifests,'zero_cost':settle(positions,market,D(0),False,True,False),
        'sizing':'Per-order unit size uses prior confirmed hour close and 100% of available model equity. Continuous sizing, without borrowing or margin-call simulation.',
        'signal':'Estimate the confirmed market-index RSI from the public author RSI ratio and independently reconstructed BTC RSI. Verify each original crossover over this visible span, confirm the estimated numerator is constant across both hours of each accessible reference interval, and reuse the first available value for the ETH calculation.'}


def workbook_row(model, symbol, period, trades):
    row={k:float(v) if isinstance(v,D) else v for k,v in model.items()
         if k not in ('net_dd_peak_fraction','first_closed_equity_below_zero','allocated_funding_events')}
    row.update({'id':4957,'market':symbol,'currency':'USDT','group':'TradingView / RSI versus TOTAL2',
                'period':period,'exit':'Next 1h crossover reversal','interval':'1h',
                'archive_interval':'1h','order_family':'Market reversal','pine_source_version':5,
                'trades':trades,'unsettled':1,'execution':0})
    return row


def main():
    publisher,source,plots=author()
    market,manifest=archives()
    positions,ending,proof=native_order_check(publisher,market['trade'])
    controls={
        'author_zero_fee_reconstruction': settle(positions,market,D(0),False,True,False),
        'fixed_author_sizes_standard_costs': settle(positions,market,FEE,True,False,False),
        'cost_scaled_author_sizes_standard_costs': settle(positions,market,FEE,True,True,False),
        'cost_scaled_actual_archive_open_standard_costs': settle(positions,market,FEE,True,True,True),
        'cost_scaled_author_sizes_2bp': settle(positions,market,D('.0002'),True,True,False),
    }
    assert abs(controls['author_zero_fee_reconstruction']['gross']-proof['total_report_closed_gross'])<D('.000001')
    full_turnover=sum(D(order['p'])*order['q'] for order in publisher['filledOrders'])
    final_open_turnover=ending['author_qty']*ending['entry_price']
    assert (full_turnover-final_open_turnover)*FEE==controls['fixed_author_sizes_standard_costs']['fees']
    model=controls['cost_scaled_author_sizes_standard_costs']
    expected_settlements=sum(positions[0]['entry']<t<=positions[-1]['exit'] for t in market['funding'])
    assert model['allocated_funding_events']==expected_settlements
    ending_native_equity=positions[-1]['before']+positions[-1]['gross']
    terminal_qty=ending['author_qty']*(SEED+model['net'])/ending_native_equity
    terminal_gross=terminal_qty*ending['direction']*(ending['report_terminal_valuation']-ending['entry_price'])
    ending.update({'cost_scaled_qty':terminal_qty, 'cost_scaled_mark_gross':terminal_gross,
                   'cost_scaled_entry_fee':terminal_qty*ending['entry_price']*FEE})
    alt,transfer=transfer_4957([*positions,ending],market,plots)
    row=workbook_row(model,'BTCUSDT','2020-01-01–2022-04-20 UTC',len(positions))
    alt_row=workbook_row(alt,'ETHUSDT','2022-04-07–2022-04-20 UTC',transfer['closed_positions'])
    output={
        'coverage':[[4957,'Tested · exact author BTC orders with modeled historical costs',
            'All 6,082 BTC author fills match official opens within one chart tick. The full BTC signal path is repriced with fees, funding and scaled sizing. A separate ETH transfer uses the confirmed index RSI recovered from 300 visible chart points with 87 BTC reversal matches. The FMZ saved run and long ETH span remain unmeasured.']],
        'results':[row,alt_row], 'source':source, 'author_order_and_cash_proof':proof, 'controls':controls,
        'partial_ethereum_transfer':dict(transfer,modeled_economics=alt),
        'scope':{'live_commands':'Historical research. No exchange account or trade execution is used.',
                 'signal_profile':'The entire signal sequence is the original public author simulation. No attempt is made to reconstruct the proprietary TOTAL2 input from a proxy. The identical FMZ Pine rule body is verified and the FMZ dated configuration remains distinct.',
                 'cost_model':'Model 0.05% taker fee on both legs. Raw official funding timestamp at a simultaneous fill boundary is attributed to the ending position. Each published rate is priced at the archived hourly mark open. Use the corresponding author sizes scaled by adjusted prior closing cash versus the original prior closing cash. Preserve all fill times, side and native simulator prices. Also report a raw archival price substitution and fixed-size overlay.',
                 'position':ending,'settlement':'Closed-lot drawdown excludes the final open short. Same-order reversal has one closing leg and one opening leg. The cost overlay freezes the author signal path and assumes continuous sizing, with no native margin calls, order rejection, slippage or minimum size.'},
        'public_input_archives':manifest,
    }
    target=ROOT/'fmz-native-round91-4957-full-author-ledger.json'
    target.write_text(json.dumps(output,ensure_ascii=False,default=str,indent=2)+'\n',encoding='utf8',newline='\n')
    print(proof['price_tolerance'])
    for name,result in controls.items():
        print(name,{k:result[k] for k in ('gross','fees','funding','net','net_wins','net_dd','net_dd_peak_fraction')})
    print('separate ETH transfer',alt_row)
    print(digest(target.name))


if __name__=='__main__':
    main()
