"""Verify source regimes, dated fills, and the inverse ETH account independently."""

import bisect
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

from stage4910 import code

ROOT = Path(__file__).resolve().parent
INIT = D('1.6')
FACE = 1000
FEE = {'maker': D('.0002'), 'taker': D('.0005')}
DAY, HALF = 86_400_000, 1_800_000


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()))


def near(x, y):
    assert math.isclose(float(x), float(y), abs_tol=1e-10, rel_tol=1e-10), (x, y)


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat()


def audit(data, sidecar, run):
    quoted = data['books']
    times = [q[0] for q in quoted]
    source_trades = {r[1]: r for r in data['trades']}
    balance, gross, commission = INIT, D(0), D(0)
    held, working, closed = {}, {}, []
    high_gross = high_net = INIT
    dd_gross = dd_net = D(0)
    min_stress = D(1)
    book_cursor = 0
    observed = None
    position_id = 0
    total_contracts = 0
    evidence = Counter()
    used_trades = Counter()
    execution_books = defaultdict(Counter)
    day_tape = data['d1'][str(run['day_phase_ms'])]
    intervals = {}
    phase_status = 10
    independently_observed = []
    previous_pruned = None
    last_ask = None
    current_cash = None
    reported_position = {}

    def marks(frame, force=False):
        nonlocal high_net, high_gross, dd_gross, dd_net, min_stress
        if (not held and not force) or frame[0] < data['begin']:
            return
        mp = D(frame[1][0][0] + frame[2][0][0]) / 2
        upl = D(0)
        for side, p in held.items():
            value = D(p['qty'] * FACE) / mp
            upl += side * (p['cost'] - value)
            for x in [D('.95'), D('1.05')]:
                stressed_nominal = value / x
                surplus = p['cost'] / 5 + side * (p['cost'] - stressed_nominal) - stressed_nominal / 20
                assert surplus > 0
                min_stress = min(min_stress, surplus / p['cost'])
        g, n = INIT + gross + upl, balance + upl
        high_gross, high_net = max(g, high_gross), max(n, high_net)
        dd_gross, dd_net = max(dd_gross, high_gross - g), max(dd_net, high_net - n)

    def evolve(target):
        nonlocal book_cursor, observed
        if not held:
            new = bisect.bisect_right(times, target, lo=book_cursor)
            if new > book_cursor:
                observed = quoted[new - 1]
                book_cursor = new
            return
        while book_cursor < len(quoted) and times[book_cursor] <= target:
            observed = quoted[book_cursor]
            book_cursor += 1
            marks(observed)

    def available():
        open_reserve = sum(D(o[3] * FACE) / o[2] * (D('.2') + FEE['taker']) for o in working.values() if not o[1])
        isolated = sum(p['cost'] / 5 for p in held.values())
        return max(D(0), balance - open_reserve - isolated), open_reserve

    def source_state(period, stamp, current, high, low):
        nonlocal phase_status
        phase = run['day_phase_ms'] if period == DAY else 0
        complete = ((stamp - 100 - phase) // period) * period + phase
        assert complete == current
        bars = day_tape if period == DAY else data['m30']
        n = 5 if period == DAY else 20
        points = [bars[str(complete - i * period)] for i in range(1, n + 1)]
        v = (max(y[0] for y in points), min(y[1] for y in points))
        assert v == (int(round(high*100)), int(round(low*100)))
        intervals[period] = v
        if period == HALF:
            dh, dl = intervals[DAY]
            mh, ml = intervals[HALF]
            if mh > dh and ml < dl:
                h = (mh + ml) * 100
                static = (dh + dl)
                wanted = 30 if h < static * 97 else 20 if h > static * 103 else 10
            else:
                wanted = 20 if mh > dh else 30 if ml < dl else 10
            phase_status = wanted + int(phase_status == wanted)
            independently_observed.append([phase_status, dh, dl, mh, ml])

    def settle(oid, side, reducing, size, price, kind, proof, paid, pnl, pid, at):
        nonlocal balance, gross, commission, position_id, total_contracts
        left = working[oid]
        sign, reduced, limit, quantity, placed = left
        assert side == sign and reducing == reduced and 0 < size <= quantity
        assert side * (price - limit) <= 0
        if kind == 'maker':
            raw = source_trades[proof[1]]
            assert raw == proof and raw[0] == at and at > placed and raw[2] == int(side < 0)
            assert (side * (raw[3] - limit)) < 0 and price == limit
            used_trades[proof[1]] += size
            assert used_trades[proof[1]] <= raw[4]
        else:
            assert kind == 'taker' and placed == at
            actual = sidecar.get(str(at), observed)
            idx = proof[1]
            assert actual[0] == proof[0] <= at and idx >= 0
            ladder = actual[2 if side == 1 else 1]
            assert ladder[idx] == [price, proof[3]]
            for earlier_p, earlier_q in ladder[:idx]:
                assert execution_books[actual[0]][(side, earlier_p)] >= earlier_q
            used = execution_books[actual[0]][(side, price)]
            assert used == proof[2] and used + size <= proof[3]
            execution_books[actual[0]][(side, price)] += size
        fee = D(size * FACE) / price * FEE[kind]
        value = D(size * FACE) / price
        near(fee, paid)
        pside = -side if reducing else side
        current = held.get(pside)
        earned = D(0)
        if reducing:
            assert current and size <= current['qty']
            matched = current['cost'] * size / current['qty']
            earned = pside * (matched - value)
            current['qty'] -= size
            current['cost'] -= matched
            current['gross'] += earned
            current['fees'] += fee
            current['exits'] += size
            if not current['qty']:
                closed.append({**current, 'closed': at})
                del held[pside]
        elif current:
            current['qty'] += size
            current['cost'] += value
            current['fees'] += fee
            current['entries'] += size
        else:
            position_id += 1
            current = {'id': position_id, 'side': pside, 'qty': size, 'cost': value, 'entries': size,
                       'exits': 0, 'gross': D(0), 'fees': fee, 'opened': at}
            held[pside] = current
        assert pid == current['id']
        near(pnl, earned)
        balance += earned - fee
        gross += earned
        commission += fee
        total_contracts += size
        left[3] -= size
        if not left[3]:
            del working[oid]
        marks(observed, force=True)

    last_clock = data['begin']
    for tag, t, *fields in run['events']:
        assert last_clock <= t < data['end']
        last_clock = t
        evolve(t)
        evidence[tag] += 1
        if tag in {'order', 'reject'}:
            if tag == 'order':
                oid, side, reduce, p, q, snapshot = fields
                assert snapshot == observed[0]
            else:
                side, reduce, p, q, reason = fields
            assert p == last_ask and phase_status in (20, 21, 30, 31)
            assert side == (1 if phase_status < 30 else -1)
            if reduce:
                assert q == reported_position[-side]
            else:
                size_scale = .2 if phase_status in (20, 30) else .3
                volume = int((p/100) * float(current_cash) * size_scale / 10)
                assert q == volume, (p, q, volume, current_cash, phase_status)
            if tag == 'reject':
                assert reason in ('zero_contracts', 'nothing_to_reduce', 'insufficient_coin_margin')
                assert q == 0 or (reduce and -side not in held) or D(q * FACE) / p * (D('.2') + FEE['taker']) >= available()[0]
                continue
            if not reduce:
                assert D(q * FACE) / p * (D('.2') + FEE['taker']) <= available()[0] + D('1e-10')
            assert oid not in working and q > 0
            working[oid] = [side, reduce, p, q, t]
            if reduce:
                previous_pruned = ('close_submit', side, t)
        elif tag == 'fill':
            settle(*fields, t)
            evidence[fields[5]] += 1
            if fields[2]:
                previous_pruned = ('position_reduced', fields[1], t)
        elif tag == 'reduce_prune':
            oid, was, after, why = fields
            side, _, _, left, _ = working[oid]
            assert previous_pruned == (why, side, t) and was == left and 0 <= after < was
            assert working[oid][1]
            priority = [(key, row) for key, row in working.items() if row[1] and row[0] == side]
            priority.sort(key=lambda item: (-side * item[1][2], item[0]))
            cap = held.get(-side, {}).get('qty', 0)
            for key, row in priority:
                allowed = min(row[3], cap)
                cap -= allowed
                if key == oid:
                    assert after == allowed
                    break
            if after:
                working[oid][3] = after
            else:
                del working[oid]
        elif tag == 'ticker':
            show = bisect.bisect_right(times, t-100) - 1
            q = quoted[show]
            assert fields == [q[0], q[1][0][0], q[2][0][0]]
            last_ask = fields[-1]
        elif tag == 'account':
            current_cash, reserve = available()
            near(fields[0]['Stocks'], current_cash)
            near(fields[0]['FrozenStocks'], reserve)
        elif tag == 'records':
            source_state(fields[0], t, *fields[1:])
        elif tag == 'poll':
            assert set(fields[0]) == set(working)
        elif tag == 'hold':
            sats = fields[0]
            reported_position = {p['side']: p['qty'] for p in sats}
            assert reported_position == {side: p['qty'] for side, p in held.items()}
            for p in sats: near(p['cost'], held[p['side']]['cost'])
        else:
            assert tag == 'direction' and fields[0] in {'buy', 'sell', 'closebuy', 'closesell'}

    end = run['terminal']
    assert end['at'] == data['end']-1 and run['required'] is None
    evolve(end['at'])
    transitions = Counter()
    for record, expected in zip(run['regimes'], independently_observed[:len(run['regimes'])], strict=True):
        assert record[1] == expected[0] and [int(round(r*100)) for r in record[2:]] == expected[1:]
        transitions[record[1]] += 1
    assert transitions[20] and transitions[30] and evidence['source_cancel'] == 0
    for a,b in zip(closed,run['closed'],strict=True):
        assert a.keys() == b.keys()
        for key in a: near(a[key],b[key])
    assert len(held) == len(end['position']) and len(working) == len(end['pending'])
    for row in end['position']:
        for key, value in held[row['side']].items(): near(value, row[key])
    for o in end['pending']:
        assert working[o['id']] == [o['side'],o['reduce'],o['limit'],o['left'],o['arrival']]
    midpoint = D(observed[1][0][0] + observed[2][0][0]) / 2
    open_pnl = sum(side*(p['cost'] - D(p['qty'] * FACE) / midpoint) for side,p in held.items())
    for key,value in [('wallet',balance),('gross',gross),('fees',commission),('marked_gross',gross+open_pnl),
                      ('marked_net',balance-INIT+open_pnl),('dd_gross',dd_gross),('dd_net',dd_net),('minStress',min_stress),
                      ('turnover',total_contracts)]: near(end[key],value)
    closed_pnl = sum((p['gross'] for p in closed),D(0))
    closed_fees = sum((p['fees'] for p in closed),D(0))
    return {'delay_ms':run['latency_ms'],'daily_phase_ms':run['day_phase_ms'],
            'closed_positions':len(closed),'gross_wins':sum(p['gross']>0 for p in closed),
            'net_wins':sum(p['gross']>p['fees'] for p in closed),'closed_gross_eth':closed_pnl,
            'closed_fees_eth':closed_fees,'closed_net_eth':closed_pnl-closed_fees,
            'wallet_realized_gross_eth':gross,'wallet_realized_net_eth':balance-INIT,
            'midpoint_marked_gross_eth':gross+open_pnl,'midpoint_marked_net_eth':balance-INIT+open_pnl,
            'midpoint_marked_gross_drawdown_eth':dd_gross,'midpoint_marked_net_drawdown_eth':dd_net,
            'isolated_relative_margin_surplus_bound':min_stress,'total_fees_eth':commission,
            'terminal_positions':end['position'],'terminal_orders':end['pending'],
            'source_regimes':transitions,'events_verified':evidence,'closed_ledger':closed}


if __name__=='__main__':
    data, receipt=read('input4910.json.gz'),read('receipt4910.json.gz')
    assert receipt['input_sha256']==digest(ROOT/'input4910.json.gz')
    assert receipt['worker_sha256']==digest(ROOT/'replay4910.cjs')
    assert receipt['deep_input_sha256']==digest(ROOT/'deep4910.json')
    assert digest(ROOT/'receipt4910.json.gz')==digest(ROOT/'repeat4910.json.gz')
    deep=json.loads((ROOT/'deep4910.json').read_bytes())
    assert code()==(data['source'],data['arguments'],data['provenance']['source'])
    for k in ('10','11'):
        assert digest(ROOT/f'depth-{k}.tar.gz')==data['provenance']['official_book'][k]['sha256']
    for k in ('aug','sep'):
        assert digest(ROOT/f'{k}-candles.zip')==data['provenance']['official_candles'][k]['sha256']
    assert digest(ROOT/'sep-trades.zip')==data['provenance']['official_trades']['sha256']
    identity=data['provenance']['independent_side_certificate']
    assert digest(ROOT/'depth-01.tar.gz')==identity['official']['sha256']
    assert digest(ROOT/'260925-09-01-quotes.csv.gz')==identity['third_party_quotes_sha256']
    results=[audit(data,deep,r) for r in receipt['results']]
    final={'strategy_id':4910,'market':data['contract'],'official_publisher':'https://www.fmz.com/strategy/171038',
           'scope':{'start_utc':utc(data['begin']),'end_exclusive_utc':utc(data['end']),'delivery_utc':utc(data['expiry']),
                    'coin_face_usd':10,'starting_eth':INIT,'leverage':5,'wallet_mode':'Isolated hedge',
                    'parameters':data['arguments'],'fees':FEE,
                    'margin_stress':'Every observed BBO midpoint expanded +/-5% by state. Assumed maintenance up to 5% of notional. Actual archived mark and private tier are not certified.',
                    'settlement':'No periodic perpetual funding in dated expiry futures. Daily 08:00 settlement applies only to cross margin; assumed isolated account. Delivery is outside the replay.',
                    'daily_setup':'Primary venue UTC+8 daily phase and 100 ms exchange call delay plus UTC and call-delay sensitivity. Book and trade timestamps are venue clocks with modeled 100 ms ticker visibility.',
                    'selection':'Original published regime thresholds switched from short to long on this exact book/candle interval.',
                    'venue_close_rule':'Hedge-mode closing orders are reduce-only and lower price-time priority remainders may be reduced by the venue.',
                    'valuation':'Mark-to-market drawdown uses observed BBO midpoints. Closed inverse P&L is settled from witnessed prices and quantities.'},
           'references':{'settlement':'https://www.okx.com/en-us/help/expiry-futures-daily-settlement-mechanism',
                         'reduce_only':'https://www.okx.com/en-ae/help/supplementary-information-for-the-upgrade-on-closing-and-tp-sl-orders-for',
                         'inverse_pnl':'https://www.okx.com/en-gb/help/expiry-futures-pnl-calculation-rules',
                         'quantity':'https://www.fmz.com/syntax-guide/struct/account'},
           'provenance':data['provenance'],'verification':{'source_worker_sha256':receipt['worker_sha256'],
                         'input_sha256':receipt['input_sha256'],'full_depth_clocks_sha256':receipt['deep_input_sha256'],
                         'repeat_identical':True,'receipt_sha256':digest(ROOT/'receipt4910.json.gz'),
                         'independent_verifier_sha256':digest(Path(__file__))},'results':results}
    out=ROOT/'fmz-native-round63-4910-okx-eth-quarter.json'
    out.write_bytes((json.dumps(final,ensure_ascii=False,indent=2,default=str)+'\n').encode())
    print(out,digest(out))
