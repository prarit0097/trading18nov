import csv
import gzip
import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from hashlib import file_digest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent.parent / 'round59' / '4406'
PRODUCTS = {'okx': ('okex-swap', 'BTC-USDT-SWAP'), 'binance': ('binance-futures', 'BTCUSDT')}
D = Decimal


def load(name):
    return json.loads((ROOT / name).read_bytes())


def crc(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def native_path(venue, kind):
    return PREVIOUS / ('2024-07-01-%s-%s-' % PRODUCTS[venue] + kind + '.csv.gz')


def last_receipts(path, times, required_fields):
    times = sorted(set(times))
    prior = None
    receipts = {}
    with gzip.open(path, 'rt', newline='') as stream:
        for row in csv.DictReader(stream):
            visible = max(int(row['timestamp']), int(row['local_timestamp']))
            while times and visible > times[0]:
                receipts[times.pop(0)] = prior
            if not times:
                break
            if all(row[key] for key in required_fields):
                prior = (visible, row)
    assert not times and all(receipts.values()), path
    return receipts


def recorded_okx_band(path, accepted):
    found = []
    with gzip.open(path, 'rt') as stream:
        for line in stream:
            stamp, wire = line.split(' ', 1)
            visible = int(datetime.fromisoformat(stamp).timestamp() * 1_000_000)
            for row in json.loads(wire)['data']:
                observed = max(visible, int(row['ts']) * 1000)
                if row['enabled'] and observed <= accepted:
                    found.append((observed, row))
    return max(found, key=lambda item: item[0])


def nearly(computed, actual):
    assert abs(computed - D(str(actual))) < D('0.00000001'), (computed, actual)


def main():
    stage = load('execution-screen4406.json')
    payload = load('lifecycle-input4406.json')
    native = load('native4406.json')
    date = '2024/07/01'
    for venue in PRODUCTS:
        for field in ('book_snapshot_5', 'derivative_ticker'):
            assert crc(native_path(venue, field)) == stage['archives'][f'{venue}-{field}']['sha256']
    for item in stage['available_cap_manifest']:
        assert crc(ROOT / item['name']) == item['sha256']
    assert len(stage['evaluated']) == 17 and sum(x['all_four'] for x in stage['evaluated']) == 1
    assert stage['chosen']['all_four'] and stage['chosen']['ice_btc'] == 1
    assert crc(ROOT / 'lifecycle-input4406.json') == native['market_input_sha256']
    assert crc(ROOT / 'native4406.json') == crc(ROOT / 'native4406-repeat.json')

    okx = load('okx-pub-meta.json')['data'][0]
    bn = next(row for row in load('binance-pub-meta.json')['symbols'] if row['symbol'] == 'BTCUSDT')
    bnfilters = {x['filterType']: x for x in bn['filters']}
    assert okx['ctType'] == 'linear' and okx['settleCcy'] == bn['marginAsset'] == 'USDT'
    okx_base = D(okx['ctVal']) * D(okx['ctMult'])
    assert okx_base == D('.01')
    assert D(okx['tickSz']) == D(bnfilters['PRICE_FILTER']['tickSize']) == D('.1')

    first, second = [payload['candidate'][state]['time_us'] for state in ('first', 'second')]
    assert second - first == 750_000
    quote_keys = ('bid_price', 'ask_price', 'bid_amount', 'ask_amount')
    book_keys = [f'{side}[{n}].{key}' for side in ('bids', 'asks') for n in range(5) for key in ('price', 'amount')]
    quotes, books, marks = {}, {}, {}
    for venue in PRODUCTS:
        targets = [r['accepted_at'] for r in native['requests'] if r['venue'] == venue]
        quotes[venue] = last_receipts(native_path(venue, 'quotes'), [first, second], quote_keys)
        books[venue] = last_receipts(native_path(venue, 'book_snapshot_5'), targets, book_keys)
        marks[venue] = last_receipts(native_path(venue, 'derivative_ticker'), targets, ['mark_price'])
    assert D(quotes['okx'][first][1]['bid_price']) - D(quotes['binance'][first][1]['ask_price']) == D('18.9')
    assert D(quotes['okx'][second][1]['ask_price']) - D(quotes['binance'][second][1]['bid_price']) == D('-1.5')

    inv = dict.fromkeys(PRODUCTS, D(0))
    cash_flow, costs = D(0), D(0)
    native_witness = []
    for executed, plan in zip(native['requests'], payload['orders'], strict=True):
        venue, side, t = executed['venue'], executed['side'], executed['accepted_at']
        qvisible, quote = quotes[venue][executed['before'] if executed['id'] in (1, 3) else plan['ticker_us']]
        bvisible, book = books[venue][t]
        mvisible, mark = marks[venue][t]
        assert plan['ticker_us'] - 500_000 <= qvisible <= plan['ticker_us']
        assert t - 500_000 <= bvisible <= t and bvisible == plan['book']['t']
        assert t - 1_500_000 <= mvisible <= t and mvisible == plan['mark']['t']
        assert int(mark['funding_timestamp']) > payload['orders'][-1]['accepted_us']
        is_buy = side == 'buy'
        limit = (D(quote['ask_price' if is_buy else 'bid_price']) * D('1.02' if is_buy else '.98')).quantize(D('.1'), rounding=ROUND_HALF_UP)
        assert limit == D(str(executed['price_limit']))
        assert float(plan['trigger_px']) == float(quote['ask_price' if is_buy else 'bid_price'])
        intended = D(100) if venue == 'okx' else D(1)
        assert intended == D(str(executed['qty']))
        lot = D(okx['lotSz'] if venue == 'okx' else bnfilters['LOT_SIZE']['stepSize'])
        assert intended % lot == 0
        base_per_unit = okx_base if venue == 'okx' else D(1)
        if venue == 'okx':
            band_time, band = recorded_okx_band(ROOT / plan['cap']['receipt_file'], t)
            assert band_time == plan['cap']['visible'] and t - 500_000 <= band_time <= t
            assert (limit <= D(band['buyLmt'])) if is_buy else (limit >= D(band['sellLmt']))
        else:
            limits = bnfilters['PERCENT_PRICE']
            assert D(mark['mark_price']) * D(limits['multiplierDown']) <= limit <= D(mark['mark_price']) * D(limits['multiplierUp'])
            assert limit * intended >= D(bnfilters['MIN_NOTIONAL']['notional'])

        left = intended
        fills = []
        depth_side = 'asks' if is_buy else 'bids'
        displayed_eligible = D(0)
        for index in range(5):
            px = D(book[f'{depth_side}[{index}].price'])
            qty = D(book[f'{depth_side}[{index}].amount'])
            if (px > limit) if is_buy else (px < limit):
                break
            displayed_eligible += qty
            taken = min(qty, left)
            if not taken:
                continue
            left -= taken
            base = taken * base_per_unit
            inv[venue] += base if is_buy else -base
            cash_flow += -base * px if is_buy else base * px
            fee = base * px * D('.0005')
            costs += fee
            fills.append((px, taken, fee))
        nearly(displayed_eligible, plan['visible_fillable_native_qty'])
        assert left == 0
        for (price, size, fee), observed in zip(fills, executed['fills'], strict=True):
            nearly(price, observed['price'])
            nearly(size, observed['native_qty'])
            nearly(fee, observed['taker_fee_usdt'])
        native_witness.append({'venue': venue, 'side': side, 'accepted_us': t, 'quote_us': qvisible, 'book_us': bvisible,
                               'mark_us': mvisible, 'native_qty': str(intended), 'limit': str(limit),
                               'eligible_posted_native_qty': str(displayed_eligible),
                               'fills': [[str(p), str(q), str(f)] for p, q, f in fills]})

    net = cash_flow - costs
    assert not any(inv.values())
    for amount, key in ((cash_flow, 'gross'), (costs, 'fee'), (net, 'net')):
        nearly(amount, native['results'][key])
    peak, dd = D('200000'), D(0)
    for entry in native['ledger']:
        total = sum(D(str(v['wallet'])) + D(str(v['position_btc'])) * (D(str(v['mark'])) - D(str(v['cost_basis'])))
                    for v in entry['byVenue'].values())
        nearly(total, entry['total'])
        assert all(v['margin_free_1x'] > 0 for v in entry['byVenue'].values())
        peak = max(peak, total)
        dd = max(dd, peak - total)
    nearly(dd, native['results']['full_marked_dd'])

    output = {'net_positions_btc': {v: str(q) for v, q in inv.items()}, 'gross_usdt': str(cash_flow),
              'fees_usdt': str(costs), 'funding_usdt': '0', 'net_usdt': str(net), 'marked_drawdown_usdt': str(dd),
              'replay_sha256': crc(ROOT / 'native4406.json'), 'four_orders': native_witness, 'quote_archives': {venue: {
                  'url': f'https://datasets.tardis.dev/v1/{ex}/quotes/{date}/{product}.csv.gz',
                  'sha256': crc(native_path(venue, 'quotes'))} for venue, (ex, product) in PRODUCTS.items()}}
    (ROOT / 'validation4406.json').write_text(json.dumps(output, indent=2) + '\n', encoding='utf8')
    print(f'Validated four causal hits, gross {cash_flow}, fees {costs}, net {net} USDT. Repeat replay SHA-256 {output["replay_sha256"]}.')


if __name__ == '__main__':
    main()
