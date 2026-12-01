"""Export bounded #1407 closed cohorts in workbook import format."""

import hashlib
import json
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path

ROOT=Path(__file__).resolve().parent
REPORT='fmz-native-round61-1407-binance-btc-perp.json'


def drawdown(seq,starting):
    current=peak=starting
    dd=ratio=D(0)
    for value in seq:
        current+=value
        peak=max(peak,current)
        dd=max(dd,peak-current)
        ratio=max(ratio,(peak-current)/peak)
    return float(dd),float(ratio)


raw=(ROOT/REPORT).read_bytes()
report=json.loads(raw)
starting=D(report['scope']['starting_wallet_usdt'])
rows=[]
for r in report['results']:
    ledger=r['closed_ledger']
    assert len(ledger)==r['closed_round_trips'] and all(l['closed_at']<=c['closed_at'] for l,c in zip(ledger,ledger[1:]))
    gross_dd,_=drawdown((D(p['pnl']) for p in ledger),starting)
    net_dd,ratio=drawdown((D(p['pnl'])-D(p['fees']) for p in ledger),starting)
    realized_gross=D(r['closed_gross_usdt'])+D(r['terminal_position']['pnl'])
    terminal=datetime.fromisoformat(r['terminal_utc']).strftime('%H:%M:%S.%f').rstrip('0')
    latency=r['api_delay_ms']
    rows.append({'id':1407,'group':'Authored FMZ BTC perpetual / '+('primary' if latency==50 else 'sensitivity'),
                 'period':f'2022-12-01 00:15–{terminal} UTC','market':'Binance USD-M BTCUSDT perpetual','quote_currency':'USDT',
                 'exit':'Source reduce-only target fills until flat','interval':f'{latency} ms modeled exchange-call latency',
                 'trades':r['closed_round_trips'],'unsettled':int(bool(r['terminal_position'])),
                 'gross_wins':r['gross_wins'],'fee_wins':r['net_wins'],'net_wins':r['net_wins'],
                 'gross':float(r['closed_gross_usdt']),'fees':float(r['closed_fees_usdt']),
                 'after_fees':float(r['closed_net_usdt']),'net':float(r['closed_net_usdt']),'execution':0,'funding':0,
                 'gross_dd':gross_dd,'fee_dd':net_dd,'net_dd':net_dd,'net_dd_pct':ratio,'realized_gross':float(realized_gross),
                 'realized_after_fees':float(realized_gross-D(r['account_total_paid_fees_usdt'])),
                 'realized_net':float(realized_gross-D(r['account_total_paid_fees_usdt']))})
assert len(rows)==len({r['interval'] for r in rows})==3
result={'coverage':[[1407,'Tested · published FMZ BTC futures defaults in a bounded simulated cross margin run',
                    'Unmodified JavaScript closed three position cohorts at each delay, then dereferenced a rejected '
                    'off-tick close order. Archived Binance marks, signed prints, official candles, and funding history '
                    'support the reported replay and conservative cross margin check. The public deployment anecdote '
                    'has no independent historical account receipts.']],
        'results':rows,'source_report':{'path':'fmz1407-round61/'+REPORT,'sha256':hashlib.sha256(raw).hexdigest()}}
out=ROOT/'fmz-native-round61-1407-binance-btc-perp-workbook.json'
wire=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
out.write_bytes(wire)
print(out,hashlib.sha256(wire).hexdigest())
