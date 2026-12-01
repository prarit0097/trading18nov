import asyncio
import csv
import gzip
import json
import logging
import sys
from collections import Counter
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parent
OLDER = ROOT.parent.parent / 'round66' / 'pmm5996'
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLDER))
import verify_pmm5996 as source


SYMBOL = 'ETHUSDT'
T0 = source.DAY
US = 1_000_000
RECEIPT = 250_000
MAX_BBO_AGE = 3 * US
CAPITAL = D('2000')
BID_PCT = '0.10'
ASK_PCT = '0.20'
FEES = {'maker': D('0.0002'), 'taker': D('0.0005')}


class IncompleteMarket(Exception):
    pass


@dataclass
class Quote:
    received: int
    observed: int
    bid: D
    ask: D
    bid_amount: D
    ask_amount: D


@dataclass
class Print:
    received: int
    observed: int
    id: int
    side: str
    price: D
    qty: D


def quote_stream():
    path = OLDER / f'{SYMBOL}-quotes.csv.gz'
    source.checked(path, source.MARKET_HASH[SYMBOL]['quotes'])
    with gzip.open(path, 'rt', newline='', encoding='ascii') as stream:
        prev = 0
        for row in csv.DictReader(stream):
            q = Quote(int(row['local_timestamp']), int(row['timestamp']), D(row['bid_price']), D(row['ask_price']),
                      D(row['bid_amount']), D(row['ask_amount']))
            assert row['symbol'] == SYMBOL and row['exchange'] == 'binance-futures'
            assert prev <= q.received and q.observed <= q.received and 0 < q.bid < q.ask
            prev = q.received
            yield q


def print_stream():
    path = OLDER / f'{SYMBOL}-tardis-trades.csv.gz'
    source.checked(path, source.MARKET_HASH[SYMBOL]['trade_copy'])
    with gzip.open(path, 'rt', newline='', encoding='ascii') as stream:
        at, ident = 0, 0
        for row in csv.DictReader(stream):
            t = Print(int(row['local_timestamp']), int(row['timestamp']), int(row['id']),
                      row['side'], D(row['price']), D(row['amount']))
            assert row['symbol'] == SYMBOL and row['exchange'] == 'binance-futures' and t.side in ('buy','sell')
            assert t.id > ident and at <= t.received and t.observed <= t.received
            at, ident = t.received, t.id
            yield t


class Exchange:
    def __init__(self, env, strategy, host, rules):
        self.env, self.strategy, self.host, self.rules = env, strategy, host, rules
        self.at = T0 * US
        self.book = None
        self.active = {}
        self.queue = []
        self.events = []
        self.fills = []
        self.funding = []
        self.margin = D(0)
        self.source_route = 'opening maker quote'
        self.position = D(0)
        self.entry = D(0)
        self.gross = D(0)
        self.fee = D(0)
        self.closed_steps = 0
        self.marked = []
        self.crossing_usage = defaultdict(D)
        self.source_funding = source.funding(OLDER, SYMBOL)

    def book_at(self, instant):
        q = self.book
        if q is None or not 0 <= instant - q.received < MAX_BBO_AGE:
            raise IncompleteMarket(f'No sufficiently fresh top of book at {instant}')
        return q

    def check_budget(self, candidates, *, all_or_none):
        assert all_or_none and all(c.is_maker and c.leverage == 5 for c in candidates)
        total = sum(c.amount*c.price*(1/c.leverage + FEES['taker']) for c in candidates)
        old = sum(o.left*o.price*(D('0.20') + FEES['taker']) for o in self.strategy.active_orders if o.position_action.name == 'OPEN')
        assert self.position == 0
        self.margin = max(self.margin,total+old)
        assert total + old < CAPITAL
        return candidates

    def record(self, market, amount, side, order_type, price, position_action):
        ident = source.StrategyBase.record(self.strategy, market, amount, side, order_type, price, position_action)
        order = self.strategy.created[-1]
        assert order.client_order_id == ident
        assert amount > 0 and amount % D(self.rules['step']) == 0 and price % D(self.rules['tick']) == 0
        assert amount >= D(self.rules['minimum_qty']) and amount*price >= D(self.rules['minimum_notional'])
        assert order_type is self.env['OrderType'].LIMIT
        order.left = amount
        order.base_currency = self.host.asset.split('-')[0]
        order.quote_currency = self.host.asset.split('-')[1]
        order.created_us = self.at
        order.decision_book = vars(self.book_at(self.at))
        order.source_route = self.source_route
        order.ack = self.at + RECEIPT
        order.cancel_ack = None
        self.queue.append((order.ack, 'admit', order))
        return ident

    def cancel(self, market, order_id):
        order = next((o for o in self.strategy.active_orders if o.client_order_id == order_id), None)
        if order is not None and order.cancel_ack is None:
            order.cancel_ack = self.at + RECEIPT
            self.queue.append((order.cancel_ack, 'cancel', order))

    async def process_ack(self, instant, kind, order):
        if kind == 'cancel':
            if order in self.strategy.active_orders:
                source.StrategyBase.cancel_order(self.strategy,self.strategy._market_info,order.client_order_id)
                self.active.pop(order.client_order_id, None)
                self.events.append({'event':kind,'id':order.client_order_id,'modeled_us':instant})
            return
        capture = []

        async def send_order(**kwargs):
            capture.append(kwargs['data'])
            return {'orderId':len(self.events)+1,'updateTime':instant//1000}

        async def symbol(trading_pair):
            assert trading_pair == self.host.asset
            return SYMBOL

        wire = NS(position_mode=self.env['PositionMode'].ONEWAY,
                  exchange_symbol_associated_to_pair=symbol,_api_post=send_order)
        await self.env['_place_order'](wire,order.client_order_id,self.host.asset,order.quantity,
                                       self.env['TradeType']['BUY' if order.is_buy else 'SELL'],order.order_type,
                                       order.price,order.position_action)
        [request] = capture
        assert request['timeInForce'] == 'GTC' and request['type'] == 'LIMIT'
        assert (request.get('reduceOnly') == 'true') == (order.position_action.name == 'CLOSE')
        q = self.book_at(instant)
        self.events.append({'event':kind,'id':order.client_order_id,'source_request_us':order.created_us,'modeled_us':instant,
                            'price':order.price,'position_action':order.position_action.name,'book':vars(q),'wire':request,
                            'decision_book':order.decision_book,'source_route':order.source_route})
        self.active[order.client_order_id] = order
        matching_price = q.ask if order.is_buy else q.bid
        crosses = order.price >= matching_price if order.is_buy else order.price <= matching_price
        if crosses:
            size = q.ask_amount if order.is_buy else q.bid_amount
            receipt_side = (q.received,order.is_buy)
            if order.left + self.crossing_usage[receipt_side] > size:
                raise IncompleteMarket('Insufficient historical level-one liquidity at crossing GTC order')
            self.crossing_usage[receipt_side] += order.left
            self.fill(order,order.left,matching_price,instant,'taker',{'kind':'causal BBO crossing GTC','book':vars(q)})

    def fill(self, order, amount, price, instant, fill_type, witness):
        delta = amount if order.is_buy else -amount
        prior = self.position
        close = prior != 0 and ((prior > 0) != (delta > 0))
        if order.position_action.name == 'CLOSE':
            assert close and amount <= abs(prior)
        elif close:
            raise IncompleteMarket('Opening order crossed an existing ONEWAY position during cancellation')
        if close:
            self.gross += (price-self.entry)*amount*(1 if prior>0 else -1)
        else:
            self.entry = (abs(prior)*self.entry + amount*price)/(abs(prior)+amount)
        self.position += delta
        self.fee += amount*price*FEES[fill_type]
        order.left -= amount
        self.fills.append({'order':order.client_order_id,'direction':'BUY' if order.is_buy else 'SELL',
                           'position_action':order.position_action.name,'modeled_us':instant,'fill_class':fill_type,
                           'qty':amount,'price':price,'fee_usdt':amount*price*FEES[fill_type],
                           'remaining_position':self.position,'remaining_order':order.left,'witness':witness})
        self.host.account_positions.clear()
        if self.position:
            self.host.account_positions['eth'] = NS(trading_pair=self.host.asset,amount=self.position,entry_price=self.entry)
        else:
            self.closed_steps += 1
        event = NS(order_id=order.client_order_id, trade_type=self.env['TradeType']['BUY' if order.is_buy else 'SELL'],amount=amount)
        self.strategy.did_fill_order(event)
        if order.left == 0:
            completion = self.strategy.did_complete_buy_order if order.is_buy else self.strategy.did_complete_sell_order
            completion(event)
            self.active.pop(order.client_order_id)
            self.strategy._sb_order_tracker.market_pair_to_active_orders[self.strategy._market_info].remove(order)

    def accept_print(self, trade):
        remaining = trade.qty
        for order in tuple(self.active.values()):
            if not remaining:
                break
            matches = trade.side == ('sell' if order.is_buy else 'buy')
            through = trade.price < order.price if order.is_buy else trade.price > order.price
            if matches and through and trade.observed > order.ack:
                amount = min(remaining,order.left)
                self.fill(order,amount,order.price,trade.received,'maker',{'kind':'strict signed trade-through',**vars(trade)})
                remaining -= amount

    def mark(self):
        funding = sum((r['posting_usdt'] for r in self.funding),D(0))
        cash = self.gross - self.fee + funding
        if not self.position:
            equity = cash
        else:
            bid_or_ask = self.book.bid if self.position > 0 else self.book.ask
            equity = cash + (bid_or_ask-self.entry)*self.position - abs(self.position)*bid_or_ask*FEES['taker']
        if self.fills:
            self.marked.append((self.at,equity))

    def apply_funding(self, row):
        posted = -self.position*D(row['settled_rate'])*D(row['settlement_mark'])
        self.funding.append({**row,'position':self.position,'posting_usdt':posted})


async def replay(env, rules, bid_pct, ask_pct):
    strategy, host = await source.make_derivative_fixture(env,SYMBOL,rules)
    assert env['c_map']['bid_spread'].validator(bid_pct) is None
    assert env['c_map']['ask_spread'].validator(ask_pct) is None
    strategy.bid_spread = D(bid_pct)/100
    strategy.ask_spread = D(ask_pct)/100
    assert strategy._position_mode.name == 'ONEWAY' and strategy._leverage == 5 and strategy._order_amount == 1
    assert strategy._order_refresh_time == 60 and strategy._filled_order_delay == 60
    assert strategy._stop_loss_spread == strategy._long_profit_taking_spread == strategy._short_profit_taking_spread == 0
    assert strategy._stop_loss_slippage_buffer == D('0.005')
    offline = Exchange(env,strategy,host,rules)
    strategy.record = offline.record
    strategy.cancel_order = offline.cancel
    strategy.log_with_clock = lambda level,msg: None
    strategy.notify_hb_app_with_timestamp = strategy.notify_hb_app
    tracker = strategy._sb_order_tracker
    tracker.get_limit_order = lambda market,ident: next((o for o in strategy.active_orders if o.client_order_id==ident),None)
    tracker.get_shadow_market_pair_from_order_id = lambda ident: strategy._market_info
    host.adjust_candidates = offline.check_budget
    native_tp, native_stop = strategy.profit_taking_proposal, strategy.stop_loss_proposal

    def take_profit(mode,positions):
        offline.source_route='profit_taking_proposal'
        return native_tp(mode,positions)

    def stop_loss(mode,positions):
        offline.source_route='stop_loss_proposal'
        return native_stop(mode,positions)

    strategy.profit_taking_proposal=take_profit
    strategy.stop_loss_proposal=stop_loss

    quotes, prints = quote_stream(), print_stream()
    q, t = next(quotes,None), next(prints,None)
    f = [(int(datetime.fromisoformat(row['time']).timestamp()*US),row) for row in offline.source_funding]
    counts = Counter()
    stop = 'day exhausted before first flat closed cohort'
    try:
        for sec in range(T0+11,T0+86400):
            now=sec*US
            while True:
                options = [(q.received,0) if q else (10**30,0),(t.received,3) if t else (10**30,3),
                           (offline.queue[0][0],2) if offline.queue else (10**30,2),(f[0][0],1) if f else (10**30,1)]
                instant,event=min(options)
                if instant>now:
                    break
                if event==0:
                    offline.book=q
                    q=next(quotes,None)
                    counts['causal_quotes']+=1
                elif event==1:
                    _,row=f.pop(0)
                    offline.apply_funding(row)
                elif event==2:
                    _,kind,order=offline.queue.pop(0)
                    await offline.process_ack(instant,kind,order)
                else:
                    offline.accept_print(t)
                    t=next(prints,None)
                    counts['causal_trades']+=1
            book=offline.book_at(now)
            host.bid,host.ask=book.bid,book.ask
            offline.at=now
            offline.mark()
            assert not offline.closed_steps or offline.position==0
            if offline.closed_steps and not offline.active and not offline.queue:
                assert len(strategy.active_orders)==0
                stop='First source-managed unencumbered flat cohort'
                break
            strategy.current_timestamp=sec
            offline.source_route='opening maker quote'
            strategy.tick(sec)
            counts['ticks']+=1
    except IncompleteMarket as err:
        stop=str(err)
    return {'status':stop,'counts':dict(counts),'date':'2026-11-01','parameters':{'bid_spread_pct':bid_pct,'ask_spread_pct':ask_pct},
            'state':{'remaining_position':offline.position,'remaining_order_ids':[o.client_order_id for o in strategy.active_orders],
                     'closed_steps':offline.closed_steps,'last_tick_us':offline.at,'model_max_margin_requirement':offline.margin},
            'orders':offline.events,'fills':offline.fills,'funding_cashflows':offline.funding,'funding_records':offline.source_funding,
            'gross_usdt':offline.gross,'fee_usdt':offline.fee,'observed_marked':offline.marked}


async def main():
    logging.basicConfig(level=logging.WARNING)
    env, _, _ = source.runtime(OLDER)
    rules = source.venue_rules(OLDER)['rules'][SYMBOL]
    result=await replay(env,rules,BID_PCT,ASK_PCT)
    output=sys.argv[1] if len(sys.argv)>1 else 'exact-action5996.json'
    (ROOT / output).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
    print(result['status'],result['state'],result['gross_usdt'],result['fee_usdt'])
    for fill in result['fills']:
        print(fill)


if __name__=='__main__':
    asyncio.run(main())
