"""Independent source decision, tape allocation, and spot accounting audit."""

import gzip
import json
from bisect import bisect_right
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from stage5497 import source

ROOT = Path(__file__).resolve().parent
FACTOR = D(10_000_000_000)
FEE = D('.001')
CASH = D(1000)


def raw(name):
    return (ROOT / name).read_bytes()


def digest(name):
    return sha256(raw(name)).hexdigest()


def audit(payload, run):
    bids = payload['quotes']
    l2 = payload['book_snapshot_5']
    prints = payload['trades']
    quote_times, book_times = [r[0] for r in bids], [r[0] for r in l2]
    delay = run['api_delay_us']
    arguments = payload[run['arguments']+'_arguments']
    buy_lower, buy_upper = map(D, map(str, json.loads(arguments['CAN_BUY_PRICE'])['BTC_USDT']))
    sell_lower, sell_upper = map(D, map(str, json.loads(arguments['CAN_SELL_PRICE'])['BTC_USDT']))
    assert buy_upper == sell_lower
    active, bought, clips = {}, deque(), defaultdict(lambda: [0, D(0), D(0)])
    journal_counts = Counter()
    fee_total = D(0)
    cash = CASH
    base = 0
    extrema = [CASH, CASH, D(0), D(0)]
    feed_q = feed_t = 0
    qualified = deque()
    blocked_walk = Counter()
    previous_book = None
    quote = None

    def mark():
        midpoint = D(quote[3] + quote[5]) / 2
        without_cost = cash + fee_total + base * midpoint / FACTOR
        with_cost = without_cost - fee_total
        for i, value in enumerate([without_cost, with_cost]):
            extrema[i] = max(extrema[i], value)
            extrema[2+i] = max(extrema[2+i], extrema[i] - value)
        return without_cost - CASH, with_cost - CASH

    def execute(oid, p, q, kind, proof, t):
        nonlocal fee_total, cash, base
        side, limit, remaining, started = active[oid]
        assert t >= started and 0 < q <= remaining and side * p <= side * limit
        value = D(p * q) / FACTOR
        fees = value * FEE
        cash -= side * value + fees
        fee_total += fees
        base += side * q
        if side == 1:
            bought.append((q, p))
        else:
            quantity = q
            while quantity:
                size, opened_at = bought.popleft()
                paired = min(size, quantity)
                clips[oid][0] += paired
                clips[oid][1] += D(paired * (p - opened_at)) / FACTOR
                clips[oid][2] += D(paired * (p + opened_at)) * FEE / FACTOR
                quantity -= paired
                if size > paired:
                    bought.appendleft((size - paired, opened_at))
        if remaining > q:
            active[oid] = (side, limit, remaining-q, started)
        else:
            del active[oid]
        mark()
        qualified.append((t, oid, side, q, p, kind, proof, fees))

    def apply(until):
        nonlocal feed_q, feed_t, quote
        while True:
            qrow = bids[feed_q] if feed_q < len(bids) else None
            trow = prints[feed_t] if feed_t < len(prints) else None
            if qrow and qrow[0] <= until and (not trow or qrow[0] <= trow[0]):
                quote = qrow
                feed_q += 1
                if base:
                    mark()
                continue
            if not trow or trow[0] > until:
                return
            feed_t += 1
            at, venue, arrival, _, aggressor_buy, price, size = trow
            assert at == max(venue, arrival)
            side = -1 if aggressor_buy else 1
            resting = sorted((o for o in active.items() if o[1][0] == side), key=lambda o: (-side * o[1][1], o[0]))
            for oid, (_, limit, remaining, started) in resting:
                if venue > started and side * price < side * limit:
                    filled = min(size, remaining)
                    execute(oid, limit, filled, 'maker', trow, at)
                    size -= filled
                    if not size:
                        break

    def available():
        free_base = base - sum(qty for side, _, qty, _ in active.values() if side < 0)
        free_cash = cash - sum(D(p * qty) / FACTOR * (1 + FEE) for side, p, qty, _ in active.values() if side > 0)
        assert free_base >= 0 and free_cash >= 0
        return free_cash, free_base

    def source_decision(ap, bp, funds, coins):
        ask, bid = ap / 100, bp / 100
        notional_qty = float(funds) / ask * .9
        free_btc = coins / 100_000_000
        allowed = 0 if free_btc > (free_btc + notional_qty) * .3 else int(D(str(notional_qty)) * 10_000) / 10_000
        hand = (allowed + free_btc) / 4
        intent = (-1, ap, min(hand, free_btc)) if float(sell_lower) < bid < float(sell_upper) else (
            (1, bp, min(hand, allowed)) if float(buy_lower) < ask < float(buy_upper) else None)
        if intent and intent[2] > .0001:
            return intent[0], intent[1], int(D(str(intent[2])) * 10_000) * 10_000
        return None

    round_number = 0
    source_round = payload['begin']
    expected, intent_time, expected_cancel = None, None, None
    results_end = run['terminal']['at']
    previous = payload['begin']
    for tag, at, *items in run['journal']:
        assert previous <= at <= results_end
        previous = at
        apply(at)
        journal_counts[tag] += 1
        if tag == 'fill':
            *reported, fee = items
            expected_fill = qualified.popleft()
            assert (at, *reported, D(fee)) == expected_fill
            journal_counts[items[4]] += 1
            continue
        assert not qualified
        if tag == 'round':
            assert expected is None and not expected_cancel
            round_number += 1
            source_round = at
        elif tag == 'account':
            assert at == source_round + 1_000_000 + delay
            funds, coins = available()
            assert (D(items[0]), items[1]) == (funds, coins)
        elif tag == 'ticker':
            assert at == source_round + 1_000_000 + 2*delay
            assert items == [quote[:3], quote[5], quote[3]]
            expected = source_decision(quote[3], quote[5], funds, coins)
            intent_time = at + 3*delay
        elif tag in ('order', 'reject'):
            assert at == intent_time
            if tag == 'reject':
                assert items[-1] == 'minimum_notional' and D(items[1] * items[2])/FACTOR < 10
                assert tuple(items[:3]) == expected
                expected = None
                continue
            oid, side, limit, remaining, witness = items
            assert (side, limit, remaining) == expected, (at, (side, limit, remaining), expected, funds, coins)
            expected = None
            free_cash, free_base = available()
            assert ((D(limit * remaining)/FACTOR*(1+FEE) <= free_cash) if side == 1 else remaining <= free_base)
            active[oid] = (side, limit, remaining, at)
            b = l2[bisect_right(book_times, at)-1]
            q = bids[bisect_right(quote_times, at)-1]
            selected = b if b[0] >= q[0] else q
            assert witness == selected[:3]
            if witness != previous_book:
                blocked_walk.clear()
                previous_book = witness
            for index in range(3 if side == 1 else 5, len(selected), 4):
                p, depth = selected[index:index+2]
                if oid not in active or side*p > side*limit:
                    break
                assert at-witness[1] <= 2_000_000
                used = blocked_walk[side, p]
                qty = min(active[oid][2], depth - used)
                if qty:
                    blocked_walk[side, p] += qty
                    execute(oid, p, qty, 'taker', [*witness, index, used], at)
        elif tag == 'orders':
            assert round_number % 20 == 0 and len(items) == 1 and list(active) == items[0]
            expected_cancel = deque(items[0])
        elif tag == 'cancel':
            oid, still_open = items
            assert expected_cancel.popleft() == oid
            assert (active.pop(oid, None) is not None) == still_open
        else:
            raise ValueError(tag)

    apply(results_end)
    terminal = run['terminal']
    assert results_end == payload['end']-1 and not qualified
    assert terminal['final_mark_quote'] == quote and terminal['base_atoms'] == base
    assert base == sum(qty for qty, _ in bought) and list(bought) == [tuple(x) for x in terminal['fifo']]
    assert cash == D(terminal['cash_usdt']) and fee_total == D(terminal['fees_paid_usdt'])
    assert len(active) == len(terminal['pending'])
    for order in terminal['pending']:
        assert active[order['id']] == (order['side'], order['price'], order['remaining'], order['at'])
    for c in terminal['fifo_closed']:
        assert clips[c['order']] == [c['qty'], D(c['gross']), D(c['fees'])]
    assert len(clips) == len(terminal['fifo_closed'])
    marked_gross, marked_net = mark()
    for value, field in [(marked_gross, 'gross_mark_pnl_usdt'), (marked_net, 'net_mark_pnl_usdt'),
                         (extrema[2], 'gross_drawdown_usdt'), (extrema[3], 'net_drawdown_usdt')]:
        assert value == D(terminal[field]), (value, terminal[field])
    closed_gross = sum((v[1] for v in clips.values()), D(0))
    closed_fees = sum((v[2] for v in clips.values()), D(0))
    return {'arguments': run['arguments'], 'api_delay_ms': delay//1000, 'closed_sell_orders': len(clips),
            'gross_wins': sum(v[1] > 0 for v in clips.values()), 'net_wins': sum(v[1] > v[2] for v in clips.values()),
            'closed_gross_pnl_usdt': closed_gross, 'closed_fees_usdt': closed_fees,
            'closed_net_pnl_usdt': closed_gross-closed_fees, 'marked_gross_pnl_usdt': marked_gross,
            'marked_net_pnl_usdt': marked_net, 'gross_drawdown_usdt': extrema[2], 'net_drawdown_usdt': extrema[3],
            'terminal_btc': D(base)/100_000_000, 'terminal_cash_usdt': cash, 'terminal_pending_orders': len(active),
            'total_paid_fees_usdt': fee_total, 'verified_events': journal_counts, 'closed_ledger': terminal['fifo_closed']}


if __name__ == '__main__':
    packed = json.loads(gzip.decompress(raw('input5497.json.gz')))
    receipt = json.loads(gzip.decompress(raw('receipt5497.json.gz')))
    assert digest('receipt5497.json.gz') == digest('repeat5497.json.gz')
    assert receipt['input_sha256'] == digest('input5497.json.gz')
    assert receipt['worker_sha256'] == digest('replay5497.py')
    assert (packed['source'], packed['published_arguments'], packed['provenance']['source']) == source()
    for file in ('trades', 'quotes', 'book_snapshot_5'):
        assert digest(file+'.csv.gz') == packed['provenance'][file]['sha256']
    results = [audit(packed, scenario) for scenario in receipt['results']]
    report = {'strategy_id': 5497, 'name': 'Polling price buy and sell', 'venue': 'Binance BTCUSDT spot',
              'scope': {'start_utc': datetime.fromtimestamp(packed['begin']/1_000_000, UTC).isoformat(),
                        'end_exclusive_utc': datetime.fromtimestamp(packed['end']/1_000_000, UTC).isoformat(),
                        'started_flat_usdt': CASH, 'fee_model_per_side_in_quote_currency': FEE,
                        'minimum_notional_assumption_usdt': 10, 'anchor_quote': packed['anchor_quote'],
                        'published_arguments': packed['published_arguments'], 'causal_arguments': packed['causal_arguments'],
                        'primary_api_delay_ms': 200,
                        'limits': 'The unchanged strategy was tested on one configured BTC_USDT object. '
                                  'The active variant fixed the two custom BTC price bands 2% either side '
                                  'of the last prestart midpoint. Published bands are an unchanged flat control. '
                                  'Passive fills require strict side-correct signed through-prints and bounded volume. '
                                  'Taker fills require observed causal depth. Costs are a symmetric 10-bp quote benchmark. '
                                  'Closed wins are grouped by executed sell order with FIFO entry costs. '
                                  'Terminal inventory is marked at spot midpoint and is not force-filled.'},
              'provenance': packed['provenance'], 'verification': {'journal_sha256': digest('receipt5497.json.gz'),
                  'byte_identical_repeat': True, 'input_sha256': digest('input5497.json.gz'),
                  'stage_sha256': digest('stage5497.py'), 'worker_sha256': digest('replay5497.py'),
                  'independent_verifier_sha256': digest('verify5497.py')}, 'results': results}
    file = 'fmz-native-round59-5497-binance-btc-spot.json'
    (ROOT/file).write_bytes((json.dumps(report, indent=2, ensure_ascii=False, default=str)+'\n').encode())
    print(file, digest(file))
