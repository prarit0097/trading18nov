"""Write the three active #5497 latency scenarios in workbook import format."""

import gzip
import hashlib
import json
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = 'fmz-native-round59-5497-binance-btc-spot.json'


def closed_curve(profits, starting):
    cash = peak = starting
    drawdown = ratio = D(0)
    for p in profits:
        cash += p
        peak = max(peak, cash)
        drawdown = max(drawdown, peak - cash)
        ratio = max(ratio, (peak - cash) / peak)
    return float(drawdown), float(ratio)


raw = (ROOT / NAME).read_bytes()
canonical = json.loads(raw)
with gzip.open(ROOT / 'receipt5497.json.gz', 'rt') as file:
    receipt = json.load(file)
window = canonical['scope']
starting = D(window['started_flat_usdt'])
results = []
for row, run in zip(canonical['results'], receipt['results'], strict=True):
    if row['arguments'] != 'causal':
        continue
    assert row['api_delay_ms'] * 1000 == run['api_delay_us']
    close_time = {oid: t for tag, t, *event in run['journal'] if tag == 'fill'
                  for oid, side in [event[:2]] if side == -1}
    clip_order = sorted(row['closed_ledger'], key=lambda c: (close_time[c['order']], c['order']))
    gross_drawdown, _ = closed_curve((D(c['gross']) for c in clip_order), starting)
    fee_drawdown, fee_drawdown_ratio = closed_curve((D(c['gross']) - D(c['fees']) for c in clip_order), starting)
    closed_gross = D(row['closed_gross_pnl_usdt'])
    realized_net = float(closed_gross - D(row['total_paid_fees_usdt']))
    interval = row['api_delay_ms']
    results.append({'id': 5497, 'group': 'Authored FMZ Binance spot / ' + ('primary' if interval == 200 else 'sensitivity'),
                    'period': '2022-12-01 00:15–04:15 UTC', 'market': 'Binance BTCUSDT spot', 'quote_currency': 'USDT',
                    'exit': 'Executed sell order with FIFO entry cost', 'interval': f'{interval} ms modeled exchange-call latency',
                    'trades': row['closed_sell_orders'], 'unsettled': int(D(row['terminal_btc']) != 0),
                    'gross_wins': row['gross_wins'], 'fee_wins': row['net_wins'], 'net_wins': row['net_wins'],
                    'gross': float(closed_gross), 'fees': float(row['closed_fees_usdt']),
                    'after_fees': float(row['closed_net_pnl_usdt']), 'net': float(row['closed_net_pnl_usdt']),
                    'execution': 0, 'funding': 0, 'gross_dd': gross_drawdown, 'fee_dd': fee_drawdown,
                    'net_dd': fee_drawdown, 'net_dd_pct': fee_drawdown_ratio, 'realized_gross': float(closed_gross),
                    'realized_after_fees': realized_net, 'realized_net': realized_net})
assert len(results) == len({r['interval'] for r in results}) == 3
workbook = {'coverage': [[5497, 'Tested · original FMZ spot polling loop and dated signed market events',
                         'Unchanged original strategy traded fixed prestart BTC quote bands on dated Binance Spot '
                         'depth and signed prints. Published $4,000–$6,000 example bands were a flat control. '
                         'Independent fill, cancellation, FIFO and drawdown verification covers three modeled delays.']],
            'results': results, 'source_report': {'path': 'fmz5497-round59/' + NAME, 'sha256': hashlib.sha256(raw).hexdigest()}}
output = ROOT / 'fmz-native-round59-5497-binance-btc-spot-workbook.json'
wire = (json.dumps(workbook, ensure_ascii=False, indent=2) + '\n').encode()
output.write_bytes(wire)
print(output, hashlib.sha256(wire).hexdigest())
