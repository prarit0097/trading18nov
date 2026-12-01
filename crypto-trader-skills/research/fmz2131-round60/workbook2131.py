"""Export #2131 closed-hedge metrics for the workbook importer."""

import gzip
import hashlib
import json
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = 'fmz-native-round60-2131-binance-huobi-spot.json'


def load(name):
    return json.loads(gzip.decompress((ROOT/name).read_bytes()))


def dd(values, starting):
    nav = peak = starting
    drop = ratio = D(0)
    for p in values:
        nav += p
        peak = max(peak, nav)
        drop = max(drop, peak-nav)
        ratio = max(ratio, (peak-nav)/peak)
    return float(drop), float(ratio)


raw = (ROOT/REPORT).read_bytes()
report = json.loads(raw)
tape, receipt = load('input2131.json.gz'), load('receipt2131.json.gz')
initial_marks = [next(r for r in reversed(venue['quotes']) if r[0] <= tape['begin']) for venue in tape['venues']]
initial_value = 2*D(report['scope']['initial_each_venue_cash_usdt']) + D(report['scope']['initial_each_venue_coin_btc'])*sum(
    D(m[3]+m[5])/200 for m in initial_marks)
outputs=[]
for r, run in zip(report['results'],receipt['results'],strict=True):
    latency=r['api_delay_ms']
    assert latency==run['delay']//1000
    attempted={evt[8] for evt in run['ledger'] if evt[0]=='order' and evt[8] is not None}
    journal=r['closed_ledger']
    assert len(journal)==r['closed_hedges'] and all(a['close_us']<=b['close_us'] for a,b in zip(journal,journal[1:]))
    gross_dd,_=dd((D(x['gross_usdt']) for x in journal),initial_value)
    net_dd,net_ratio=dd((D(x['net_usdt']) for x in journal),initial_value)
    gross=D(r['closed_gross_usdt'])
    end='01:15' if r['termination']=='historical_cutoff' else datetime.fromisoformat(r['stop_utc']).strftime('%H:%M:%S.%f').rstrip('0')
    outputs.append({'id':2131,'group':'Authored FMZ paired-venue spot / '+('primary' if latency==50 else 'sensitivity'),
                    'period':f'2022-12-01 00:15–{end} UTC','market':'Binance and Huobi BTCUSDT spot','quote_currency':'USDT',
                    'exit':'Both opposing spot orders completely filled on equal BTC size',
                    'interval':f'{latency} ms modeled exchange-call latency','trades':r['closed_hedges'],
                    'unsettled':len(attempted)-r['closed_hedges'],'gross_wins':r['gross_wins'],
                    'fee_wins':r['net_wins'],'net_wins':r['net_wins'],'gross':float(gross),
                    'fees':float(r['closed_fees_usdt']),'after_fees':float(r['closed_net_usdt']),'net':float(r['closed_net_usdt']),
                    'execution':0,'funding':0,'gross_dd':gross_dd,'fee_dd':net_dd,'net_dd':net_dd,'net_dd_pct':net_ratio,
                    'realized_gross':float(gross),'realized_after_fees':float(gross-D(r['total_fees_paid_usdt'])),
                    'realized_net':float(gross-D(r['total_fees_paid_usdt']))})
assert len(outputs)==len({r['interval'] for r in outputs})==3
workbook={'coverage':[[2131,'Tested · original FMZ pair orders on dated Binance and Huobi spot',
                       'Unchanged public JavaScript traded synchronized 25-level books and signed BTCUSDT tapes. '
                       'Only equal completed two-venue quantities are realized hedge results. The 100 ms run reproduced '
                       'the source cancellation TypeError on a resting order. Closed drawdown ratio uses the prestart '
                       'marked value of both quote and BTC wallets.']],
          'results':outputs,'source_report':{'path':'fmz2131-round60/'+REPORT,'sha256':hashlib.sha256(raw).hexdigest()}}
dest=ROOT/'fmz-native-round60-2131-binance-huobi-spot-workbook.json'
wire=(json.dumps(workbook,ensure_ascii=False,indent=2)+'\n').encode()
dest.write_bytes(wire)
print(dest,hashlib.sha256(wire).hexdigest())
