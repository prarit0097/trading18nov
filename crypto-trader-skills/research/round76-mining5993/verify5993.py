import csv
import gzip
import json
import sys
from array import array
from datetime import datetime
from decimal import Decimal as D

from replay5993 import ROOT, TAPES, DEADBAND, TARGET, LATENCY, SECOND, executable_source, hash_file, write


DATE = '2026-09-01'


def records(file):
    with gzip.open(file, 'rt', newline='') as archive:
        yield from csv.DictReader(archive)


def native(file):
    with gzip.open(ROOT / file, 'rt') as archive:
        for line in archive:
            if line.strip():
                received, message = line.split(' ', 1)
                yield int(datetime.fromisoformat(received).timestamp() * SECOND), received, json.loads(message)


def quote_receipts(file, fill_time, next_check_us):
    earliest, next_state = None, None
    for row in records(file):
        ex_time, receive = int(row['timestamp']), int(row['local_timestamp'])
        if fill_time <= ex_time <= fill_time + 150_000:
            if earliest is None or ex_time < int(earliest['timestamp']):
                earliest = row
        if max(ex_time, receive) <= next_check_us and all(v for k,v in row.items() if k.endswith('.price') or k.endswith('.amount')):
            next_state = row
        elif receive > next_check_us + SECOND:
            break
    return earliest, next_state


def as_lane(row):
    ex_time, receive = int(row['timestamp']), int(row['local_timestamp'])
    pos = max(ex_time, receive)
    vals = [float(row[f'{side}[{i}].{col}']) for i in range(5) for side in ('asks','bids') for col in ('price','amount')]
    return [pos], [(pos, ex_time, receive, array('d', vals))]


def main():
    left = ROOT / f'{DATE}-candidate5993.json'
    right = ROOT / f'{DATE}-candidate5993-repeat.json'
    assert hash_file(left) == hash_file(right)
    case = json.loads(left.read_bytes())
    maker, hedge = case['maker_order'], case['balance_request']
    obs = case['maker_witness']
    assert maker['venue'] == 'okx' and maker['is_buy'] and maker['order_type'] == 'limit_maker'
    assert hedge['venue'] == 'binance' and not hedge['is_buy'] and hedge['order_type'] == 'market'
    assert maker['modeled_arrival_us'] < obs[1] and maker['cancel'] is None
    okx_trade = next({'received_us': t, 'capture_utc': receipt, 'event': r}
                     for t, receipt, envelope in native('okx-native-1107.jsonl.gz') for r in envelope['data'] if r['tradeId'] == '1052000154')
    assert okx_trade['event']['count'] == '7' and int(okx_trade['event']['ts']) * 1000 == obs[1]
    assert D(okx_trade['event']['sz']) == D('.0029765') > D(maker['actual_quantity'])
    assert D(okx_trade['event']['px']) == D(obs[5]) < D(maker['actual_price']) and okx_trade['event']['side'] == 'sell'
    assert okx_trade['received_us'] <= hedge['decision_us'] < okx_trade['received_us'] + SECOND
    assert hedge['modeled_arrival_us'] == hedge['decision_us'] + LATENCY
    next_check_us = (int(case['balance_timer']) + 1) * SECOND
    first_book, taker_follow = quote_receipts(TAPES / f'{DATE}-binance-book.csv.gz', hedge['modeled_arrival_us'], next_check_us)
    _, maker_follow = quote_receipts(TAPES / f'{DATE}-okx-book.csv.gz', hedge['modeled_arrival_us'], next_check_us)
    fill_t = int(first_book['timestamp'])
    depth, tickers = None, []
    for _, receipt, envelope in native('binance-native-1108.jsonl.gz'):
        data = envelope['data']
        if envelope['stream'].endswith('depth@100ms') and data['E'] == fill_t:
            depth = {'receipt': receipt, 'exchange_us': fill_t, 'U': data['U'], 'u': data['u'], 'bids': data['b']}
        if envelope['stream'].endswith('bookTicker'):
            tickers.append({'receipt': receipt, **data})
    assert depth is not None
    last_ticker = max((v for v in tickers if depth['U'] <= v['u'] <= depth['u']), key=lambda v: v['u'])
    direct = next((D(p),D(a)) for p,a in depth['bids'] if D(p) == D(first_book['bids[0].price']))
    assert direct == (D(last_ticker['b']), D(last_ticker['B'])) == (D(first_book['bids[0].price']), D(first_book['bids[0].amount']))
    hedge_qty = D(hedge['actual_quantity'])
    assert direct[1] >= hedge_qty and hedge_qty * direct[0] >= 5 and hedge_qty % D('.00001') == 0
    assert D(case['balance_after_maker']['binance']['BTC']) >= hedge_qty

    maker_print_tape = TAPES / f'{DATE}-okx-trades.csv.gz'
    for active in case['still_tracked_at_rebalance_request']:
        if active['rejected']:
            continue
        placed = active['modeled_arrival_us']
        for row in records(maker_print_tape):
            et, pr = int(row['timestamp']), D(row['price'])
            if et <= placed:
                continue
            if et > next_check_us:
                break
            aggressor, limit = row['side'], D(active['actual_price'])
            assert not ((aggressor == 'sell' and pr < limit) if active['is_buy'] else (aggressor == 'buy' and pr > limit))

    maker_qty, maker_price, sell_price = map(D, (maker['actual_quantity'], maker['actual_price'], direct[0]))
    actual_fee_rate_maker, actual_fee_rate_taker = D('.0008'), D('.001')
    maker_fee_btc = maker_qty * actual_fee_rate_maker
    acquired_btc = maker_qty - maker_fee_btc
    taker_net_usdt = hedge_qty * sell_price * (1 - actual_fee_rate_taker)
    dust = acquired_btc - hedge_qty
    assert 0 < dust <= DEADBAND and dust < D('.00001')

    delta_cash = taker_net_usdt - maker_qty * maker_price
    matched_gross = hedge_qty * (sell_price - maker_price)
    matched_fee = (hedge_qty * (maker_price / (1 - actual_fee_rate_maker) - maker_price)
                   + hedge_qty * sell_price * actual_fee_rate_taker)
    matched_net = matched_gross - matched_fee
    residual_mark = dust * (sell_price - maker_price / (1 - actual_fee_rate_maker))
    economic_net = delta_cash + dust * sell_price
    assert abs(matched_net + residual_mark - economic_net) < D('1e-23')

    seam = executable_source()
    host = seam(as_lane(maker_follow), as_lane(taker_follow), next_check_us)
    host._current_timestamp = next_check_us / SECOND
    host.maker.balances = {key: D(value) for key, value in case['balance_after_maker']['okx'].items()}
    host.taker.balances = {key: D(value) for key, value in case['balance_after_maker']['binance'].items()}
    host.taker.balances['BTC'] -= hedge_qty
    host.taker.balances['USDT'] += taker_net_usdt
    assert host.maker.balances['BTC'] + host.taker.balances['BTC'] == TARGET + dust
    host._balance_flag = True
    assert host.check_balance(host.pair) is None and not host._balance_flag
    host.min_order_amount = D(0)
    zero = host.check_balance(host.pair)
    assert zero is not None and not zero[2]
    qty_step = host.maker.qty_step if zero[0] else host.taker.qty_step
    zero_rounded_request = ((zero[3] * D(1 - host._tol_o)) // qty_step) * qty_step
    min_qty = host.maker.min_qty if zero[0] else host.taker.min_qty
    assert zero_rounded_request < min_qty

    result = {'id': 5993, 'source_derived_replay_identical_sha256': hash_file(left), 'maker_native_through_receipt': okx_trade,
              'modeled_native_taker_fill_us': fill_t, 'min_latency_us': LATENCY, 'extra_to_next_venue_event_us': fill_t - hedge['modeled_arrival_us'],
              'taker_native_receipt': {k:v for k,v in depth.items() if k!='bids'}, 'taker_native_same_sequence_bookticker': last_ticker,
              'book_supported_sell_price': str(sell_price), 'book_supported_sell_qty': str(hedge_qty), 'displayed_btc_at_price': str(direct[1]),
              'maker_gross_qty': str(maker_qty), 'maker_fee_btc': str(maker_fee_btc), 'maker_credit_btc': str(acquired_btc),
              'residual_btc': str(dust), 'aggregate_btc_after': str(TARGET + dust), 'settled_to_configured_deadband': True,
              'earliest_next_balance_check_us': next_check_us, 'still_tracked_replacement_through_prints_before_next_check': 0,
              'default_zero_deadband_would_request_additional_btc_sell_under_minimum': str(zero_rounded_request),
              'execution_assumption': 'Private arrival and queue are unmeasured. One public same-taker through-print supports the modeled post-only fill, and the first subsequent Binance venue event after a fixed dispatch lag supports the inventory restore MARKET. The receipt-clock view for the strategy decision is independent from the venue clock of modeled matching.',
              'realized': {'gross_usdt': str(matched_gross), 'fees_usdt': str(matched_fee), 'net_usdt': str(matched_net)},
              'marks': {'cash_delta_usdt': str(delta_cash), 'open_residual_at_taker_bid_usdt': str(dust * sell_price),
                        'unrealized_residual_pnl_usdt': str(residual_mark), 'combined_trading_equity_net_usdt': str(economic_net)},
              'external_mining_reward': 'unmeasured'}
    write(sys.argv[1] if len(sys.argv)>1 else 'verified5993.json', result)
    print('Verified strict aggressive maker witness, native Binance market rebalance, realized and residual accounting, and the source deadband decision.')


if __name__=='__main__':
    main()
