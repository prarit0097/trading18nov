"""Export verified position cycles from the dated ETH quarter."""

import hashlib
import json
from decimal import Decimal as D
from pathlib import Path

ROOT=Path(__file__).resolve().parent
REPORT='fmz-native-round63-4910-okx-eth-quarter.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dd(sequence, start):
    peak=equity=start
    drawdown=ratio=D(0)
    for p in sequence:
        equity+=p
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
        ratio=max(ratio,(peak-equity)/peak)
    return float(drawdown),float(ratio)


details=json.loads((ROOT/REPORT).read_bytes())
cash=D(details['scope']['starting_eth'])
rows=[]
for r in details['results']:
    closed=r['closed_ledger']
    assert len(closed)==r['closed_positions'] and len(closed)>0
    gross_dd,_=dd((D(p['gross']) for p in closed),cash)
    net_dd,fraction=dd((D(p['gross'])-D(p['fees']) for p in closed),cash)
    day='UTC+8 daily phase' if r['daily_phase_ms']==57_600_000 else 'UTC daily phase'
    main=r['delay_ms']==100 and r['daily_phase_ms']==57_600_000
    rows.append({'id':4910,'group':'Authored FMZ ETH inverse quarter / '+('primary' if main else 'sensitivity'),
                 'period':'2026-09-10 12:55 to 2026-09-11 16:30 UTC',
                 'market':'OKX ETH-USD-260925 inverse expiry futures','quote_currency':'ETH',
                 'exit':'Opposite regime closes position reduce-only',
                 'interval':f"{r['delay_ms']} ms modeled API latency with {day}",
                 'trades':r['closed_positions'],'unsettled':len(r['terminal_positions']),
                 'gross_wins':r['gross_wins'],'fee_wins':r['net_wins'],'net_wins':r['net_wins'],
                 'gross':float(r['closed_gross_eth']),'fees':float(r['closed_fees_eth']),
                 'after_fees':float(r['closed_net_eth']),'net':float(r['closed_net_eth']),
                 'execution':0,'funding':0,'gross_dd':gross_dd,'fee_dd':net_dd,'net_dd':net_dd,'net_dd_pct':fraction,
                 'realized_gross':float(r['wallet_realized_gross_eth']),
                 'realized_after_fees':float(r['wallet_realized_net_eth']),'realized_net':float(r['wallet_realized_net_eth'])})
assert len(rows)==len({r['interval'] for r in rows}) and rows
document={'coverage':[[4910,'Tested · ETH inverse quarter, recorded order book',
                       'Unchanged FMZ source and published defaults replayed with the exact ETH-USD-260925 official '
                       'candles, book and signed prints. Opposite-regime closes use actual depth quantities and inverse ETH ledger. '
                       'The scope uses an assumed isolated wallet and BBO drawdown marks.']],
          'results':rows,'source_report':{'path':'fmz4910-round63/'+REPORT,'sha256':sha(ROOT/REPORT)}}
output=ROOT/'fmz-native-round63-4910-okx-eth-quarter-workbook.json'
output.write_text(json.dumps(document,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
print(output,sha(output))
