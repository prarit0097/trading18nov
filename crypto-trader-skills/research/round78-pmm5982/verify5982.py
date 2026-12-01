import csv
import gzip
import json
import sys
from datetime import datetime
from decimal import Decimal as D
from zipfile import ZipFile

from replay5982 import GROUP, ROOT, SECOND, hash_file


DATE = '2026-11-01'


def read(name):
    return json.loads((ROOT / name).read_bytes())


def main():
    trace = read('BTC-source5982.json')
    assert hash_file(ROOT / 'BTC-source5982.json') == hash_file(ROOT / 'BTC-source5982-repeat.json')
    eth = read('ETH-source5982.json')
    assert trace['terminal']['status'] == 'TAKE_PROFIT' and eth['terminal']['status'] == 'POSITION_HOLD'
    buy, sell = trace['fills']
    assert buy['is_buy'] and not sell['is_buy'] and buy['source_executor'] == sell['source_executor'] == trace['terminal']['executor']
    ids = {f['public_trade'][3]: f for f in trace['fills']}
    placements = {a['id']: a for a in trace['actions'] if a['kind'] == 'accepted order' and a['id'] in (buy['order'],sell['order'])}
    bookfile = GROUP / 'round74' / 'xemm5986' / 'binance-book.csv.gz'
    booked = {k: None for k in placements}
    mark = None
    marktime = sell['public_trade'][0]
    with gzip.open(bookfile,'rt',newline='') as stream:
        for row in csv.DictReader(stream):
            venue, seen = int(row['timestamp']), int(row['local_timestamp'])
            if seen > marktime + 2 * SECOND:
                break
            for k, sent in placements.items():
                if venue <= sent['accepted_us'] and (booked[k] is None or venue >= int(booked[k]['timestamp'])):
                    booked[k] = row
            if max(venue,seen) <= marktime:
                mark = row
    rawfile = ROOT / 'binance-btc-native-0112.jsonl.gz'
    raw_ticks, depth = {}, {}
    with gzip.open(rawfile,'rt') as stream:
        for line in stream:
            if not line.strip():
                continue
            stamp, payload = line.split(' ',1)
            frame = json.loads(payload)
            data = frame['data']
            if frame['stream'] == 'btcusdt@trade' and str(data['t']) in ids:
                raw_ticks[str(data['t'])] = (stamp,data)
            if frame['stream'] == 'btcusdt@depth@100ms' and data['E'] in {int(row['timestamp']) for row in booked.values()}:
                depth[data['E']] = {'received':stamp,'U':data['U'],'u':data['u']}
    assert set(raw_ticks) == set(ids) and len(depth) == 2
    official_file = GROUP / 'round64' / 'hummingbot5983' / 'official' / f'BTCUSDT-trades-{DATE}.zip'
    official_checksum = official_file.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    assert official_checksum == hash_file(official_file)
    with ZipFile(official_file) as file, file.open(file.namelist()[0]) as native:
        csv_rows = {s[0]:s for s in csv.reader(message.decode('ascii') for message in native) if s[0] in ids}
    assert len(csv_rows) == 2
    evidence = []
    for ident, modeled in ids.items():
        stamp, row = raw_ticks[ident]
        t, ex, recv, trade_id, pressure, px, amt = modeled['public_trade']
        offer, pre = placements[modeled['order']], booked[modeled['order']]
        assert row['s'] == 'BTCUSDT' and row['T'] == ex and int(datetime.fromisoformat(stamp).timestamp()*SECOND) == recv
        assert t == max(ex,recv) and D(row['p']) == D(px) == D(csv_rows[ident][1])
        assert D(row['q']) == D(amt) >= D(modeled['quantity']) and D(row['q']) == D(csv_rows[ident][2])
        assert (pressure == 'sell') == row['m'] == (csv_rows[ident][5] == 'True') == modeled['is_buy']
        assert int(csv_rows[ident][4]) == ex and offer['accepted_us'] < ex
        price = D(offer['price'])
        assert price == D(modeled['price']) and D(offer['amount']) * price >= 5
        assert price % D('.01') == 0 and D(offer['amount']) % D('.00001') == 0
        assert (D(px) < price < D(pre['asks[0].price'])) if modeled['is_buy'] else (D(px) > price > D(pre['bids[0].price']))
        assert all(a['kind'] != 'canceled' for a in trace['actions'] if a['id'] == modeled['order'])
        evidence.append({'native_trade':row,'capture_utc':stamp,'modeled_fill_qty':modeled['quantity'],'source_limit':offer['price'],
                         'native_before_placement':{'ts':pre['timestamp'],'bid':pre['bids[0].price'],'ask':pre['asks[0].price'],
                                                    'wire_depth_sequence':depth[int(pre['timestamp'])]}})

    maker_qty, sell_qty = D(buy['quantity']),D(sell['quantity'])
    open_px, close_px = D(buy['price']),D(sell['price'])
    open_fee, close_fee = D(buy['fee']),D(sell['fee'])
    assert (maker_qty, sell_qty) == (D('.00012'),D('.00011'))
    assert (open_fee, close_fee) == (maker_qty * D('.001'),sell_qty * close_px * D('.001'))
    acquired = maker_qty - open_fee
    assert acquired // D('.00001') * D('.00001') == sell_qty == D(trace['terminal']['closed_base'])
    pnl_gross = sell_qty * (close_px-open_px)
    pnl_fee = close_fee + sell_qty * (open_px * maker_qty/acquired - open_px)
    pnl = pnl_gross - pnl_fee
    dust = acquired - sell_qty
    assert D(trace['wallet']['BTC']) == dust == D('.00000988')
    assert abs(D(trace['terminal']['modeled_source_gross']) - pnl_gross) < D('1e-23')
    assert D(trace['terminal']['modeled_source_fees']) == open_fee * open_px + close_fee
    assert D(trace['wallet']['USDT']) == D(200) - maker_qty*open_px + sell_qty*close_px-close_fee
    mid = (D(mark['bids[0].price'])+D(mark['asks[0].price']))/2
    after = D(trace['wallet']['USDT']) - D(200) + dust*mid
    dust_pnl = dust*(mid-open_px*maker_qty/acquired)
    assert abs(after-(pnl+dust_pnl))<D('1e-23')
    assert sell['public_trade'][0]-buy['public_trade'][0] < 120*SECOND
    result = {'source_repeat_sha':hash_file(ROOT / 'BTC-source5982.json'),'source_exit':trace['terminal'],'signed_price_and_quantity':evidence,
              'maker_acquired_net_btc':str(acquired),'paired_qty_btc':str(sell_qty),'residual_btc':str(dust),
              'realized_matched':{'gross_usdt':str(pnl_gross),'fees_usdt':str(pnl_fee),'net_usdt':str(pnl)},
              'marked_inventory':{'residual_mid':str(mid),'residual_pnl_usdt':str(dust_pnl),'combined_net_usdt':str(after)},
              'full_executor_fee_including_residual_cost_usdt':trace['terminal']['modeled_source_fees'],
              'native_book_sha':hash_file(bookfile),'raw_native_sha':hash_file(rawfile),'official_trade_zip_sha':official_checksum,
              'eth_scope_pending':{'terminal':eth['terminal'],'opening_fills':len(eth['fills']),'priced_exit':False}}
    (ROOT / (sys.argv[1] if len(sys.argv)>1 else 'verified5982.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print('BTC actual native signs, original maker orders, Decimal match, ETH still held',pnl_gross,pnl_fee,pnl)


if __name__ == '__main__':
    main()
