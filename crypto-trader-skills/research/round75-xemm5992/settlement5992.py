import csv
import gzip
import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from decimal import Decimal as D

from replay5992 import ROOT, TAPES, SECOND, hash_file


def native_binance_file(date, minute):
    filters = json.dumps([{'channel': kind, 'symbols': ['btcusdt']} for kind in ('depth', 'bookTicker')], separators=(',', ':'))
    query = urllib.parse.urlencode({'from': date, 'offset': minute, 'sliceSize': 10, 'filters': filters})
    uri = 'https://api.tardis.dev/v1/data-feeds/binance?' + query
    prefix = ROOT / f'{date}-binance-native-{minute:04d}.ndjson.gz'
    reused = TAPES / 'native-binance-quote786.jsonl.gz'
    if date == '2026-09-01' and minute == 786 and reused.exists():
        return reused, uri
    if not prefix.exists():
        req = urllib.request.Request(uri, headers={'Accept-Encoding': 'gzip'})
        with urllib.request.urlopen(req, timeout=40) as response:
            data = response.read()
        assert data[:2] == b'\x1f\x8b'
        prefix.write_bytes(data)
    return prefix, uri


def first_binance_depth(date, eligible):
    prefix = '' if date == '2026-11-01' else date + '-'
    path = TAPES / f'{prefix}binance-book.csv.gz'
    with gzip.open(path, 'rt', newline='') as stream:
        region = []
        for row in csv.DictReader(stream):
            if int(row['local_timestamp']) > eligible + 8 * SECOND:
                break
            if eligible <= int(row['timestamp']) <= eligible + 150_000:
                region.append(row)
    assert region, 'No next archived Binance venue state inside 150 ms bounded match window'
    selected = min(region, key=lambda item: int(item['timestamp']))
    event_us = int(selected['timestamp'])
    return selected, event_us, path


def maker_batch(proof, order):
    archive = ROOT / 'native-okx-trades786.jsonl.gz'
    with gzip.open(archive, 'rt') as stream:
        for line in stream:
            if line.strip():
                receipt, raw = line.split(' ', 1)
                data = json.loads(raw)['data']
                for event in data:
                    if event['tradeId'] == proof[3]:
                        event['raw_archive_sha256'] = hash_file(archive)
                        event['receipt'] = receipt
                        event['modeled_source_event_us'] = int(datetime.fromisoformat(receipt).timestamp() * SECOND)
                        assert event['count'] == '2' and int(event['ts']) * 1000 == proof[1]
                        assert D(event['sz']) == D('.00012726') and D(event['sz']) >= D(order['quantity'])
                        assert D(event['px']) == D(proof[5]) < D(order['price'])
                        assert event['side'] == proof[4] == 'sell'
                        return event
    raise ValueError('Raw maker venue did not aggregate the two adjacent public trade IDs')


def main():
    path = ROOT / sys.argv[1]
    data = json.loads(path.read_bytes())
    case = data['case']
    assert case is not None
    maker, hedge, proof = (case[k] for k in ('order', 'hedge', 'witness'))
    assert maker['order_type'] == 'limit_maker' and hedge['order_type'] == 'limit'
    assert maker['is_buy'] != hedge['is_buy'] and D(maker['quantity']) == D(hedge['quantity'])
    assert maker['accepted'] < proof[1] <= proof[0] and (maker['cancel'] is None or proof[1] < maker['cancel'])
    assert D(proof[6]) >= D(maker['quantity'])
    assert (proof[4] == 'sell' and D(proof[5]) < D(maker['price'])) if maker['is_buy'] else (proof[4] == 'buy' and D(proof[5]) > D(maker['price']))
    batch = maker_batch(proof, maker)
    earliest = batch['modeled_source_event_us'] + 25_000
    snapshot, event_us, archive = first_binance_depth(data['date'], earliest)
    minute = (event_us - data['day_us']) // (60 * SECOND)
    native_path, url = native_binance_file(data['date'], minute)
    bid_ask = []
    depth, last_changed = None, {}
    selected_side = 'a' if hedge['is_buy'] else 'b'
    with gzip.open(native_path, 'rt') as source:
        for line in source:
            if not line.strip():
                continue
            stamp, raw = line.split(' ', 1)
            wire = json.loads(raw)
            payload = wire['data']
            if wire['stream'] == 'btcusdt@depth@100ms' and payload['E'] <= event_us:
                for price, amount in payload[selected_side]:
                    key = D(price)
                    item = (payload['E'], payload['u'], D(amount), stamp)
                    if key not in last_changed or item[:2] > last_changed[key][:2]:
                        last_changed[key] = item
                if payload['E'] == event_us:
                    depth = {'exchange_time_us': event_us, 'receipt_wall_time': stamp, 'first_seq': payload['U'], 'last_seq': payload['u']}
            elif wire['stream'] == 'btcusdt@bookTicker':
                bid_ask.append({'first_seen': stamp, **payload})
    assert depth is not None, 'Normalized candidate lack matching native depth time'
    same_event = [row for row in bid_ask if depth['first_seq'] <= row['u'] <= depth['last_seq']]
    ticker = max(same_event, key=lambda row: row['u'], default=None)
    book_side = 'asks' if hedge['is_buy'] else 'bids'
    quantity, limit = D(hedge['quantity']), D(hedge['price'])
    selected_price, direct = None, None
    for i in range(5):
        price = D(snapshot[f'{book_side}[{i}].price'])
        displayed = D(snapshot[f'{book_side}[{i}].amount'])
        if not (price <= limit if hedge['is_buy'] else price >= limit):
            break
        if price in last_changed and last_changed[price][2] == displayed and displayed >= quantity:
            selected_price, direct = price, last_changed[price]
            break
    assert selected_price is not None, 'No unchanged native depth price in the first five offers full size'
    assert limit * quantity >= 5
    hedge_notional = selected_price * quantity
    fills = [{'price': str(selected_price), 'size': str(quantity), 'direct_confirmed_size': str(direct[2]),
              'last_native_change_us': direct[0], 'last_native_change_seq': direct[1], 'last_native_change_receipt': direct[3]}]
    maker_notional = D(maker['price']) * D(maker['quantity'])
    gross = hedge_notional - maker_notional if maker['is_buy'] else maker_notional - hedge_notional
    fees = maker_notional * D('.0008') + hedge_notional * D('.001')
    result = {'candidate': path.name, 'bound_event_grid': True, 'order_id': hedge['client_order_id'],
              'base_amount': maker['quantity'], 'held_side': 'maker_buy' if maker['is_buy'] else 'maker_sell',
              'maker_price': maker['price'], 'archived_binance_fill_event_us': event_us, 'earliest_hedge_fill_us': earliest,
              'maker_single_taker_order_print': batch,
              'binance_raw': {'filename': native_path.name, 'sha256': hash_file(native_path), 'url': url,
                              'depth': depth, 'terminal_bookticker_same_sequence_batch': ticker},
              'binance_snapshot': snapshot, 'binance_snapshot_archive': {'file': archive.name, 'sha256': hash_file(archive)},
              'taker_limit': hedge['price'], 'taker_fill_rows': fills, 'gross_usdt': str(gross), 'fees_usdt': str(fees),
              'net_usdt': str(gross-fees), 'maker_fill_witness': proof,
              'scope': 'The protected V1 hedge LIMIT is crossed against the first captured venue event after a 25 ms delay from the native aggregated trade receipt. The best full-size price independently retained from raw depth changes inside the reconstructed top five is used conservatively. Better normalized bid liquidity lacks an independently matched raw price update in the segment. Exact inside-batch private fills are unmeasured.'}
    out = ROOT / f'{data["date"]}-{data["threshold_percent"]}-settlement5992.json'
    out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print({k: result[k] for k in ['held_side', 'base_amount', 'maker_price', 'taker_limit', 'taker_fill_rows', 'gross_usdt', 'fees_usdt', 'net_usdt']})


if __name__ == '__main__':
    main()
