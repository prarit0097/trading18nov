"""Reconcile all 22 replay paths and account for every completed and open session."""
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import json

from scan5991 import ROOT, R80, runtime


RESULT = 'nonpine-round83-hummingbot-avellaneda-5991-day-sessions.json'
FEE = D('.00075')
SIZE = D('.1')


def load(path):
    return json.loads(path.read_bytes())


def dd(values):
    peak = loss = D(0)
    for value in values:
        peak = max(peak, value)
        loss = max(loss, peak - value)
    return loss


def cumulative(values):
    running = D(0)
    for value in values:
        running += value
        yield running


def verify():
    before = load(R80 / 'nonpine-round80-hummingbot-avellaneda-5991-inventory.json')
    archive = next(value for value in before.values() if isinstance(value, dict) and
                   'ETHBTC-book5-2021-11-01.csv.gz' in value)
    checked_archive = {}
    for name in ('ETHBTC-trades-2021-11-01.zip', 'ETHBTC-quotes-2021-11-01.csv.gz',
                 'ETHBTC-trades-2021-11-01.csv.gz', 'ETHBTC-book5-2021-11-01.csv.gz',
                 'BNBBTC-trades-2021-11-01.zip', 'spot-exchange-info-20211121.json'):
        local_folder = R80 if name.startswith('BNBBTC') or 'book5' in name else runtime.OLDER
        assert sha256((local_folder / name).read_bytes()).hexdigest() == archive[name]['sha256']
        checked_archive[name] = archive[name]
    period = load(ROOT / 'scan5991.json')
    assert [item['hour'] for item in period] == list(range(1, 23))
    assert all('error' not in item for item in period), period
    quotes = [(arrival, tick, row) for arrival, tick, row in runtime.read_tape(
        runtime.OLDER / 'ETHBTC-quotes-2021-11-01.csv.gz', 'ETHBTC')]
    quote_times = [row[0] for row in quotes]
    prints = {key: (event, price, amount, buyer_maker) for key, event, price, amount, buyer_maker
              in runtime.source.official_trades(runtime.OLDER, '01')}
    bnb = list(runtime.bnb_archive())
    bnb_times = [row[0] for row in bnb]

    def verify_quote(book, clock):
        # An exact-clock quote can arrive before or after the queue action at the same time.
        start = bisect_left(quote_times, clock) - 1
        end = bisect_right(quote_times, clock)
        candidates = quotes[max(start, 0):end]
        assert any((arrival, tick, D(row['bid_price']), D(row['ask_price']), D(row['bid_amount']),
                    D(row['ask_amount'])) == (book['received'], book['exchange'], D(book['bid']),
                                              D(book['ask']), D(book['bid_qty']), D(book['ask_qty']))
                   for arrival, tick, row in candidates), (book, clock)

    verified = []
    for item in period:
        hour = item['hour']
        path = ROOT / f'hour-{hour:02}.json'
        assert sha256(path.read_bytes()).hexdigest() == item['sha256']
        result = load(path)
        if hour == 15:
            assert result == load(R80 / 'exact-action5991.json')
        orders = {r['id']: r for r in result['order_events'] if r['event'] != 'cancel'}
        cancels = {r['id']: r['ack_us'] for r in result['order_events'] if r['event'] == 'cancel'}
        for order in orders.values():
            verify_quote(order['decision_book'], order['decision_us'])
            verify_quote(order['book'], order['ack_us'])
            wire = order['wire']
            side, px, size = wire['side'], D(wire['price']), D(wire['quantity'])
            assert size == SIZE and wire['type'] == 'LIMIT_MAKER'
            assert D(result['minimum_venue_rules']['minimum_btc_value']) <= px * size
            assert order['ack_us'] == order['decision_us'] + 250_000
            could_post = px < D(order['book']['ask']) if side == 'BUY' else px > D(order['book']['bid'])
            assert could_post == (order['event'] == 'admit')
        quantity = gross = fees = fee_bnb = D(0)
        consumed, filled = Counter(), Counter()
        for row in result['fills']:
            key = row['trade_id']
            event, print_price, capacity, buyer_maker = prints[key]
            order = orders[row['order']]
            size, price = D(row['qty']), D(row['price'])
            buy = row['direction'] == 'BUY'
            assert buyer_maker == buy == (row['taker_side'] == 'sell')
            assert order['event'] == 'admit' and order['wire']['side'] == row['direction']
            assert D(order['wire']['price']) == price and order['ack_us'] < event == row['event_us'] <= row['at_us']
            assert row['at_us'] < cancels.get(order['id'], row['at_us'] + 1)
            assert print_price == D(row['printed_price']) and capacity == D(row['printed_qty'])
            assert (print_price < price) if buy else (print_price > price)
            consumed[key] += size
            filled[order['id']] += size
            assert 0 < size and consumed[key] <= capacity and filled[order['id']] <= SIZE
            assert D(row['order_remaining']) == SIZE - filled[order['id']]
            quote = bnb[bisect_left(bnb_times, event) - 1]
            assert quote == tuple(D(x) for x in row['bnb_conversion_trade'])
            assert 0 < event - quote[0] < 180_000_000
            fee = size * price * FEE
            assert fee == D(row['fee_btc_equivalent']) and fee / quote[2] == D(row['fee_bnb'])
            fees += fee
            fee_bnb += fee / quote[2]
            quantity += size if buy else -size
            gross += -size * price if buy else size * price
            assert (quantity, gross) == (D(row['ETH_inventory_delta']), D(row['BTC_cash_delta']))
        assert quantity == D(result['inventory_delta_eth']) == D(item['inventory_eth'])
        assert gross == D(result['gross_cash_delta_btc']) == D(item['gross_btc'])
        assert fees == D(result['fee_cost_btc']) == D(item['fees_btc'])
        assert abs(D(result['bnb_final']) + fee_bnb - 1) < D('1e-25')
        assert D(result['balances_final']['ETH']) - D(result['balances_initial']['ETH']) == quantity
        assert D(result['balances_final']['BTC']) - D(result['balances_initial']['BTC']) == gross
        closed = bool(result['fills']) and quantity == 0 and not result['outstanding_orders']
        assert closed == item['status'].startswith('First source-controlled')
        final_mark = result['marks'][-1][1] if result['marks'] else None
        if closed:
            assert D(final_mark) == gross - fees
        verified.append({**item, 'completed_cycle': closed, 'orders_checked': len(orders),
                         'official_trade_ids_checked': len(consumed), 'net_btc_if_closed': gross - fees if closed else None,
                         'ending_marked_btc': final_mark, 'intracycle_mark_drawdown_btc': dd(D(v) for _, v in result['marks']),
                         'initial_two_asset_equity_btc': 2 * D(result['balances_initial']['BTC']),
                         'end_utc': datetime.fromtimestamp(result['end_us'] / 1_000_000, UTC).isoformat()})
    closed = [r for r in verified if r['completed_cycle']]
    gross = [D(r['gross_btc']) for r in closed]
    net = [D(r['net_btc_if_closed']) for r in closed]
    fees = sum(D(r['fees_btc']) for r in closed)
    net_dd = dd(cumulative(net))
    value = {
        'id': 5991,
        'scope': 'All complete-hours-with-warmup starts 01:00 through 22:00 UTC on 2021-11-01. Each hour starts an independent account and reports first flat inventory and empty order book or the unresolved session ending. The previous Nov 18 source fixture on its original spread settings remains unmeasured.',
        'sessions': verified, 'archive_inputs': checked_archive,
        'basis': 'R80 pinned host, minimum-spread default, 0.1 ETH, 250ms modeled action acknowledgment, quote receipt from archive, strict opposite-side print through own order, modeled 7.5bp BNB fee, nearest available rule snapshot. Completed sample uses cumulative closure values without compounding or rolling the unresolved inventory. Drawdown percent divides by initial two-asset equity of the first completed run.',
        'historical_rules_and_sources': 'research/round80-avellaneda5991/nonpine-round80-hummingbot-avellaneda-5991-inventory.json',
        'coverage': [[5991, 'Tested · historical first flat inventory cycles',
                      f'{len(closed)} independent BTC-quoted ETH market-making cycles fully restore starting inventory with no orders outstanding. {len(verified)-len(closed)} sessions remain open. Archive-backed execution is modeled from original runtime, and the November 18 fixture remains unmeasured.']],
        'results': [{'id': 5991, 'group': 'Hummingbot V1 / Avellaneda spot', 'market': 'Binance spot ETHBTC',
                     'quote_currency': 'BTC', 'period': '2021-11-01 01:00–23:00 UTC', 'exit': 'First flat inventory and no open orders',
                     'interval': '1 s clock / 250 ms receipt', 'archive_interval': 'Event stream', 'order_family': 'Maker inventory cycle',
                     'trades': len(closed), 'unsettled': len(verified)-len(closed), 'gross_wins': sum(v > 0 for v in gross),
                     'fee_wins': sum(v > 0 for v in net), 'net_wins': sum(v > 0 for v in net), 'funding': 0, 'execution': 0,
                     'gross': float(sum(gross)), 'fees': float(fees), 'after_fees': float(sum(net)), 'net': float(sum(net)),
                     'gross_dd': float(dd(cumulative(gross))), 'fee_dd': float(net_dd), 'net_dd': float(net_dd),
                     'net_dd_pct': float(net_dd / closed[0]['initial_two_asset_equity_btc']),
                     'realized_gross': float(sum(gross)), 'realized_after_fees': float(sum(net)), 'realized_net': float(sum(net))}],
    }
    raw = (json.dumps(value, indent=2, default=str) + '\n').encode()
    (ROOT / RESULT).write_bytes(raw)
    print(sha256(raw).hexdigest())
    print(value['results'][0])
    print('Official trade IDs verified across sessions:', sum(r['official_trade_ids_checked'] for r in verified))


if __name__ == '__main__':
    verify()
