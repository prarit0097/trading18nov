import csv, hashlib, json, pathlib, sys
from datetime import datetime, timezone

root = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path('.')
period = 60_000_000

def load(asset, category):
    path = root / f'{asset}-{category}-240m.csv'
    with path.open(newline='', encoding='ascii') as file:
        rows = list(csv.DictReader(file))
    assert all(a['symbol'] == f'{asset}-USD-SWAP' and a['exchange'] == 'okex-swap' for a in rows)
    recv_ts = [int(r['local_timestamp']) for r in rows]
    assert all(a <= b for a,b in zip(recv_ts, recv_ts[1:]))
    assert all(int(row['timestamp']) <= local for row, local in zip(rows, recv_ts))
    return rows, hashlib.sha256(path.read_bytes()).hexdigest()

def analyze(asset):
    trades, trades_sha = load(asset, 'trades')
    quotes, quotes_sha = load(asset, 'quotes')
    trade_index, candles, witnesses, eligible_quotes = 0, {}, {}, 0
    for quote in quotes:
        recv = int(quote['local_timestamp'])
        market_minute = int(quote['timestamp']) // period * period
        while trade_index < len(trades) and int(trades[trade_index]['local_timestamp']) < recv:
            trade = trades[trade_index]
            key = int(trade['timestamp']) // period * period
            price = float(trade['price'])
            if key not in candles:
                candles[key] = {'Time': key // 1000, 'Open': price, 'High': price, 'Low': price, 'Close': price, 'Volume': 0.0}
            candle = candles[key]
            candle['High'] = max(candle['High'], price)
            candle['Low'] = min(candle['Low'], price)
            candle['Close'] = price
            candle['Volume'] += float(trade['amount'])
            trade_index += 1
        keys = range(market_minute - 50 * period, market_minute + 1, period)
        if not all(k in candles for k in keys):
            continue
        eligible_quotes += 1
        records = [candles[k].copy() for k in keys]
        prior20 = records[-21:-1]
        low20, high20 = min(r['Low'] for r in prior20), max(r['High'] for r in prior20)
        bid, ask = float(quote['bid_price']), float(quote['ask_price'])
        if not (0 < bid < ask and float(quote['ask_amount']) > 0 and float(quote['bid_amount']) > 0):
            continue
        branch = 'buy' if ask <= low20 else 'sell' if bid >= high20 else None
        if branch and branch not in witnesses:
            witnesses[branch] = {'asset': asset, 'branch': branch, 'quote': quote, 'receive_utc':datetime.fromtimestamp(recv / 1_000_000, tz=timezone.utc).isoformat(), 'lowest20': low20, 'highest20': high20, 'prior_candles': 50, 'records': records}
    assert witnesses, asset
    return {'trades': len(trades), 'quotes': len(quotes), 'eligible_quotes': eligible_quotes, 'trade_prefix_sha256':trades_sha, 'quote_prefix_sha256':quotes_sha, 'witnesses': witnesses}

result = {asset: analyze(asset) for asset in ['BTC','ETH']}
(root / 'market-branch-witnesses.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
for asset, lane in result.items():
    print(asset, lane['trades'], lane['quotes'], lane['eligible_quotes'], [(direction,w['receive_utc'],w['quote']['bid_price'],w['quote']['ask_price'],w['lowest20'],w['highest20']) for direction,w in lane['witnesses'].items()])
