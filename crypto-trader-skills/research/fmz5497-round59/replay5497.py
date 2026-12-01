"""Execute the unchanged #5497 Python in the offline Binance Spot host."""

import ast
import builtins
import gzip
import hashlib
import json
import math
import sys
from collections import Counter, deque
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS

COIN = 100_000_000
NOTIONAL = D(COIN * 100)
START_CASH = D(1000)
FEE = D('.001')


class EndOfTape(BaseException):
    """Strategy catches ordinary adapter errors. Historical end must escape."""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def truncate(value, places):
    p = 10 ** places
    return int(D(str(value)) * p) / p


class Spot:
    def __init__(self, data, delay):
        self.begin = self.at = data['begin']
        self.end = data['end']
        self.delay = delay
        self.depths, self.quotes, self.tape = (data[k] for k in ('book_snapshot_5', 'quotes', 'trades'))
        self.native = dict(t=0, d=0, q=0)
        self.book = self.quote = self.trade = None
        self.cash, self.base, self.fees = START_CASH, 0, D(0)
        self.peak_net = self.peak_gross = START_CASH
        self.dd_net = self.dd_gross = D(0)
        self.orders, self.fifo, self.closed = {}, deque(), {}
        self.next_id = 1
        self.counts = Counter()
        self.events = []
        self.consumed = Counter()
        self.active_book = None
        self.current_minute = None
        self.candles = []
        self.advance(self.begin)

    def equities(self):
        value = D(self.base * (self.quote[3] + self.quote[5])) / (2 * NOTIONAL) if self.base else D(0)
        net = self.cash + value
        return net + self.fees, net

    def mark(self):
        gross, net = self.equities()
        self.peak_gross = max(self.peak_gross, gross)
        self.peak_net = max(self.peak_net, net)
        self.dd_gross = max(self.dd_gross, self.peak_gross - gross)
        self.dd_net = max(self.dd_net, self.peak_net - net)

    def record_trade(self, row):
        self.trade = row
        minute = row[1] // 60_000_000
        p, q = row[5:]
        if self.current_minute is None or self.current_minute[0] != minute:
            if self.current_minute is not None:
                self.candles.append(self.current_minute)
            self.current_minute = [minute, p, p, p, p, q]
        else:
            cur = self.current_minute
            cur[2], cur[3], cur[4], cur[5] = max(cur[2], p), min(cur[3], p), p, cur[5] + q

    def tape_match(self, row):
        if not self.orders:
            return
        available = row[6]
        eligible = [o for o in self.orders.values()
                    if row[1] > o['at'] and ((o['side'] == 1 and row[4] == 0 and row[5] < o['price'])
                                           or (o['side'] == -1 and row[4] == 1 and row[5] > o['price']))]
        for order in sorted(eligible, key=lambda o: (-o['side'] * o['price'], o['id'])):
            fill = min(available, order['remaining'])
            self.match(order, fill, order['price'], 'maker', row)
            available -= fill
            if not available:
                break

    def advance(self, target):
        end = min(target, self.end - 1)
        while True:
            ti, di, qi = (self.native[k] for k in ('t', 'd', 'q'))
            t = self.tape[ti][0] if ti < len(self.tape) else math.inf
            d = self.depths[di][0] if di < len(self.depths) else math.inf
            q = self.quotes[qi][0] if qi < len(self.quotes) else math.inf
            earliest = min(q, d, t)
            if earliest > end:
                break
            self.at = earliest
            if earliest == q:
                self.quote = self.quotes[qi]
                self.native['q'] += 1
                if self.at >= self.begin:
                    self.mark()
            elif earliest == d:
                self.book = self.depths[di]
                self.native['d'] += 1
            else:
                self.record_trade(self.tape[ti])
                self.native['t'] += 1
                self.tape_match(self.trade)
        self.at = end
        assert self.trade and self.quote and self.book
        if target >= self.end:
            raise EndOfTape

    def receive(self, name):
        self.counts[name] += 1
        self.advance(self.at + self.delay)

    def _available(self):
        earmarked_cash = sum((D(o['price'] * o['remaining']) / NOTIONAL * (1 + FEE)
                             for o in self.orders.values() if o['side'] == 1), D(0))
        earmarked_base = sum(o['remaining'] for o in self.orders.values() if o['side'] == -1)
        assert self.cash >= earmarked_cash and self.base >= earmarked_base
        return self.cash - earmarked_cash, self.base - earmarked_base, earmarked_cash, earmarked_base

    def match(self, order, qty, price, kind, proof):
        assert 0 < qty <= order['remaining']
        oid, side = order['id'], order['side']
        assert price <= order['price'] if side == 1 else price >= order['price']
        value = D(qty * price) / NOTIONAL
        fee = value * FEE
        self.fees += fee
        self.base += side * qty
        self.cash -= side * value + fee
        if side == 1:
            self.fifo.append([qty, price])
        else:
            sell = self.closed.setdefault(oid, {'order': oid, 'qty': 0, 'gross': D(0), 'fees': D(0)})
            size = qty
            while size:
                held, opened = self.fifo[0]
                used = min(held, size)
                sell['qty'] += used
                sell['gross'] += D(used * (price - opened)) / NOTIONAL
                sell['fees'] += D(used * (price + opened)) / NOTIONAL * FEE
                if used == held:
                    self.fifo.popleft()
                else:
                    self.fifo[0][0] -= used
                size -= used
        order['remaining'] -= qty
        if not order['remaining']:
            del self.orders[oid]
        self._available()
        self.events.append(['fill', self.at, oid, side, qty, price, kind, proof, str(fee)])
        self.mark()

    def submit(self, side, raw_price, raw_qty):
        self.receive('Buy' if side == 1 else 'Sell')
        p = D(str(raw_price)) * 100
        q = D(str(raw_qty)) * COIN
        price, qty = int(p), int(q)
        cash, base, _, _ = self._available()
        value = p * q / NOTIONAL
        reason = ('price_or_amount_filter' if price != p or qty != q or qty % 1000 or not price or not qty else
                  'minimum_notional' if value < 10 else
                  'insufficient_cash' if side == 1 and value * (1 + FEE) > cash else
                  'insufficient_base' if side == -1 and qty > base else None)
        if reason:
            self.events.append(['reject', self.at, side, price, qty, reason])
            return None
        oid = self.next_id
        self.next_id += 1
        order = {'id': oid, 'side': side, 'price': price, 'remaining': qty, 'at': self.at}
        self.orders[oid] = order
        bst = self.book if self.book[0] >= self.quote[0] else self.quote
        assert bst[0] <= self.at
        if bst[:3] != self.active_book:
            self.active_book = bst[:3]
            self.consumed.clear()
        self.events.append(['order', self.at, oid, side, price, qty, bst[:3]])
        crossed_levels = 0
        start = 3 if side == 1 else 5
        for i in range(start, len(bst), 4):
            level, depth = bst[i:i+2]
            if not order['remaining'] or (level > price if side == 1 else level < price):
                break
            assert self.at - bst[1] <= 2_000_000, 'Crossing book stale'
            crossed_levels += 1
            used = self.consumed[side, level]
            fill = min(order['remaining'], depth - used)
            if fill > 0:
                self.consumed[side, level] += fill
                self.match(order, fill, level, 'taker', [*bst[:3], i, used])
        assert not order['remaining'] or crossed_levels < (len(bst) - 3) // 4, 'Unobserved deeper liquidity'
        return oid

    def GetName(self):
        return 'Binance'

    def GetCurrency(self):
        return 'BTC_USDT'

    def GetAccount(self):
        self.receive('GetAccount')
        cash, base, earmarked_cash, earmarked_base = self._available()
        self.events.append(['account', self.at, str(cash), base])
        return {'Balance': float(cash), 'Stocks': base / COIN,
                'FrozenBalance': float(earmarked_cash), 'FrozenStocks': earmarked_base / COIN}

    def GetTicker(self):
        self.receive('GetTicker')
        bid, ask = self.quote[5] / 100, self.quote[3] / 100
        self.events.append(['ticker', self.at, self.quote[:3], self.quote[5], self.quote[3]])
        # The source coalesces these diagnostic fields but its trading branch reads only bid/ask.
        _, _, high, low, last, volume = self.current_minute
        return {'Buy': bid, 'Sell': ask, 'Last': last / 100,
                'High': high / 100, 'Low': low / 100, 'Volume': volume / COIN}

    def GetDepth(self):
        self.receive('GetDepth')
        return {'Asks': [{'Price': self.book[i] / 100, 'Amount': self.book[i+1] / COIN}
                         for i in range(3, len(self.book), 4)],
                'Bids': [{'Price': self.book[i] / 100, 'Amount': self.book[i+1] / COIN}
                         for i in range(5, len(self.book), 4)]}

    def GetRecords(self, period):
        assert period == 60
        self.receive('GetRecords')
        return [dict(zip(['Time', 'Open', 'High', 'Low', 'Close', 'Volume'],
                         (m * 60_000, o / 100, h / 100, l / 100, c / 100, v / COIN)))
                for m, o, h, l, c, v in self.candles[-50:]]

    def GetOrders(self):
        self.receive('GetOrders')
        self.events.append(['orders', self.at, list(self.orders)])
        return [NS(Id=oid) for oid in self.orders]

    def CancelOrder(self, order_id):
        self.receive('CancelOrder')
        found = self.orders.pop(order_id, None) is not None
        self.events.append(['cancel', self.at, order_id, found])
        return found

    def Buy(self, price, qty):
        return self.submit(1, price, qty)

    def Sell(self, price, qty):
        return self.submit(-1, price, qty)

    def sleep(self, ms):
        assert ms == 1000
        self.events.append(['round', self.at])
        self.advance(self.at + 1_000_000)


def replay(data, label, delay):
    host = Spot(data, delay)
    permitted = {name: getattr(builtins, name) for name in (
        '__build_class__', 'range', 'len', 'min', 'max', 'True', 'False') if hasattr(builtins, name)}

    def import_checked(name, *args, **kwargs):
        assert name in ('numpy', 'json')
        return builtins.__import__(name, *args, **kwargs)

    permitted['__import__'] = import_checked
    source_globals = {'__builtins__': permitted, '__name__': 'archived_fmz_5497',
                      'exchange': host, 'exchanges': [host], 'PERIOD_M1': 60,
                      'Sleep': host.sleep, '_N': truncate, 'Log': lambda *args: None,
                      'time': NS(time=lambda: host.at / 1_000_000), **data[label+'_arguments']}
    compiled = compile(ast.parse(data['source']), 'pinned-fmz-5497.py', 'exec')
    exec(compiled, source_globals)
    try:
        source_globals['main']()
    except EndOfTape:
        pass
    else:
        raise RuntimeError('Source exited unexpectedly')
    gross, net = host.equities()
    return {'arguments': label, 'api_delay_us': delay, 'counts': host.counts, 'journal': host.events,
            'terminal': {'at': host.at, 'cash_usdt': host.cash, 'base_atoms': host.base,
                         'fees_paid_usdt': host.fees, 'gross_mark_pnl_usdt': gross - START_CASH,
                         'net_mark_pnl_usdt': net - START_CASH, 'gross_drawdown_usdt': host.dd_gross,
                         'net_drawdown_usdt': host.dd_net, 'pending': list(host.orders.values()),
                         'fifo': list(host.fifo), 'fifo_closed': list(host.closed.values()),
                         'final_mark_quote': host.quote}}


if __name__ == '__main__':
    raw = Path('input5497.json.gz').read_bytes()
    payload = json.loads(gzip.decompress(raw))
    assert sha(payload['source'].encode()) == payload['provenance']['source']['body_sha256']
    scenarios = [('published', 200_000), ('causal', 200_000), ('causal', 100_000), ('causal', 500_000)]
    out = {'input_sha256': sha(raw), 'worker_sha256': sha(Path(__file__).read_bytes()),
           'results': [replay(payload, label, delay) for label, delay in scenarios]}
    wire = json.dumps(out, default=str, separators=(',', ':')).encode()
    Path(sys.argv[1] if len(sys.argv) > 1 else 'receipt5497.json.gz').write_bytes(gzip.compress(wire, mtime=0))
