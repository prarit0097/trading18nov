"""Audit the portable replay against native-cadence bounds and public funding inputs."""
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
HOUR = 3_600_000
QUARTER = HOUR // 4
FEE = D('.00059')
CAPITAL = D(50000)
BASE_URL = 'https://data.binance.vision/data/futures/um/monthly'


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes(),parse_float=D)


def raw_file(market,kind):
    if kind=='fundingRate':
        name=f'{market}-fundingRate-2024-01.zip'
        url=f'{BASE_URL}/fundingRate/{market}/{name}'
    else:
        name=f'{market}-mark-1h-2024-01.zip'
        url=f'{BASE_URL}/markPriceKlines/{market}/1h/{market}-1h-2024-01.zip'
    path=ROOT/name
    expected,file=path.with_suffix('.zip.CHECKSUM').read_text().split()
    assert file==url.split('/')[-1] and checksum(path)==expected
    with ZipFile(path) as bundle:
        [member]=bundle.namelist()
        with io.TextIOWrapper(bundle.open(member),encoding='ascii') as src:
            rows=list(csv.DictReader(src))
    return rows,{'url':url,'sha256':expected,'count':len(rows)}


def near(x,y):
    assert abs(D(x)-D(y))<D('0.000001'),(x,y)


def dd(series):
    peak, path, result = D(0), D(0), D(0)
    for value in series:
        path += value
        peak = max(peak,path)
        result = max(result,peak-path)
    return result


def check_case(row,inputs,funding,marks):
    r=row['backtest']
    assert not row['openCount'] and not r['marginCalls']
    assert r['barMagnifier']['active'] and not r['barMagnifier']['fallbackBars']
    chart = inputs['chart_6h']
    q = {x[0]:tuple(map(D,x[1:5])) for x in inputs['quarter_bars']}
    weekly=inputs['weekly'][row['week']]
    expected = [w for w in weekly if w[0]+7*24*HOUR<=chart[-1][0]][-1]
    assert tuple(map(D,row['finalPlot']))==tuple(map(D,expected[2:4]))
    settled=[]
    running = D(0)
    prior_exit = 0
    for trade in r['closedTrades']:
        entered,exited=trade['entryTime'],trade['exitTime']
        assert prior_exit<=entered<exited and entered%(2*QUARTER)==0 and entered>=min(funding)
        assert trade['exitBar']==trade['entryBar']+1
        assert chart[trade['entryBar']][0]<=entered<exited==chart[trade['exitBar']][0]
        entry,exit,size=D(trade['entryPrice']),D(trade['exitPrice']),D(trade['qty'])
        direction = trade['dir']
        assert direction in (-1,1) and size>0 and trade['entryId']==('Long' if direction==1 else 'Short')
        assert entry in (q[entered][0], q[entered+QUARTER][0]) or any(
            item[2]<=entry<=item[1] for item in (q[entered],q[entered+QUARTER]))
        reference=[w for w in weekly if w[0]+7*24*HOUR<=entered][-1]
        stop=D(reference[2 if direction==1 else 3])
        through_price=max(stop,q[entered][0]) if direction==1 else min(stop,q[entered][0])
        assert entry==through_price,(row['market'],row['policy'],entered,entry,through_price)
        assert exit==q[exited][0]
        assert size*entry/D(10)<CAPITAL+running
        charge=FEE*size*(entry+exit)
        gross=(exit-entry)*size*D(direction)
        near(charge,trade['commission'])
        near(gross-charge,trade['profit'])
        running+=gross-charge
        near(running,trade['cumProfit'])
        prior_exit=exited
        fund=[]
        tie=[]
        for t,(rate,raw_timestamp) in funding.items():
            if entered<=t<=exited:
                effect=-direction*size*rate*marks[t]
                line={'scheduled_timestamp':t,'published_calc_time':raw_timestamp,'rate':rate,
                      'same_hour_mark_open':marks[t],'pnl':effect}
                (tie if t in (entered,exited) else fund).append(line)
        signed=sum((i['pnl'] for i in fund), D(0))
        settled.append({'entry':entered,'exit':exited,'entry_price':entry,'exit_price':exit,'direction':direction,
                        'qty':size,'prior_week_trigger':stop,'gross':gross,'fee':charge,'after_fees':gross-charge,
                        'net':gross-charge+signed,'funding':fund,'boundary_funding_sensitivity':tie})
    near(running,r['netProfit'])
    return {'policy':row['policy'],'week':row['week'],'source_hash':row['sourceHash'],
            'magnifier':r['barMagnifier'],'closed':settled,'modeled_mark_dd_before_funding':r['maxDrawdown']}


def summarize(market,cases):
    [both]=[c for c in cases if c['policy']=='positive-short' and c['week']=='thursday_utc']
    trades=both['closed']
    gross=[t['gross'] for t in trades]
    after=[t['after_fees'] for t in trades]
    net=[t['net'] for t in trades]
    fees=sum((t['fee'] for t in trades),D(0))
    return {'id':4774,'group':'FMZ Pine / Thursday extremum','market':market,'currency':'USDT',
            'period':'2024-01 publisher window, UTC+08','interval':'6h / 30m magnifier','archive_interval':'15m',
            'exit':'Source close-all at next chart open','order_family':'Stop + market',
            'trades':len(trades),'unsettled':0,'gross_wins':sum(x>0 for x in gross),
            'fee_wins':sum(x>0 for x in after),'net_wins':sum(x>0 for x in net),
            'gross':float(sum(gross)),'fees':float(fees),'after_fees':float(sum(after)),'execution':0,
            'funding':float(sum(net)-sum(after)),'net':float(sum(net)),
            'gross_dd':float(dd(gross)),'fee_dd':float(dd(after)),'net_dd':float(dd(net)),
            'net_dd_pct':float(dd(net)/CAPITAL),'realized_gross':float(sum(gross)),
            'realized_after_fees':float(sum(after)),'realized_net':float(sum(net))}


def main():
    receipt=ROOT/'fmz4774-thursday-receipt.json'
    assert receipt.read_bytes()==(ROOT/'fmz4774-thursday-repeat.json').read_bytes()
    packet=load(receipt)
    assert packet['child']=='30' and D(packet['baseline']['commissionValue'])/100==FEE
    config=load(ROOT/'fmz4774-confirmed-week-inputs.json')
    evidence={}
    rows=[]
    for market,inputs in config['markets'].items():
        raw, fp=raw_file(market,'fundingRate')
        mark,fm=raw_file(market,'markPriceKlines')
        observed={int(i['calc_time']):D(i['last_funding_rate']) for i in raw}
        assert all(t%(8*HOUR)<=3 for t in observed)
        rates={t//HOUR*HOUR:(rate,t) for t,rate in observed.items()}
        marks={int(i['open_time']):D(i['open']) for i in mark}
        assert len(rates)==93 and len(marks)==744 and rates.keys()<=marks.keys()
        cases=[check_case(row,inputs,rates,marks) for row in packet['result'] if row['market']==market]
        assert len(cases)==4
        evidence[market]={'market_archives':inputs['archives']+[fp,fm],'portable_sensitivities':cases}
        rows.append(summarize(market,cases))
    result={'id':4774, 'source_reference':'research/round85-4774/fmz-native-round85-4774-weekly-clock.json',
            'source_and_execution_scope':'FMZ script with legacy syntax migrated. Weekly references use previous completed Thursday-to-Thursday ranges verified on the original chart. Both enabled direction inputs are used for the scored portable scope. The original host showed short positions but its input and 90 UI trade events are not reproduced. Source close-all remains unconditional. Six-hour chart uses complete bars only, with 30-minute magnifier made from Binance 15-minute bars. Size retains the portable engine fraction, 50,000 USDT seed, 10% modeled margin and 5.9 bp modeled fee. Cash-only audit uses recorded half-hour fill clock and never forces a terminal close. Funding applies inside each known hold and leaves equality events as sensitivity in the evidence.',
            'repeated_runtime_receipt_sha256':checksum(receipt),'staged_inputs_sha256':checksum(ROOT/'fmz4774-confirmed-week-inputs.json'),
            'markets':evidence,'coverage':[[4774,'Tested · portable Thursday-week extrema with both sides enabled',
                    'Confirmed original weekly aggregation and preserved stop and close rules in a scoped Binance BTC/ETH historical replay. Independent archived candle checks and fees reconcile all closed cycles. Original host order count and input overrides remain unreproduced.']],
            'results':rows}
    artifact=ROOT/'fmz-round86-4774-portable-thursday.json'
    artifact.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8',newline='\n')
    print(checksum(artifact))
    for row in rows:print(row)


if __name__=='__main__':
    main()
