import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
R78 = HERE.parents[1] / 'round78' / 'turtle4855'
START = int(datetime(2019, 8, 1, tzinfo=timezone.utc).timestamp() * 1_000_000)
END = START + 240 * 60_000_000
BAR = 60_000_000
POLL = 3_000_000


def feed(asset, record_type):
    path = R78 / f'{asset}-{record_type}-240m.csv'
    with path.open(newline='', encoding='ascii') as source:
        records = list(csv.DictReader(source))
    for row in records:
        assert row['exchange'] == 'okex-swap' and row['symbol'] == asset + '-USD-SWAP'
        row['local_timestamp'] = int(row['local_timestamp'])
        row['timestamp'] = int(row['timestamp'])
        assert row['timestamp'] <= row['local_timestamp']
    stamps = [row['local_timestamp'] for row in records]
    assert stamps == sorted(stamps)
    return records, {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'messages':len(records)}


def build(asset, trades, quotes, phase):
    quote_index, trade_index, bars = 0, 0, {}
    rows = []
    for poll in range(START + phase, END, POLL):
        while trade_index < len(trades) and trades[trade_index]['local_timestamp'] < poll:
            row = trades[trade_index]
            trade_index += 1
            ts = row['timestamp'] // BAR * BAR
            price = float(row['price'])
            bar = bars.setdefault(ts, {'Time':ts//1000,'Open':price,'High':price,'Low':price,'Close':price,'Volume':0.0})
            bar['High'] = max(bar['High'], price)
            bar['Low'] = min(bar['Low'], price)
            bar['Close'] = price
            bar['Volume'] += float(row['amount'])
        while quote_index < len(quotes) and quotes[quote_index]['local_timestamp'] < poll:
            quote_index += 1
        q = quotes[quote_index-1] if quote_index else None
        here = poll // BAR * BAR
        keys = list(range(here - 50 * BAR, here + 1, BAR))
        if not q or poll-q['local_timestamp'] > POLL or not all(k in bars for k in keys):
            continue
        assert q['timestamp'] <= q['local_timestamp'] < poll
        assert all(k <= here for k in keys)
        bid, ask = float(q['bid_price']), float(q['ask_price'])
        if not (0 < bid < ask and float(q['ask_amount']) > 0 and float(q['bid_amount']) > 0):
            continue
        rows.append({'poll':poll,'quote':q,'bars':[bars[key].copy() for key in keys]})
    return rows


inputs = {}
for asset in ('BTC','ETH'):
    trades, trade_meta = feed(asset, 'trades')
    quotes, quote_meta = feed(asset, 'quotes')
    inputs[asset] = {'trade_input':trade_meta,'quote_input':quote_meta,'phase_outputs':{}}
    for phase in range(0,POLL,1_000_000):
        rows = build(asset, trades, quotes, phase)
        name = f'{asset}-{phase // 1_000_000}-frames.json'
        target = HERE/name
        target.write_text(json.dumps(rows,separators=(',',':'))+'\n',encoding='utf-8')
        inputs[asset]['phase_outputs'][name] = {'polls_after_warmup_and_quote_validation':len(rows),
                                                'sha256':hashlib.sha256(target.read_bytes()).hexdigest()}
(HERE/'market-inputs.json').write_text(json.dumps(inputs,indent=2)+'\n',encoding='utf-8')
