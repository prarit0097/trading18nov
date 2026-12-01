import ast
import bisect
import csv
import gzip
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DAY = int(datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp()) * 1_000_000
LATENCY = 25_000
SECOND = 1_000_000
LEVELS = ((.003, .0001), (.006, .0002), (.009, .0003))
GUARD_LOWER, GUARD_UPPER = .003, .01


def file_rows(name):
    with gzip.open(ROOT / name, 'rt', newline='') as stream:
        yield from csv.reader(stream)


def books(name):
    rows = file_rows(name)
    headers = next(rows)
    assert headers[:4] == ['exchange', 'symbol', 'timestamp', 'local_timestamp']
    data = []
    for row in rows:
        if not all(row[4:]):
            continue
        stamp = max(int(row[2]), int(row[3]))
        depths = list(map(float, row[4:]))
        data.append((stamp, [(depths[k], depths[k + 1]) for k in range(0, 20, 4)],
                     [(depths[k], depths[k + 1]) for k in range(2, 20, 4)]))
    data.sort(key=lambda x: x[0])
    return [r[0] for r in data], data


def trades(name):
    rows = file_rows(name)
    assert next(rows) == ['exchange', 'symbol', 'timestamp', 'local_timestamp', 'id', 'side', 'price', 'amount']
    data = [(max(int(x[2]), int(x[3])), int(x[2]), x[4], x[5], float(x[6]), float(x[7])) for x in rows]
    data.sort(key=lambda x: x[0])
    return [r[0] for r in data], data


def before(lane, stamp):
    times, values = lane
    offset = bisect.bisect_right(times, stamp) - 1
    return values[offset] if offset >= 0 else None


def match(depth, size):
    remaining, gross = size, 0.
    for price, amount in depth:
        amount = min(amount, remaining)
        gross += amount * price
        remaining -= amount
        if remaining <= 1e-12:
            return gross / size
    return None


def inputs_from_source():
    code = ast.parse((ROOT / 'controller.py').read_text())
    definitions = next(n.body for n in code.body if isinstance(n, ast.ClassDef) and n.name == 'XEMMMultipleLevelsConfig')
    defaults = {n.target.id: n.value.keywords[0].value.value for n in definitions if isinstance(n, ast.AnnAssign)
                and isinstance(n.value, ast.Call) and n.value.keywords[0].arg == 'default'}
    assert defaults['maker_connector'] == 'mexc' and defaults['maker_trading_pair'] == defaults['taker_trading_pair'] == 'PEPE-USDT'
    assert defaults['buy_levels_targets_amount'] == defaults['sell_levels_targets_amount'] == '0.003,10-0.006,20-0.009,30'
    assert defaults['min_profitability'] == GUARD_LOWER and defaults['max_profitability'] == GUARD_UPPER
    return defaults


def main():
    date = sys.argv[1] if len(sys.argv) > 1 else '2026-11-01'
    day = int(datetime.fromisoformat(date).replace(tzinfo=timezone.utc).timestamp()) * SECOND
    prefix = '' if day == DAY else date + '-'
    maker = books(prefix + 'okx-book.csv.gz')
    taker = books(prefix + 'binance-book.csv.gz')
    prints, rows = trades(prefix + 'okx-trades.csv.gz')
    defaults = inputs_from_source()
    counts = Counter()
    live = {}
    first_notes = {}
    decisions = {}
    own_orders = 0
    start = day + SECOND
    end = day + 86_400 * SECOND
    indices = range(start, end - SECOND, SECOND)
    for now in indices:
        m = before(maker, now)
        t = before(taker, now)
        if m is None or t is None:
            continue
        if not first_notes:
            first_notes = {'initial_maker_book': m, 'initial_taker_book': t, 'first_control': now}
        source_mid = (t[1][0][0] + t[2][0][0]) / 2  # Mid from public selected rate-oracle source.
        for side, key in (('buy', 2), ('sell', 1)):
            for level, size in LEVELS:
                name = (side, level)
                simulated = match(t[key], size)
                if simulated is None:
                    counts['taker_quote_insufficient'] += 1
                    continue
                fee_ratio = simulated / source_mid * .0018
                target = simulated / (1 + level + fee_ratio if side == 'buy' else 1 - level - fee_ratio)
                maker_price = int(target * 10) / 10
                order = live.get(name)
                if order:
                    price = order['limit']
                    gross = (simulated - price if side == 'buy' else price - simulated) / price
                    if not level - GUARD_LOWER <= gross - fee_ratio <= level + GUARD_UPPER:
                        counts['cancel'] += 1
                        retained = now + LATENCY
                        live.pop(name)
                    else:
                        retained = now + SECOND
                else:
                    acceptance = now + LATENCY
                    bm = before(maker, acceptance)
                    if acceptance - bm[0] > 2_000_000:
                        counts['quote_older_than_two_seconds_at_submission'] += 1
                    if (maker_price >= bm[1][0][0]) if side == 'buy' else (maker_price <= bm[2][0][0]):
                        counts['limit_marketability_needs_separate_fixture'] += 1
                        if counts['limit_marketability_needs_separate_fixture'] <= 3:
                            decisions.setdefault('marketable_sources', []).append((now, side, level, maker_price, bm))
                        continue
                    own_orders += 1
                    order = {'client_id': own_orders, 'side': side, 'target': level, 'base_amount': size, 'decision': now,
                             'accepted': acceptance, 'limit': maker_price, 'taker_model_quote_at_creation': simulated,
                             'creation_maker_depth': bm, 'creation_taker_depth': t}
                    live[name] = order
                    retained = now + SECOND
                watch = max(now, order['accepted'])
                lo = bisect.bisect_right(prints, watch)
                hi = bisect.bisect_right(prints, retained)
                for trade in rows[lo:hi]:
                    visible, exchange, _, pressure, price, amount = trade
                    if exchange <= order['accepted'] or pressure == side:
                        continue
                    price_through = price < order['limit'] if side == 'buy' else price > order['limit']
                    if not price_through:
                        continue
                    counts['price_through_witnesses'] += 1
                    if amount < size or visible - exchange > 2_000_000:
                        counts['too_small_or_stale_trade'] += 1
                        continue
                    current_taker_book = before(taker, visible + LATENCY)
                    if visible + LATENCY - current_taker_book[0] > 500_000:
                        counts['taker_book_too_old_at_hedge'] += 1
                        continue
                    hedge_price = match(current_taker_book[key], size)
                    if hedge_price is None:
                        counts['taker_hedge_insufficient'] += 1
                        continue
                    decisions.setdefault('candidates', []).append({'maker_order': order, 'through_print': trade,
                          'hedge_book': current_taker_book, 'hedge_price': hedge_price, 'control_at_witness': now,
                          'live_at_witness': [[list(k), o['client_id'], o['decision']] for k, o in live.items()],
                          'cancel_effective': retained if retained == now + LATENCY else None})
                    live.pop(name, None)
                    break
        if decisions.get('candidates'):
            break
    result = {'published_defaults': defaults, 'date': date, 'launch_first_valid_utc_second': first_notes,
              'levels': LEVELS, 'lower_gap': GUARD_LOWER, 'upper_gap': GUARD_UPPER,
              'modeled_order_and_cancel_latency_us': LATENCY, 'counts': dict(counts),
              'last_control_us': now, 'orders_in_scope': own_orders, **decisions}
    (ROOT / (prefix + 'screen5986.json')).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print({k: v for k, v in result.items() if k in ('counts', 'orders_in_scope', 'last_control_us')})
    print('Candidates', len(decisions.get('candidates', [])))
    if decisions.get('candidates'):
        print(decisions['candidates'][0])


if __name__ == '__main__':
    main()
