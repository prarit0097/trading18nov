import ast
import asyncio
import bisect
import json
import logging
import sys
from decimal import Decimal as D
from enum import Enum
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Literal

import pydantic


ROOT = Path(__file__).resolve().parent
GROUP = ROOT.parent.parent
OLDER = GROUP / 'round64' / 'hummingbot5982'
PINS = OLDER / 'reproducibility'
TRADES = GROUP / 'round64' / 'hummingbot5983' / 'trades'
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLDER))
sys.path.insert(0, str(GROUP / 'round75' / 'xemm5992'))
import verify_pmmister5982 as prior
from replay5992 import SECOND, LATENCY, hash_file, load_trades


CAPITAL = D('200')
FEE = D('.001')


class Status(Enum):
    NOT_STARTED = 'NOT_STARTED'
    RUNNING = 'RUNNING'
    SHUTTING_DOWN = 'SHUTTING_DOWN'
    TERMINATED = 'TERMINATED'


class Close(Enum):
    TAKE_PROFIT = 'TAKE_PROFIT'
    STOP_LOSS = 'STOP_LOSS'
    TRAILING_STOP = 'TRAILING_STOP'
    TIME_LIMIT = 'TIME_LIMIT'
    POSITION_HOLD = 'POSITION_HOLD'
    EARLY_STOP = 'EARLY_STOP'
    INSUFFICIENT_BALANCE = 'INSUFFICIENT_BALANCE'
    EXPIRED = 'EXPIRED'
    FAILED = 'FAILED'


class ExecutorConfigBase(pydantic.BaseModel):
    id: str = 'offline'
    timestamp: float


class Tracked:
    def __init__(self, order_id):
        self.order_id, self.order = order_id, None

    def __getattr__(self, name):
        if self.order:
            return getattr(self.order, name)
        if name in ('executed_amount_base', 'cum_fees_base', 'cum_fees_quote'):
            return D(0)
        if name in ('is_done', 'is_open', 'is_filled'):
            return False
        return None


class ExecutorBase:
    def __init__(self, strategy, config, connectors, update_interval, max_retries):
        self._strategy, self.config = strategy, config
        self.connectors = {'binance': strategy.spot}
        self._status = Status.RUNNING
        self._current_retries, self._max_retries = 0, max_retries
        self.close_type, self.close_timestamp = None, None
        self._held_position_orders = []

    @staticmethod
    def is_perpetual_connector(name):
        assert name == 'binance'
        return False

    @property
    def status(self):
        return self._status

    @property
    def cum_fees_quote(self):
        return self.get_cum_fees_quote()

    def stop(self):
        self._status = Status.TERMINATED

    def get_in_flight_order(self, connector, order_id):
        return self._strategy.orders[order_id]

    def get_price(self, venue, pair, price_type):
        return self._strategy.spot.get_price_by_type(venue, pair, price_type)

    def get_trading_rules(self, venue, pair):
        return self._strategy.spot._trading_rules[pair]

    def adjust_order_candidates(self, venue, candidates):
        assert all(p.amount * p.price <= self._strategy.wallet['USDT'] for p in candidates)
        return candidates

    def place_order(self, **proposal):
        return self._strategy.stage_order(self, proposal)


def exact_runtime():
    env = prior.runtime(PINS, PINS)
    env.update({'ExecutorBase': ExecutorBase, 'TrackedOrder': Tracked, 'RunnableStatus': Status, 'CloseType': Close,
                'logging': logging, 'Decimal': D, 'model_validator': pydantic.model_validator, 'Literal': Literal,
                'ExecutorConfigBase': ExecutorConfigBase})
    base = GROUP / 'round71' / 'statarb5985' / 'executor_base.py'
    assert hash_file(base) == '9e2482dec46a68c7ea37e8377a0a95a1275a61f54df3691daff36ea505f9465d'
    class_body = next(n.body for n in ast.parse(base.read_bytes()).body if getattr(n, 'name', None) == 'ExecutorBase')
    prior.bind([n for n in class_body if getattr(n, 'name', None) == 'is_active'], base.name, env)
    ExecutorBase.is_active = env['is_active']
    check = GROUP / 'round71' / 'statarb5985' / 'validation.py'
    assert hash_file(check) == '31ca6612070fdd46816625a93458e1a5e11709ce5a47c7f289f1bcc19999e09b'
    prior.bind([n for n in ast.parse(check.read_bytes()).body if isinstance(n, ast.FunctionDef)], check.name, env)
    cfg = ast.parse((PINS / 'position_data_types.py').read_bytes())
    for node in (n for n in cfg.body if isinstance(n, ast.ClassDef)):
        prior.bind([node], 'position_data_types.py', env)
        env[node.name].model_rebuild(_types_namespace=env)
    pinned = ast.parse((PINS / 'position_executor.py').read_bytes())
    node = next(n for n in pinned.body if isinstance(n, ast.ClassDef) and n.name == 'PositionExecutor')
    prior.bind([node], 'position_executor.py', env)
    return env


class Spot(prior.Spot):
    def get_price_by_type(self, venue, pair, mode):
        assert venue == 'binance' and pair == self.pair
        if mode is self.env['PriceType'].BestBid:
            return self.bid
        if mode is self.env['PriceType'].BestAsk:
            return self.ask
        return self.mid

    def get_price(self, pair, is_buy):
        return self.ask if is_buy else self.bid


class TapeBroker:
    def __init__(self, env, pair, filters):
        self.env = env
        self.spot = Spot(env, pair, filters)
        self.t = None
        self.wallet = {'USDT': CAPITAL, pair.split('-')[0]: D(0)}
        self.orders, self.actions, self.fills, self.staged = {}, [], [], []
        self.executors, self.open_orders = {}, {}
        self.sequence, self.executor_sequence = 0, 0

    @property
    def current_timestamp(self):
        return self.t / SECOND

    def set_quote(self, t, q):
        self.t = t
        _, bid, ask = q
        self.spot.bid, self.spot.ask = bid, ask
        self.spot.mid, self.spot.as_of = (bid + ask) / 2, self.current_timestamp

    def stage_order(self, executor, req):
        self.sequence += 1
        id_ = 'sim-order-' + str(self.sequence)
        self.staged.append((id_, executor, req))
        return id_

    def cancel(self, connector_name, trading_pair, order_id):
        order = self.orders[order_id]
        if order.cancel is None:
            order.cancel = self.t + LATENCY

    async def commit_orders(self, latest_quote):
        for order_id, executor, request in self.staged:
            r = request
            assert r['order_type'] is self.env['OrderType'].LIMIT_MAKER
            self.spot.failure = self.spot.submission = None
            await self.env['_create_order'](self.spot, r['side'], order_id, r['trading_pair'], r['amount'], r['order_type'], r['price'])
            if self.spot.failure:
                self.actions.append({'kind':'venue rejects', 'time_us':self.t, 'id':order_id, 'reason':self.spot.failure[1]})
                executor.process_order_failed_event(0, self.spot, NS(order_id=order_id))
                continue
            a = self.spot.submission
            accept = self.t + LATENCY
            age, bid, ask = latest_quote(accept)
            is_buy = r['side'] is self.env['TradeType'].BUY
            assert a['amount'] * a['price'] >= D(5)
            if not (a['price'] < ask if is_buy else a['price'] > bid):
                self.actions.append({'kind':'post-only rejects', 'time_us':self.t, 'id':order_id})
                executor.process_order_failed_event(0, self.spot, NS(order_id=order_id))
                continue
            key = 'USDT' if is_buy else r['trading_pair'].split('-')[0]
            assert self.wallet[key] >= (a['amount'] * a['price'] if is_buy else a['amount'])
            fee_asset = r['trading_pair'].split('-')[0] if is_buy else 'USDT'
            order = NS(client_order_id=order_id, executor=executor, amount=a['amount'], price=a['price'], is_buy=is_buy,
                       accepted=accept, created=self.t, cancel=None, is_open=True, is_filled=False, is_done=False,
                       executed_amount_base=D(0), average_executed_price=D(0), last_update_timestamp=self.current_timestamp,
                       cum_fees_base=D(0), cum_fees_quote=D(0), fee_asset=fee_asset, position_action=r['position_action'].name,
                       venue_side_quote=[age,bid,ask])
            order.to_json = lambda order=order: {k: v for k, v in vars(order).items() if k not in ('executor','to_json')}
            self.orders[order_id] = order
            self.open_orders[order_id] = order
            executor.process_order_created_event(0, self.spot, NS(order_id=order_id))
            self.actions.append({'kind':'accepted order', 'id':order_id, 'executor':executor.config.id, 'is_buy':is_buy,
                                 'accepted_us':accept, 'price':a['price'], 'amount':a['amount']})
        self.staged.clear()

    def deliver_cancels(self):
        for order in list(self.open_orders.values()):
            if order.is_open and order.cancel is not None and order.cancel <= self.t:
                order.is_open, order.is_done = False, True
                self.open_orders.pop(order.client_order_id)
                order.executor.process_order_canceled_event(0, self.spot, NS(order_id=order.client_order_id))
                self.actions.append({'kind':'canceled', 'id':order.client_order_id,'time_us':order.cancel})

    def apply_print(self, row):
        visible, market, receipt, trade_id, aggressor, px, avail = row
        for o in list(self.open_orders.values()):
            if not o.is_open or o.accepted >= market or o.cancel is not None and o.cancel <= market:
                continue
            if not ((aggressor == 'sell' and px < o.price) if o.is_buy else (aggressor == 'buy' and px > o.price)):
                continue
            qty = min(o.amount - o.executed_amount_base, avail)
            if not qty:
                continue
            avail -= qty
            self.t = visible
            o.executed_amount_base += qty
            o.average_executed_price = o.price
            o.last_update_timestamp = self.current_timestamp
            fee = qty * FEE
            o.cum_fees_quote += fee * o.price
            base = self.spot.pair.split('-')[0]
            if o.is_buy:
                self.wallet[base] += qty - fee
                self.wallet['USDT'] -= qty * o.price
                o.cum_fees_base += fee
            else:
                self.wallet[base] -= qty
                self.wallet['USDT'] += qty * o.price - fee * o.price
            self.fills.append({'order':o.client_order_id,'source_executor':o.executor.config.id, 'is_buy':o.is_buy,
                'public_trade':row,'quantity':qty,'price':o.price,'fee':fee if o.is_buy else fee * o.price,'fee_currency':o.fee_asset})
            o.executor.process_order_filled_event(0, self.spot, NS(order_id=o.client_order_id))
            if o.executed_amount_base == o.amount:
                o.is_open, o.is_done, o.is_filled = False, True, True
                self.open_orders.pop(o.client_order_id)
                o.executor.process_order_completed_event(0, self.spot, NS(order_id=o.client_order_id,base_asset_amount=o.amount))


async def run(asset, output):
    env = exact_runtime()
    pair = asset+'-USDT'
    _, filt = prior.metadata(PINS)
    broker = TapeBroker(env,pair,filt[asset+'USDT'])
    config = prior.explicit_config(env, pair)
    config = config.model_copy(update={'total_amount_quote':CAPITAL})
    controller = env['PMMister'](config, prior.Provider(broker.spot))
    quotes = list(prior.book(PINS / 'quotes' / (asset+'USDT.csv.gz'),pair))
    qclock = [q[0] for q in quotes]
    tclock, prints = load_trades(TRADES / (asset+'USDT.csv.gz'))
    latest_quote = lambda t: quotes[bisect.bisect_right(qclock,t)-1]
    first = prior.DAY * SECOND + SECOND
    last = prior.DAY * SECOND + 86400 * SECOND
    terminal = None
    for tick in range(first,last,SECOND):
        broker.set_quote(tick,latest_quote(tick))
        broker.deliver_cancels()
        controller.executors_info = [NS(id=e.config.id, timestamp=e.config.timestamp, config=e.config,
          is_active=e.is_active, is_trading=e.is_trading, cum_fees_quote=e.cum_fees_quote,
          custom_info=e.get_custom_info()) for e in broker.executors.values()]
        if any(e.status is Status.TERMINATED and e.close_type is Close.POSITION_HOLD for e in broker.executors.values()):
            terminal = {'status':'POSITION_HOLD','time_us':tick}
            break
        await controller.update_processed_data()
        for request in controller.determine_executor_actions():
            if hasattr(request,'executor_config'):
                params = request.executor_config
                broker.executor_sequence += 1
                params.id = 'sim-executor-' + str(broker.executor_sequence)
                new = env['PositionExecutor'](broker,params)
                async def _no_sleep(delay):
                    return None
                new._sleep = _no_sleep
                broker.executors[params.id] = new
                await new.validate_sufficient_balance()
            else:
                broker.executors[request.executor_id].early_stop(request.keep_position)
        for item in broker.executors.values():
            if item.status is not Status.TERMINATED:
                await item.control_task()
            if item.status is Status.TERMINATED and item.close_type is Close.TAKE_PROFIT:
                terminal = {'status':'TAKE_PROFIT','time_us':tick,'executor':item.config.id,'closed_base':item.close_filled_amount,
                            'modeled_source_gross':item.trade_pnl_quote,'modeled_source_fees':item.cum_fees_quote}
                break
        if terminal:
            break
        # Completed no-fill refreshes carry no order timestamp after the native cancellation callback.
        for key, entry in list(broker.executors.items()):
            if entry.status is Status.TERMINATED and entry.close_type is Close.EARLY_STOP and entry.open_filled_amount == 0:
                assert entry.get_custom_info()['open_order_last_update'] is None
                broker.executors.pop(key)
        await broker.commit_orders(latest_quote)
        lo,hi=bisect.bisect_right(tclock,tick),bisect.bisect_right(tclock,tick+SECOND)
        for record in prints[lo:hi]:
            broker.apply_print(record)
    output_doc = {'asset':asset,'fixed_params':{'portfolio_budget':CAPITAL,'configured_allocation':config.portfolio_allocation,
                   'normalized_quote_per_buy_level':config.get_spreads_and_amounts_in_quote(env['TradeType'].BUY)[1][0],
                   'refresh':config.executor_refresh_time,'maker_tp':config.take_profit,'position_hold_after':config.buy_position_effectivization_time},
                   'terminal':terminal,'first_tick':first,'last_tick':tick,'wallet':broker.wallet,'actions':broker.actions,'fills':broker.fills,
                   'quote_archive_sha256': hash_file(PINS / 'quotes' / (asset+'USDT.csv.gz')),
                   'print_archive_sha256':hash_file(TRADES / (asset+'USDT.csv.gz'))}
    (ROOT / output).write_text(json.dumps(output_doc,indent=2,default=str)+'\n',encoding='utf8')
    print(asset, terminal,'actions',len(broker.actions),'fills',broker.fills)


if __name__ == '__main__':
    asyncio.run(run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else sys.argv[1]+'-source5982.json'))
