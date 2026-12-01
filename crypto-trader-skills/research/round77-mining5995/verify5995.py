import csv
import gzip
import json
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal as D

from replay5995 import DATE, FEE, LATENCY, ROOT, SECOND, SPOT, TAPES, hash_file, write


def load_native(tape):
    found = {}
    for name in sorted({event['trade'][9] for event in tape}):
        with gzip.open(ROOT / name, 'rt') as file:
            for line in file:
                if not line.strip():
                    continue
                stamp, raw = line.split(' ', 1)
                for row in json.loads(raw).get('data', []):
                    found[row['tradeId']] = (int(datetime.fromisoformat(stamp).timestamp() * SECOND), row, name)
    return found


def match_books(path, accepted, mark_at):
    max_lookup = max(max(accepted), mark_at)
    states = dict.fromkeys(accepted)
    final = None
    with gzip.open(path, 'rt', newline='') as stream:
        for row in csv.DictReader(stream):
            generated, seen = int(row['timestamp']), int(row['local_timestamp'])
            if seen > max_lookup + 2 * SECOND:
                break
            if not row['asks[0].price'] or not row['bids[0].price']:
                continue
            for instant, before in states.items():
                if generated <= instant and (before is None or generated >= int(before['timestamp'])):
                    states[instant] = row
            if max(generated, seen) <= mark_at and (final is None or seen >= int(final['local_timestamp'])):
                final = row
    assert final and all(states.values())
    return states, final


def main():
    left, right = ROOT / 'source-replay5995.json', ROOT / 'source-replay5995-repeat.json'
    assert hash_file(left) == hash_file(right)
    source_case = json.loads(left.read_bytes())
    tape = source_case['fills']
    assert len(tape) == 6
    raw = load_native(tape)
    witnessed_ids, consumed = [], Counter()
    volume_used = Counter()
    sell_qty, buy_gross_qty = D(0), D(0)
    buy_btc_fee, sell_quote_fee = D(0), D(0)
    proceeds, outlay = D(0), D(0)
    latest = max(e['trade'][0] for e in tape)
    opening_accepts = sorted({row['order_at_fill']['accepted'] for row in tape})
    archive = TAPES / f'{DATE}-okx-book.csv.gz'
    causal_books, mark = match_books(archive, opening_accepts, latest)
    for fill in tape:
        offer = fill['order_at_fill']
        t, venue_time, receive, ident, pressure, tape_price, tape_qty, count, seq, file = fill['trade']
        seen, native, partition = raw[ident]
        px, q = D(offer['price']), D(fill['quantity'])
        assert t == max(venue_time, receive) and receive == seen
        assert file == partition and venue_time == int(native['ts']) * 1000
        assert native['instId'] == SPOT and native['source'] == '0' and native['side'] == pressure and D(native['px']) == D(tape_price)
        assert D(native['sz']) == D(tape_qty) and int(native['count']) == count and native['seqId'] == seq
        assert offer['accepted'] == offer['creation_timestamp'] + LATENCY < venue_time
        if offer['cancel'] is not None:
            assert venue_time < offer['cancel']
        ord_book = causal_books[offer['accepted']]
        if offer['is_buy']:
            assert pressure == 'sell' and px > D(tape_price)
            assert px < D(ord_book['asks[0].price'])
            assert fill['fee_asset'] == 'BTC' and D(fill['fee_amount']) == q * FEE
            buy_gross_qty += q
            buy_btc_fee += q * FEE
            outlay += q * px
        else:
            assert pressure == 'buy' and px < D(tape_price)
            assert px > D(ord_book['bids[0].price'])
            assert fill['fee_asset'] == 'USDT' and D(fill['fee_amount']) == q * px * FEE
            sell_qty += q
            sell_quote_fee += q * px * FEE
            proceeds += q * px
        assert q % D('.00000001') == 0 and px % D('.1') == 0
        volume_used[ident] += q
        assert volume_used[ident] <= D(tape_qty)
        consumed[offer['client_order_id']] += q
        assert consumed[offer['client_order_id']] + D(offer['left']) == D(offer['quantity'])
        witnessed_ids.append({'id': ident, 'side': pressure, 'native_price': tape_price, 'native_size': tape_qty,
                              'modeled_fill_qty': str(q), 'order': offer['client_order_id'], 'exchange_us': venue_time,
                              'native_receipt_us': receive, 'receipt': partition, 'initial_native_book': {
                                  'exchange_us': int(ord_book['timestamp']), 'best_bid': ord_book['bids[0].price'],
                                  'best_ask': ord_book['asks[0].price']}})
    assert all(sum_for_order in (sell_qty, buy_gross_qty) for sum_for_order in consumed.values())
    assert sell_qty == D('.0001') and buy_gross_qty == D('.00014913')
    buy_net_qty = buy_gross_qty - buy_btc_fee
    assert buy_net_qty > sell_qty
    matched_gross = proceeds - outlay / buy_gross_qty * sell_qty
    matched_fee = sell_quote_fee + (outlay / buy_net_qty - outlay / buy_gross_qty) * sell_qty
    matched_net = matched_gross - matched_fee
    residual = buy_net_qty - sell_qty
    last_mid = (D(mark['bids[0].price']) + D(mark['asks[0].price'])) / 2
    residual_profit = residual * (last_mid - outlay / buy_net_qty)
    delta_cash = proceeds - sell_quote_fee - outlay
    for asset, delta in (('USDT', delta_cash), ('BTC', residual)):
        assert D(source_case['ending_balances'][asset]) - D(source_case['seed_balances'][asset]) == delta
    assert abs(delta_cash + residual * last_mid - (matched_net + residual_profit)) < D('1e-23')

    result = {'repeat_replay_sha256': hash_file(left), 'matched_btc': str(sell_qty), 'buy_gross_btc': str(buy_gross_qty),
              'buy_fee_btc': str(buy_btc_fee), 'sell_fee_usdt': str(sell_quote_fee), 'unpaired_btc': str(residual),
              'matched_realized': {'gross_usdt': str(matched_gross), 'fees_usdt': str(matched_fee), 'net_usdt': str(matched_net)},
              'end_marked': {'cash_delta_usdt': str(delta_cash), 'mid_usdt': str(last_mid), 'mark_venue_us': mark['timestamp'],
                             'unpaired_position_usdt': str(residual * last_mid), 'unpaired_pnl_usdt': str(residual_profit),
                             'combined_trading_equity_net_usdt': str(delta_cash + residual * last_mid)},
              'verified_complete_order_ids': sorted(consumed), 'witness_reports': witnessed_ids, 'reward_payout': 'unmeasured'}
    write(sys.argv[1] if len(sys.argv)>1 else 'verified5995.json', result)
    print('Independent six native fills, matched rotation and cash verified', matched_gross, matched_fee, matched_net, 'residual', residual)


if __name__ == '__main__':
    main()
