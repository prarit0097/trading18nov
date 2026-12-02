from collections import Counter
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys


def notional(order):
    return order['DealAmount'] * order['AvgPrice']


def reconcile(receipt):
    venues = ['HTX', 'OKX']
    funded = receipt['funded']
    maker = Decimal(funded['fee_maker_pct']) / 100
    taker = Decimal(funded['fee_taker_pct']) / 100
    start, stop = receipt['start'], receipt['end']
    initial = {venue['Id']: venue for venue in receipt['first_snapshot'][1]}
    final = {venue['Id']: venue for venue in receipt['terminal_snapshot'][1]}
    assert receipt['first_snapshot'][0] == start and receipt['terminal_snapshot'][0] == stop
    orders, fees, accounting = {}, {}, {}
    for entry in receipt['nativeAdministrativeReads']:
        venue = entry['venue']
        history = [order for read in entry['reads'] if read['method'] != 'GetAccount'
                   for order in read['value']]
        orders[venue] = {order['Id']: order for order in history}
        assert len(history) == len(orders[venue]) == 140
        before, after = [{row['Currency']: row for row in snap['Assets']} for snap in (initial[venue], final[venue])]
        assert before['BTC']['Amount'] == funded['btc'] and before['USDT']['Amount'] == funded['usdt']
        assert after['BTC']['Commission'] == 0
        cash = after['USDT']['Amount'] + after['USDT']['FrozenAmount']
        commission = after['USDT']['Commission']
        buys = [o for o in history if o['DealAmount'] and o['Type'] == 0]
        sells = [o for o in history if o['DealAmount'] and o['Type'] == 1]
        assert all(o['Status'] == 1 and o['DealAmount'] == o['Amount'] for o in buys + sells)
        assert all(o['AvgPrice'] <= o['Price'] for o in buys)
        assert all(o['AvgPrice'] >= o['Price'] for o in sells)
        equal_limit = [o for o in buys + sells if o['AvgPrice'] == o['Price']]
        buy_q, sell_q = [sum(o['DealAmount'] for o in limb) for limb in (buys, sells)]
        buy_n, sell_n = [sum(notional(o) for o in limb) for limb in (buys, sells)]
        maker_target = ((buy_n + sell_n) * taker - commission) / (taker - maker)
        subsets = [tuple(o['Id'] for o in seq) for size in range(len(equal_limit) + 1)
                   for seq in combinations(equal_limit, size) if sum(notional(o) for o in seq) == maker_target]
        assert len(subsets) == 1
        ids = set(subsets[0])
        fees[venue] = {o['Id']: notional(o) * (maker if o['Id'] in ids else taker) for o in history}
        assert sum(fees[venue].values()) == commission
        model_btc = funded['btc'] + buy_q - sell_q
        model_usdt = funded['usdt'] + sell_n - buy_n - commission
        assert model_btc == after['BTC']['Amount'] + after['BTC']['FrozenAmount']
        assert abs(model_usdt - cash) <= Decimal('0.00000000001')
        pending = [o for o in history if o['Status'] == 0]
        reserved = sum(o['Amount'] * o['Price'] * (1 + taker) for o in pending if o['Type'] == 0)
        assert reserved == after['USDT']['FrozenAmount']
        accounting[venue] = dict(buy_fills=len(buys), sell_fills=len(sells), buy_btc=buy_q, sell_btc=sell_q,
                                 buy_notional=buy_n, sell_notional=sell_n, maker_notional=maker_target,
                                 equal_limit_fills=len(equal_limit), maker_ids=sorted(ids),
                                 at_limit_taker_ids=sorted(o['Id'] for o in equal_limit if o['Id'] not in ids),
                                 total_commission_usdt=commission, final_btc=model_btc,
                                 final_frozen_usdt=reserved, final_usdt_with_reserve_native=cash,
                                 final_usdt_with_reserve_reconciled=model_usdt,
                                 pending_orders=pending)

    ledger = receipt['native_ledger']
    assert len(ledger) == len(receipt['trace']) == 280
    all_groups, equal_groups, excess = [], [], []
    group_states = Counter()
    for idx in range(0, len(ledger), 2):
        a, b = ledger[idx:idx + 2]
        t_a, t_b = receipt['trace'][idx:idx + 2]
        group_id = idx // 2 + 1
        assert a[3:5] == [1, group_id] and b[3:5] == [2, group_id]
        assert t_a['venue'] == 'HTX' and t_b['venue'] == 'OKX' and t_a['async'] and not t_b['async']
        assert t_a['end'] == t_b['start'] == a[1] and t_b['end'] == b[1]
        parts = [orders[venue][group_id] for venue in venues]
        for order, entry, trace in zip(parts, (a, b), (t_a, t_b)):
            assert (order['Time'], order['Type'], order['Price'], order['Amount']) == (entry[1], entry[2], entry[5], entry[6])
            assert (trace['method'] == 'Buy') == (entry[2] == 0)
        assert parts[0]['Type'] + parts[1]['Type'] == 1
        quantity = min(o['DealAmount'] for o in parts)
        same_size = quantity == max(o['DealAmount'] for o in parts)
        group_states['equal_complete' if same_size else 'both_complete_unequal' if quantity else 'unpaired'] += 1
        if quantity:
            buy, sell = sorted(parts, key=lambda order: order['Type'])
            gross = quantity * (sell['AvgPrice'] - buy['AvgPrice'])
            cost = sum(quantity * o['AvgPrice'] * (fees[v][group_id] / notional(o)) for v, o in zip(venues, parts))
            row = [group_id, quantity, gross, cost, gross - cost]
            all_groups.append(row)
            if same_size:
                equal_groups.append(row)
        for venue, order in zip(venues, parts):
            residue = order['DealAmount'] - quantity
            if residue:
                signed_btc = residue * (1 if order['Type'] == 0 else -1)
                excess.append([group_id, venue, signed_btc, -signed_btc * order['AvgPrice'],
                               residue * order['AvgPrice'] * (fees[venue][group_id] / notional(order))])

    def summarize(groups):
        return dict(groups=len(groups), btc=sum(row[1] for row in groups), gross=sum(row[2] for row in groups),
                    fees=sum(row[3] for row in groups), net=sum(row[4] for row in groups),
                    gross_wins=sum(row[2] > 0 for row in groups), net_wins=sum(row[4] > 0 for row in groups))

    hedged, exact = summarize(all_groups), summarize(equal_groups)
    residual_btc, residual_cash, residual_fees = [sum(row[i] for row in excess) for i in (2, 3, 4)]
    total_commission = sum(venue['total_commission_usdt'] for venue in accounting.values())
    assert hedged['fees'] + residual_fees == total_commission
    assert sum(venue['final_btc'] for venue in accounting.values()) == 2 * funded['btc'] + residual_btc
    total_cash = 2 * funded['usdt'] + hedged['gross'] + residual_cash - total_commission
    assert sum(venue['final_usdt_with_reserve_reconciled'] for venue in accounting.values()) == total_cash
    return dict(venue_accounting=accounting, group_states=group_states, whole_equal_groups=exact,
                whole_equal_group_ids=[row[0] for row in equal_groups], matched_group_slices=hedged,
                residual=dict(legs=len(excess), btc=residual_btc, gross_quote_cash=residual_cash, fees=residual_fees),
                total_commission_usdt=total_commission, total_reconciled_usdt_with_reserve=total_cash)


path = Path(sys.argv[1])
body = path.read_bytes()
receipt = json.loads(body, parse_float=Decimal)
assert receipt['strategy_id'] == 4807 and receipt['runtime_native_orders_sha256'] == 'bc2e0d916f013c0fcad1a705052e6e8a5bb46bba362010d0f20ca2411b193634'
report = reconcile(receipt)
report['receipt_sha256'] = sha256(body).hexdigest()
report['scope'] = ('Offline admission and terminal history reconciliation. Fee classes are uniquely inferred at '
                   'the simulator rates, assuming the engine rule that resting orders fill at limit. Native '
                   'Order.Time agrees with admission. The receipt does not expose per-fill timestamps. '
                   'Matched slices retain unmatched inventory and do not represent a flat whole-run outcome.')
print(json.dumps(report, indent=2, default=str))
