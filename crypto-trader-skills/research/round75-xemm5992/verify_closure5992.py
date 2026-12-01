import asyncio
import csv
import gzip
import json
import sys
from array import array
from decimal import Decimal as D
from types import SimpleNamespace as NS

from replay5992 import ROOT, LATENCY, SIZE, TradeType, hash_file, original_methods


def read(name):
    return json.loads((ROOT / name).read_bytes())


def unpack(receipt):
    t, exchange, capture, asks, bids = receipt
    rows = array('d', [float(value) for a, b in zip(asks, bids, strict=True) for value in (*a, *b)])
    return [t], [(t, exchange, capture, rows)]


def same_taker_view(date, stamp, expected):
    path = ROOT / f'{date}-binance-book25.csv.gz'
    record = None
    with gzip.open(path, 'rt', newline='') as stream:
        reader = csv.DictReader(stream)
        for line in reader:
            visible = max(int(line['timestamp']), int(line['local_timestamp']))
            if visible > stamp:
                break
            if all(line[key] for key in reader.fieldnames[4:]):
                record = line
    assert record is not None
    visible = max(int(record['timestamp']), int(record['local_timestamp']))
    assert visible == expected[0]
    for side, index in (('asks', 3), ('bids', 4)):
        for slot, (price, size) in enumerate(expected[index]):
            assert D(record[f'{side}[{slot}].price']) == D(price)
            assert D(record[f'{side}[{slot}].amount']) == D(size)


async def main():
    close = read('2026-09-01-0.25-settlement5992.json')
    traced = read(close['candidate'])
    cycle = traced['case']
    opening, hedge = cycle['order'], cycle['hedge']
    raw = close['maker_single_taker_order_print']
    position = NS(**{**opening, 'quantity': D(opening['quantity']), 'price': D(opening['price']), 'filled_quantity': D(0)})
    assert opening['accepted'] < int(raw['ts']) * 1000 <= raw['modeled_source_event_us']
    assert position.cancel is None
    same_taker_view(traced['date'], raw['modeled_source_event_us'], hedge['order_view_book'])
    V1, Active = original_methods()
    worker = V1(unpack(opening['order_view_book']), unpack(hedge['order_view_book']), raw['modeled_source_event_us'], D(traced['threshold_percent']), Active)
    maker_id = position.client_order_id
    worker.orders[maker_id] = worker.active[maker_id] = position
    worker._maker_to_taker_order_ids[maker_id] = []
    maker_fill = NS(order_id=maker_id, exchange_trade_id=raw['tradeId'], trade_type=TradeType.BUY, amount=position.quantity, price=position.price)
    assert D(raw['sz']) >= maker_fill.amount and maker_fill.amount == SIZE

    worker.did_fill_order(maker_fill)
    await worker._hedge_maker_order_task
    worker.did_complete_buy_order(NS(order_id=maker_id))
    position.complete = True
    position.filled_quantity = position.quantity
    worker.active.pop(maker_id)
    taker_id, = worker._maker_to_taker_order_ids[maker_id]
    taker = worker.orders[taker_id]
    assert taker.price == D(hedge['price']) == D(close['taker_limit'])
    assert taker.quantity == D(hedge['quantity']) == position.quantity
    assert taker.order_type == 'limit' and taker.venue == 'binance' and not taker.is_buy
    assert taker.accepted == raw['modeled_source_event_us'] + LATENCY == close['earliest_hedge_fill_us']
    assert worker.has_active_taker_order(worker.pair)
    assert worker._taker_to_maker_order_ids[taker_id] == maker_id
    worker.did_fill_order(maker_fill)
    assert len(worker.orders) == 2, 'The v1 source must de-duplicate an identical maker trade ID'

    worker.t = close['archived_binance_fill_event_us']
    assert 0 <= worker.t - taker.accepted <= 150_000
    confirmed, = close['taker_fill_rows']
    assert D(confirmed['size']) == taker.quantity and D(confirmed['direct_confirmed_size']) >= taker.quantity
    assert D(confirmed['price']) >= taker.price
    taker.complete = True
    taker.filled_quantity = taker.quantity
    worker.did_complete_sell_order(NS(order_id=taker_id, base_asset_amount=taker.quantity, base_asset='BTC', quote_asset='USDT'))
    assert not worker._taker_to_maker_order_ids and not worker._maker_to_taker_order_ids
    assert not worker._maker_to_hedging_trades
    assert not worker._ongoing_hedging and not worker._order_fill_buy_events and not worker._order_fill_sell_events

    maker_notional = position.quantity * position.price
    taker_notional = taker.quantity * D(confirmed['price'])
    maker_fee_btc = position.quantity * D('.0008')
    taker_fee_usdt = taker_notional * D('.001')
    fees = maker_fee_btc * position.price + taker_fee_usdt
    assert taker_notional - maker_notional == D(close['gross_usdt'])
    assert fees == D(close['fees_usdt']) and taker_notional - maker_notional - fees == D(close['net_usdt'])
    result = {'scored_case': close['candidate'], 'settlement_verified': True, 'native_maker_receipt_us': raw['modeled_source_event_us'],
              'taker_accepted_earliest_us': taker.accepted, 'modeled_native_taker_fill_us': worker.t,
              'source_callback_join_cleared': True, 'duplicate_maker_event_ignored': True,
              'same_quote_used_at_both_capture_receipts': True, 'matched_base_qty': str(position.quantity),
              'ending_combined_gross_base_change': '0', 'maker_fee_base_btc': str(maker_fee_btc),
              'realized_quote_change_after_taker_fee_before_btc_fee_valuation': str(taker_notional - maker_notional - taker_fee_usdt),
              'possible_opposite_maker_limit_baseline': cycle['open_opposite_order'],
              'settlement_sha256': hash_file(ROOT / '2026-09-01-0.25-settlement5992.json')}
    target = sys.argv[1] if len(sys.argv) > 1 else 'verified-closure5992.json'
    (ROOT / target).write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Verified original V1 fill, hedge LIMIT, duplicate-event suppression and both-side completion cleanup.')


if __name__ == '__main__':
    asyncio.run(main())
