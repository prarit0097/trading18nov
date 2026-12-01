"""Independently reconcile the archived top-of-book execution diagnostics."""
from bisect import bisect_right
from collections import defaultdict
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from stage1847 import MARKET, ROOT, SOURCE

DEPTH_SHA = '106893912863504e0221466a5c6ed0376073d8f41a3bc555937c18fb4fb2e7b4'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def same(a, b, tolerance='0.00000008'):
    assert abs(D(str(a)) - D(str(b))) <= D(tolerance), (a, b)


def load(path):
    return json.loads(path.read_bytes(), parse_float=D)


def exchange_prints(path, identifiers):
    expected, filename = path.with_suffix('.zip.CHECKSUM').read_text().split()
    assert path.name == filename and digest(path) == expected
    with ZipFile(path) as archive:
        [member] = archive.namelist()
        with io.TextIOWrapper(archive.open(member), encoding='ascii') as records:
            matches = {}
            for row in csv.reader(records):
                ident, price, size, _, millis, buyer_maker, *_ = row
                if ident in identifiers:
                    matches[ident] = int(millis) * 1000, D(price), D(size), buyer_maker.lower() == 'true'
    assert matches.keys() == identifiers
    return expected, matches


def drawdown(marks):
    high = loss = D(0)
    for _, v in marks:
        high = max(high, v)
        loss = max(loss, high-v)
    return loss


def depth_audit(sessions, path):
    assert digest(path) == DEPTH_SHA
    pending = []
    for run in sessions:
        orders = {x['id']: x for x in run['submitted'] if x['id']}
        for fill in run['fills']:
            order = orders[fill['order']]
            if fill['mode'] == 'taker' and D(fill['quantity'])+D('1e-11') < D(order['quantity']):
                pending.append((run['hour'], order, fill))
    pending.sort(key=lambda x: x[1]['ack'])
    counts = defaultdict(int)
    examples = []
    with gzip.open(path, 'rt', encoding='ascii', newline='') as text:
        feed = iter(csv.DictReader(text))
        future = next(feed)
        past = None
        for hour, order, fill in pending:
            ack = order['ack']
            while future and int(future['local_timestamp']) <= ack:
                past = future
                future = next(feed, None)
            assert past and past['symbol'] == 'BTCUSDT' and past['exchange'] == 'binance'
            at = int(past['local_timestamp'])
            buy = order['type'] == 0
            side = 'asks' if buy else 'bids'
            proof = fill['proof']
            touch = (D(past[f'{side}[0].price']), D(past[f'{side}[0].amount']))
            if ack-at > 250_000 or touch != (D(fill['price']), D(proof[6 if buy else 5])):
                counts['no_fresh_identical_touch'] += 1
                continue
            limit = D(order['price'])
            additional = D(0)
            for level in range(1, 5):
                price = D(past[f'{side}[{level}].price'])
                quantity = D(past[f'{side}[{level}].amount'])
                within_limit = price <= limit if buy else price >= limit
                if not within_limit:
                    break
                additional += quantity
            label = 'additional_size_at_reachable_levels' if additional else 'no_more_size_within_limit_at_five_levels'
            counts[label] += 1
            if additional and len(examples) < 5:
                examples.append({'hour_utc': hour, 'order_id': order['id'], 'receipt_us': ack,
                                 'depth_observed_us': at, 'limit': limit, 'additional_visible_qty': additional,
                                 'unfilled_after_touch': D(order['quantity'])-D(fill['quantity'])})
    assert sum(counts.values()) == len(pending)
    return {'source_url': 'https://datasets.tardis.dev/v1/binance/book_snapshot_5/2020/12/01/BTCUSDT.csv.gz',
            'sha256': DEPTH_SHA, 'conditional_simulated_partial_submissions': len(pending), 'counts': dict(counts),
            'additional_size_examples': examples,
            'scope': 'Join independent prior L5 snapshots at modeled receipt only when within 250 ms and the execution-side touch price and size match. This tests missing crossing depth, not market execution receipts.'}


def reconcile(raw, inputs, official, fee, use_depth=False):
    assert raw['hour'] == inputs['hour'] and raw['start'] == inputs['start']
    assert raw['end'] == inputs['end'] and raw['start'] < raw['reached'] <= raw['end']
    if not use_depth:
        assert raw['end'] - raw['reached'] < 250_000
    quotes = [r for r in inputs['tape'] if r[2] == 'book']
    quote_times = [q[0] for q in quotes]
    snapshots = [r for r in inputs['tape'] if r[2] == 'depth']
    snapshot_times = [q[0] for q in snapshots]
    trades = {r[3]: r for r in inputs['tape'] if r[2] == 'trade'}
    accepted = {o['id']: o for o in raw['submitted'] if o['id']}
    cancel_times = {o['id']: o['at'] for o in raw['cancels']}
    for order in raw['submitted']:
        assert order['ack'] == order['decision'] + 250_000
        assert order['book'] == quotes[bisect_right(quote_times, order['ack']) - 1]
        assert order['ack'] - order['book'][0] < 5_000_000
        assert D(order['price']) % D('.01') == D(order['quantity']) % D('.000001') == 0
        price_delta = D(order['requestedPrice']) - D(order['price'])
        assert (D('-.00000001') <= price_delta < D('.01000001')) if order['type'] == 0 else (D('-.01000001') < price_delta <= D('.00000001'))
    initialized = D('0.1')
    cash, stock, total_fees = D(10000), initialized, D(0)
    consumed_prints, consumed_book, consumed_depth, consumed_orders = defaultdict(D), defaultdict(D), defaultdict(D), defaultdict(D)
    thin_orders = set()
    for fill in raw['fills']:
        order = accepted[fill['order']]
        buy = fill['direction'] == 'buy'
        assert buy == (order['type'] == 0)
        assert order['ack'] <= fill['receipt'] <= cancel_times.get(order['id'], raw['end'])
        size, price = D(fill['quantity']), D(fill['price'])
        proof = fill['proof']
        if fill['mode'] == 'maker':
            event, observed, capacity, buyer_maker = official[proof[3]]
            assert buy == buyer_maker == (proof[6] == 'sell')
            assert proof == trades[proof[3]] and fill['receipt'] == proof[0]
            assert order['ack'] < event == proof[1] <= fill['receipt']
            assert observed == D(proof[4]) and capacity == D(proof[5])
            assert price == D(order['price']) and (observed < price if buy else observed > price)
            consumed_prints[proof[3]] += size
            assert consumed_prints[proof[3]] <= capacity + D('1e-11')
        else:
            assert fill['receipt'] == order['ack']
            book = order['book']
            top_price, top_size = D(book[4 if buy else 3]), D(book[6 if buy else 5])
            if fill['mode'] == 'taker-depth':
                assert use_depth and proof == snapshots[bisect_right(snapshot_times, order['ack']) - 1]
                assert 0 <= order['ack'] - proof[0] <= 250_000
                levels = [(D(px), D(q)) for px, q in proof[3 if buy else 4]]
                assert levels[0] == (top_price, top_size)
                [capacity] = [cap for px, cap in levels if px == price]
                consumed_depth[proof[0], buy, price] += size
                assert consumed_depth[proof[0], buy, price] <= capacity + D('1e-11')
            else:
                assert fill['mode'] == 'taker' and proof == book and price == top_price
            assert (price <= D(order['price'])) if buy else (price >= D(order['price']))
            if price == top_price:
                consumed_book[(book[0], buy)] += size
                assert consumed_book[(book[0], buy)] <= top_size + D('1e-11')
            if not use_depth and size + D('1e-11') < D(order['quantity']):
                thin_orders.add(order['id'])
        consumed_orders[order['id']] += size
        assert consumed_orders[order['id']] <= D(order['quantity']) + D('1e-11')
        fee_cost = size * price * fee
        same(fee_cost, fill['fee'], '1e-10')
        total_fees += fee_cost
        cash += (-size * price if buy else size * price) - fee_cost
        stock += size if buy else -size
        same(cash, fill['cash'])
        same(stock, fill['stock'], '1e-11')
    same(cash, raw['account']['Balance'])
    same(stock, raw['account']['Stocks'], '1e-11')
    assert raw['account']['FrozenBalance'] == 0 == raw['account']['FrozenStocks']
    closes = [p for p in raw['profits'] if p['note'].startswith('平仓完成')]
    if raw['exitReason'] == 'source-flat':
        assert use_depth and closes[-1]['flat'] and not raw['depthBlocker'] and not raw['workingAtStop']
        assert abs(stock-initialized) < D('1e-10') and closes[-1]['at'] == raw['reached']
    elif use_depth:
        assert raw['exitReason'] == 'unresolved-crossing-depth' and raw['depthBlocker']
        assert raw['depthBlocker']['ack'] == raw['reached']
    else:
        assert raw['exitReason'] == 'time-limit' and abs(stock - initialized) > D('.01')
        assert closes and all(not p['flat'] for p in closes)
    for profit in closes:
        known = [f for f in raw['fills'] if f['receipt'] <= profit['at']]
        assert known and profit['flat'] == (abs(D(known[-1]['stock'])-initialized) < D('1e-10'))
    ending_bid = D(raw['endingBook'][3])
    mark = cash + stock * ending_bid - D(raw['basis'])
    if raw['marks'][-1][0] == raw['reached']:
        same(mark, raw['marks'][-1][1])
    return {'hour_utc': raw['hour'], 'exit_reason': raw['exitReason'], 'ended_at_utc': datetime.fromtimestamp(raw['reached']/1_000_000, UTC).isoformat(),
            'market_fill_receipts': len(raw['fills']), 'signed_maker_trade_ids': len(consumed_prints), 'used_depth_levels': len(consumed_depth),
            'modeled_partial_quote_orders': len(thin_orders), 'source_close_log_count': len(closes),
            'source_last_logged_profit': closes[-1]['value'] if closes else None, 'fees_usdt': total_fees,
            'ending_delta_btc': stock-initialized, 'ending_cash_usdt': cash,
            'closed_cash_change_usdt': cash-D(10000) if raw['exitReason'] == 'source-flat' else None,
            'depth_blocker': raw.get('depthBlocker'),
            'ending_account_marked_change_usdt': mark, 'ending_delta_vs_seed_hold_usdt': cash-D(10000)+(stock-initialized)*ending_bid,
            'within_scope_marked_drawdown_usdt': drawdown([*raw['marks'], (raw['reached'], mark)])}


def main(path, depth):
    first = ROOT / 'first1847.json'
    repeated = ROOT / 'repeat1847.json'
    assert first.read_bytes() == repeated.read_bytes()
    run = load(first)
    depth_run = ROOT/'depth1847.json'
    assert depth_run.read_bytes() == (ROOT/'depth1847-repeat.json').read_bytes()
    enriched = load(depth_run)
    fee = D('.00059')
    assert fee == run['fee'] == enriched['fee']
    inputs = ROOT / 'inputs1847.json'
    depth_inputs = ROOT/'inputs-depth1847.json'
    identifiers = {f['proof'][3] for packet in (run, enriched) for r in packet['sessions'] for f in r['fills'] if f['mode'] == 'maker'}
    official_hash, official = exchange_prints(path, identifiers)
    cases = [reconcile(raw, market, official, fee) for raw, market in zip(run['sessions'], load(inputs), strict=True)]
    enriched_cases = [reconcile(raw, market, official, fee, True) for raw, market in zip(enriched['sessions'], load(depth_inputs), strict=True)]
    assert [c['hour_utc'] for c in cases] == [10, 11, 12, 13]
    [complete] = [c for c in enriched_cases if c['exit_reason'] == 'source-flat']
    assert complete['hour_utc'] == 10
    net, fees = complete['closed_cash_change_usdt'], complete['fees_usdt']
    gross = net + fees
    assert gross > 0 and net < 0
    capital = enriched['sessions'][0]['basis']
    report = {
        'scope': 'Pinned FMZ 2014 spot source. Four fixed first-ten-minute Binance BTC/USDT intervals on Dec 1 2020. Numeric distances treated as USDT. Each starts from 0.1 BTC inventory and 10,000 USDT. Execution models 250 ms entry receipt, immediate cancellation, price tick 0.01, size step 0.000001, 10 USDT notional floor and 5.9 bp fee. The depth model requires a preceding L5 snapshot within 250 ms and matching touch price and size for marketable quantities beyond the touch. A missing or insufficient depth match stops the run. No real trades were submitted.',
        'source_document_sha256': SOURCE, 'source_script_sha256': digest(ROOT/'authored1847.js'),
        'copies_sha256': digest(first), 'stage_sha256': digest(inputs), 'archive_hashes': MARKET,
        'official_binance_signed_trades_sha256': official_hash, 'verified_maker_ids': len(identifiers),
        'top_only_scenarios': cases, 'independent_depth_witness': depth_audit(run['sessions'], depth),
        'five_level_replay_receipt_sha256': digest(depth_run), 'five_level_input_sha256': digest(depth_inputs),
        'five_level_scenarios': enriched_cases,
        'coverage': [[1847, 'Tested · conditional BTC spot inventory-restored cycle',
                      'Unchanged FMZ spot source closes one fully restored BTC/USDT inventory cycle using causal quote depth and signed prints. Three later fixed time slots stopped at missing depth and keep their inventory. The original 2014 venue conditions remain unknown.']],
        'results': [{'id':1847, 'group':'FMZ / legacy BTC spot reversal', 'market':'Binance BTC/USDT spot',
                     'quote_currency':'USDT', 'period':'2020-12-01 10:00–13:10 UTC', 'interval':'1 s clock / 250 ms receipt',
                     'exit':'Source close and starting balance restored in BTC', 'archive_interval':'Event stream',
                     'order_family':'Marketable and resting limits', 'trades':1, 'unsettled':3,
                     'gross_wins':1, 'fee_wins':0, 'net_wins':0,
                     'gross':float(gross), 'fees':float(fees), 'after_fees':float(net), 'net':float(net), 'execution':0, 'funding':0,
                     'gross_dd':0, 'fee_dd':float(-net), 'net_dd':float(-net), 'net_dd_pct':float(-net/capital),
                     'realized_gross':float(gross), 'realized_after_fees':float(net), 'realized_net':float(net)}],
    }
    target = ROOT / 'fmz-native-round84-1847-legacy-depth-evidence.json'
    target.write_bytes((json.dumps(report, indent=2, ensure_ascii=False, default=str)+'\n').encode())
    print(digest(target))
    print(report['results'][0])
    print([(r['hour_utc'], r['exit_reason'], r['ended_at_utc'], r['market_fill_receipts']) for r in enriched_cases])


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
