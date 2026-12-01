"""Audit #370 native events against market witnesses and a Decimal hedge ledger."""

import bisect
import collections
import gzip
import hashlib
import json
import math
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

from stage370 import source

ROOT = Path(__file__).resolve().parent
CASH = D(100_000)
FACTOR = D(100_000)
FEES = {'maker': D('0.0002'), 'taker': D('0.0005')}


def load(name):
    with gzip.open(ROOT / name, 'rt', encoding='utf-8') as data:
        return json.load(data)


def sha(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def decimal(x):
    return D(str(x))


def equal(x, y):
    assert math.isclose(x, y, rel_tol=1e-11, abs_tol=1e-7), (x, y)


def ts(us):
    return datetime.fromtimestamp(us / 1_000_000, UTC).isoformat()


def audit(data, receipt):
    book, quotes, tape, marks = (data[k] for k in ('book_snapshot_5', 'quotes', 'trades', 'derivative_ticker'))
    quote_times = [row[0] for row in quotes]
    book_times = [row[0] for row in book]
    orders, held = {}, {}
    marks_index = trade_index = 0
    market_mark = highest_gross = highest_net = gross_dd = net_dd = None
    position_counter = 0
    peak_margin = cash_fees = gross_total = D(0)
    expect, closed, counts, rejects = collections.deque(), [], collections.Counter(), collections.Counter()
    last_ticker = last_order_clock = current_position = direction = current_feed = None
    depths_used = collections.Counter()

    def equities():
        pnl = sum((market_mark * 100 - p['price']) * p['side'] * p['qty'] / FACTOR for p in held.values())
        return CASH + gross_total + pnl, CASH + gross_total - cash_fees + pnl

    def equity_step():
        nonlocal highest_gross, highest_net, gross_dd, net_dd
        gross, net = equities()
        if highest_gross is None:
            highest_gross = highest_net = CASH
            gross_dd = net_dd = D(0)
        highest_gross, highest_net = max(highest_gross, gross), max(highest_net, net)
        gross_dd, net_dd = max(gross_dd, highest_gross - gross), max(net_dd, highest_net - net)

    def fill(o, amount, price, kind, proof, t):
        nonlocal position_counter, gross_total, cash_fees
        order_id, side, reduce, limit, qty, placed = o
        assert 0 < amount <= qty and t >= placed
        assert (price <= limit if side == 1 else price >= limit)
        pside = -side if reduce else side
        fee = D(amount * price) / FACTOR * FEES[kind]
        commission_excluded = D(0)
        p = held.get(pside)
        if reduce:
            assert p and amount <= p['qty']
            commission_excluded = (price - p['price']) * pside * amount / FACTOR
            p['gross'] += commission_excluded
            p['fees'] += fee
            p['qty'] -= amount
            p['exited'] += amount
            if not p['qty']:
                closed.append({**p, 'closed_at': t, 'net': p['gross'] - p['fees']})
                del held[pside]
        elif p:
            p['price'] = (p['price'] * p['qty'] + amount * price) / (p['qty'] + amount)
            p['qty'] += amount
            p['entered'] += amount
            p['fees'] += fee
        else:
            position_counter += 1
            p = {'id': position_counter, 'side': pside, 'price': D(price), 'qty': amount,
                 'entered': amount, 'exited': 0, 'gross': D(0), 'fees': fee, 'opened_at': t}
            held[pside] = p
        qty -= amount
        if qty:
            orders[order_id] = (order_id, side, reduce, limit, qty, placed)
        else:
            del orders[order_id]
        gross_total += commission_excluded
        cash_fees += fee
        equity_step()
        expect.append([t, order_id, side, reduce, price, amount, kind, proof, fee, commission_excluded, p['id']])

    def apply_market(until):
        nonlocal marks_index, trade_index, market_mark
        while True:
            m = marks[marks_index] if marks_index < len(marks) else None
            r = tape[trade_index] if trade_index < len(tape) else None
            mt, rt = (m[0] if m else math.inf), (r[0] if r else math.inf)
            if min(mt, rt) > until:
                break
            if mt <= rt:
                market_mark = decimal(m[3])
                marks_index += 1
                equity_step()
                continue
            trade_index += 1
            when, exchange_time, arrived, _, aggressor_buy, p, q = r
            assert when == max(exchange_time, arrived)
            for o in tuple(orders.values()):
                _, side, _, limit, qty, placed = o
                if exchange_time > placed and (
                    side == 1 and not aggressor_buy and p < limit
                    or side == -1 and aggressor_buy and p > limit
                ):
                    fill(o, min(qty, q), limit, 'maker', r, when)
                    break

    def positions_equal(expected, actual):
        assert len(expected) == len(actual)
        for p, q in zip(expected, actual):
            assert p.keys() == q.keys()
            for key, number in p.items():
                equal(number, q[key])

    def prices_and_sizes():
        assert last_ticker is not None and current_position is not None
        assert direction in ('buy', 'sell', 'closebuy', 'closesell')
        side = 1 if direction in ('buy', 'closesell') else -1
        reduce = int(direction.startswith('close'))
        if not reduce:
            return side, reduce, D(last_ticker + side * -500), D(50)
        p = next(item for item in current_position if item['side'] == -side)
        return side, reduce, p['price'] + side * -500, D(p['qty'])

    last_at = data['begin']
    for tag, at, *payload in receipt['journal']:
        assert last_at <= at < data['end']
        last_at = at
        apply_market(at)
        counts[tag] += 1
        if tag != 'fill':
            assert not expect, (tag, at, expect[0])
        if tag == 'ticker':
            assert payload == [tape[trade_index - 1]]
            last_ticker = payload[0][5]
        elif tag == 'position':
            current_position = [dict(p) for p in held.values()]
            positions_equal(current_position, payload[0])
        elif tag == 'direction':
            (direction,) = payload
            last_order_clock = at
        elif tag in ('order', 'reject'):
            assert at == last_order_clock + receipt['api_delay_us']
            if tag == 'order':
                oid, side, reduce, limit, qty, raw_price, raw_qty, feed = payload
            else:
                side, reduce, raw_price, raw_qty, limit, qty, reason = payload
            eside, ereduce, ep, eq = prices_and_sizes()
            assert (side, reduce) == (eside, ereduce)
            equal(ep, decimal(raw_price) * 100)
            equal(eq, decimal(raw_qty) * 1000)
            assert limit == int(ep + D('1e-8')) and qty == int(eq / 10) * 10
            if tag == 'reject':
                assert reason == 'off_exchange_tick_after_fmz_truncation' and limit % 10
                rejects[reason] += 1
                continue
            assert oid not in orders and limit % 10 == 0 and qty > 0
            b = book[bisect.bisect_right(book_times, at) - 1]
            q = quotes[bisect.bisect_right(quote_times, at) - 1]
            best = b if b[0] >= q[0] else q
            assert best[:3] == feed and max(feed[1:]) == feed[0] <= at
            if tuple(feed) != current_feed:
                current_feed = tuple(feed)
                depths_used.clear()
            orders[oid] = (oid, side, reduce, limit, qty, at)
            margin = sum(p['qty'] * p['price'] / FACTOR for p in held.values()) + sum(
                D(o[4] * o[3]) / FACTOR * (1 + FEES['taker']) for o in orders.values() if not o[2])
            peak_margin = max(peak_margin, margin)
            assert margin < equities()[1]
            levels = best[3]
            for idx in range(0 if side == 1 else 2, len(levels), 4):
                p, size = levels[idx:idx+2]
                if oid not in orders or (p > limit if side == 1 else p < limit):
                    break
                assert at - feed[1] <= 2_000_000
                used = depths_used[side, p]
                available = min(orders[oid][4], size - used)
                if available > 0:
                    depths_used[side, p] += available
                    fill(orders[oid], available, p, 'taker', [*feed, idx, used], at)
        elif tag == 'fill':
            row = expect.popleft()
            assert [at, *payload[:7]] == row[:8]
            equal(payload[7], row[8]); equal(payload[8], row[9])
            assert payload[9] == row[10]
            counts[payload[5]] += 1
        elif tag == 'poll':
            assert payload == [list(orders)]
        elif tag == 'cancel':
            oid, cancelled = payload
            assert (orders.pop(oid, None) is not None) == cancelled
        else:
            assert tag == 'sleep' and payload[0] in (500, 5000)

    terminal = receipt['terminal']
    apply_market(terminal['at'])
    assert not expect
    assert len(closed) == len(receipt['closed']) and receipt['termination'] == 'historical_data_cutoff'
    positions_equal(closed, receipt['closed'])
    positions_equal(list(held.values()), terminal['open'])
    assert list(orders) == [o['id'] for o in terminal['resting']]
    gross_nav, net_nav = equities()
    for expected, value in [(gross_total, 'gross'), (cash_fees, 'fees'),
                            (gross_total-cash_fees, 'net'), (gross_nav-CASH, 'marked_gross'),
                            (net_nav-CASH, 'marked_net'), (gross_dd, 'marked_gross_drawdown'),
                            (net_dd, 'marked_net_drawdown')]:
        equal(expected, terminal[value])
    equal(peak_margin, terminal['maxCollateral'])
    return {'api_delay_ms': receipt['api_delay_us'] // 1000, 'termination': receipt['termination'],
            'closed_round_trips': len(closed), 'gross_wins': sum(p['gross'] > 0 for p in closed),
            'net_wins': sum(p['net'] > 0 for p in closed),
            'closed_gross_usdt': str(sum(p['gross'] for p in closed)),
            'closed_fees_usdt': str(sum(p['fees'] for p in closed)),
            'closed_net_usdt': str(sum(p['net'] for p in closed)),
            'account_realized_gross_usdt': str(gross_total), 'account_total_paid_fees_usdt': str(cash_fees),
            'account_realized_net_usdt': str(gross_total-cash_fees),
            'marked_gross_usdt': str(gross_nav-CASH), 'marked_net_usdt': str(net_nav-CASH),
            'marked_gross_drawdown_usdt': str(gross_dd), 'marked_net_drawdown_usdt': str(net_dd),
            'terminal_positions': list(held.values()), 'terminal_orders': list(orders),
            'peak_1x_reserved_collateral_usdt': str(peak_margin),
            'verified_events': dict(counts), 'rejects': dict(rejects), 'closed_ledger': closed}


if __name__ == '__main__':
    packed = load('stage370.json.gz')
    output = load('receipt370.json.gz')
    assert sha('receipt370.json.gz') == sha('repeat370.json.gz')
    assert output['input_sha256'] == sha('stage370.json.gz')
    assert output['worker_sha256'] == sha('replay370.cjs')
    assert source() == (packed['source'], packed['arguments'], packed['provenance']['source'])
    for archive in ('trades', 'book_snapshot_5', 'quotes', 'derivative_ticker'):
        assert packed['provenance'][archive]['sha256'] == sha(f'BTCUSDT-{archive}.csv.gz')
    assert packed['provenance']['funding']['sha256'] == sha('funding.zip')
    results = [audit(packed, receipt) for receipt in output['results']]
    final = {'strategy_id': 370, 'name': 'Final-Formula-by-TraderShaman',
             'scope': {'venue': 'Binance USD-M BTCUSDT perpetual', 'start_utc': ts(packed['begin']),
                       'end_exclusive_utc': ts(packed['end']), 'arguments': packed['arguments'],
                       'starting_wallet_usdt': str(CASH), 'fee_rates': FEES,
                       'notes': 'Published defaults, modeled hedge-mode cold start and call delays. '
                                'No author private daily parameters or multi-coin portfolio assertions. '
                                'Historical depth, quotes, signed strict-through prints, and exchange mark. '
                                'Host applies source 2-decimal truncation, then rejects orders off the historical '
                                '0.1 USDT market price lattice. No same-price maker queue presumed. '
                                'Cutoff leaves positions open and marked; no synthetic liquidation.'},
             'provenance': packed['provenance'], 'primary_api_delay_ms': 200,
             'verification': {'journal_sha256': sha('receipt370.json.gz'), 'byte_identical_two_runs': True,
                              'staged_input_sha256': sha('stage370.json.gz'), 'stager_sha256': sha('stage370.py'),
                              'worker_sha256': sha('replay370.cjs'), 'independent_audit_sha256': sha('verify370.py')},
             'results': results}
    path = ROOT / 'fmz-native-round58-370-binance-btc-perp.json'
    path.write_bytes((json.dumps(final, ensure_ascii=False, indent=2, default=str) + '\n').encode())
    print(path, sha(path.name))
