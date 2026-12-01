import ast
import asyncio
import json
import logging
import sys
from decimal import Decimal
from enum import Enum
from hashlib import file_digest
from pathlib import Path
from types import SimpleNamespace

from screen5986 import LATENCY, SECOND, before, books, trades


ROOT = Path(__file__).resolve().parent
D = Decimal
PAIR = 'BTC-USDT'
DATE = '2026-09-01'
PINS = {
    'controller.py': 'd18e1a7d99db6dd543c890b33b3d74cb87eae65bcdb0082a2c6e1cb77c2db883',
    'executor.py': '475644e5c9b3d018b775584295c5890160730bd004e73f0748ff938cb776e035',
    'trade_fee.py': '9d68b4f659710ab665ee32c887f5fec842fe3fe42b570899a3a69dba4d84a9f7',
    'okx_utils.py': 'b748a1eb1ae8fc416386b29ba402e808f68740734f172c8aba87727778ac6078',
    'binance_utils.py': '02f7ba5a5a5551d1ed8c02b0c452313fabb9c1bb867b0fd59ee86b1d0095bc17',
}


def digest(name):
    with (ROOT / name).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def read_json(name):
    return json.loads((ROOT / name).read_bytes())


def write_json(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, default=str) + '\n', encoding='utf-8')


def class_ast(file, class_name):
    if file in PINS:
        assert digest(file) == PINS[file]
    parsed = ast.parse((ROOT / file).read_bytes(), filename=file)
    return next(node for node in parsed.body if isinstance(node, ast.ClassDef) and node.name == class_name)


def install_nodes(nodes, args, filename):
    units = ast.parse('from __future__ import annotations').body + nodes
    body = ast.fix_missing_locations(ast.Module(body=units, type_ignores=[]))
    exec(compile(body, filename, 'exec'), args)


def attach_methods(file, class_name, target, scope, names):
    nodes = [item for item in class_ast(file, class_name).body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name in names]
    assert set(names) == {n.name for n in nodes}
    install_nodes(nodes, scope, file)
    for item in nodes:
        setattr(target, item.name, scope[item.name])


class TradeType(Enum):
    BUY = 'buy'
    SELL = 'sell'


class OrderType(Enum):
    LIMIT = 'limit'
    MARKET = 'market'

    def is_limit_type(self):
        return self == self.LIMIT


class RunnableStatus(Enum):
    RUNNING = 'running'
    SHUTTING_DOWN = 'shutting down'
    TERMINATED = 'terminated'


class TrackedOrder:
    def __init__(self, order_id):
        self.order_id = order_id
        self.order = None

    @property
    def is_done(self):
        return self.order is not None and self.order.is_done

    def __getattr__(self, name):
        return getattr(self.order, name)


def market_side(book, is_buy):
    return book[1 if is_buy else 2]


def sweep(book, is_buy, amount):
    remaining, total = amount, D('0')
    for px, size in market_side(book, is_buy):
        taken = min(remaining, D(str(size)))
        total += taken * D(str(px))
        remaining -= taken
        if not remaining:
            return total / amount
    raise ValueError('Observed five-level book cannot fully match hedge')


def mid(book):
    return (D(str(book[1][0][0])) + D(str(book[2][0][0]))) / 2


class Fee:
    @staticmethod
    def _are_tokens_interchangeable(first, second):
        return first == second


class Connector:
    def __init__(self, host, name):
        self.host, self.name = host, name

    def supported_order_types(self):
        return [OrderType.MARKET, OrderType.LIMIT]

    async def get_quote_price(self, pair, is_buy, size):
        assert pair == PAIR
        return sweep(self.host.book(self.name), is_buy, size)

    def get_fee(self, *, is_maker, **_):
        fee = Fee()
        fee.percent = self.host.rates[self.name][is_maker]
        fee.flat_fees = []
        fee._get_exchange_rate = lambda trading_pair, _: self.host.get_pair_rate(trading_pair)
        return fee


def load_fee_defaults(name):
    assert digest(name) == PINS[name]
    body = ast.parse((ROOT / name).read_bytes()).body
    node = next(x for x in body if isinstance(x, ast.Assign) and any(getattr(t, 'id', None) == 'DEFAULT_FEES' for t in x.targets))
    args = {key.arg: ast.literal_eval(key.value.args[0]) for key in node.value.keywords if key.arg.endswith('_percent_fee_decimal')}
    return {True: D(args['maker_percent_fee_decimal']), False: D(args['taker_percent_fee_decimal'])}


class Host:
    def __init__(self, maker, taker, start):
        self.lanes = {'okx': maker, 'binance': taker}
        self.now = start
        self.rates = {'okx': load_fee_defaults('okx_utils.py'), 'binance': load_fee_defaults('binance_utils.py')}
        self.connectors = {venue: Connector(self, venue) for venue in self.lanes}
        self.local_orders = {}
        self.lifecycle = []
        self.instruments = {
            'okx': read_json('okx-rules-alt.json')['data'][0],
            'binance': read_json('binance-rules-alt.json')['symbols'][0],
        }
        self.balance = {venue: {'quote': D(1000), 'base': D('.01')} for venue in self.lanes}
        self.filters = {x['filterType']: x for x in self.instruments['binance']['filters']}

    def book(self, name):
        return before(self.lanes[name], self.now)

    def get_pair_rate(self, pair):
        if pair == 'USDT-USDT':
            return D(1)
        assert pair == PAIR
        return mid(self.book('binance'))

    def cancel(self, connector, pair, order_id):
        order = self.local_orders[order_id]
        order.cancel_at = self.now + LATENCY
        order.is_open = False
        self.lifecycle.append({'event': 'cancel request', 'order': order_id, 'at': self.now, 'effective_at': order.cancel_at})


class ExecutorBase:
    def __init__(self, strategy, connectors, config, update_interval, max_retries):
        self.host = self._strategy = strategy
        self.connectors = strategy.connectors
        self._status = RunnableStatus.RUNNING
        self.close_type = None

    def get_price(self, venue, pair, *, price_type):
        return mid(self.host.book(venue))

    def adjust_order_candidates(self, venue, candidates):
        item = candidates[0]
        funds = self.host.balance[venue]
        if item.order_side == TradeType.BUY:
            assert funds['quote'] > item.amount * item.price * D('1.01')
        else:
            assert funds['base'] >= item.amount
        return candidates

    @classmethod
    def is_amm_connector(cls, *, exchange):
        return False

    def get_in_flight_order(self, venue, order_id):
        order = self.host.local_orders[order_id]
        assert venue == order.venue
        return order

    def place_order(self, *, connector_name, trading_pair, order_type, side, amount, price=None):
        host = self.host
        ident = len(host.local_orders) + 1
        tick = D(host.instruments['okx']['tickSz'])
        size_step = D(host.instruments['okx']['lotSz'] if connector_name == 'okx' else host.filters['LOT_SIZE']['stepSize'])
        qty = (amount // size_step) * size_step
        minimum = D(host.instruments['okx']['minSz'] if connector_name == 'okx' else host.filters['LOT_SIZE']['minQty'])
        assert qty >= minimum
        record = SimpleNamespace(venue=connector_name, order_type=order_type.name, side=side.value, requested=amount,
                                 amount=qty, created_at=host.now, accepted_at=host.now + LATENCY, order_id=ident,
                                 is_open=True, is_done=False, cancel_at=None, cum_fees_quote=D(0))
        assert trading_pair == PAIR
        if price is not None:
            assert connector_name == 'okx'
            record.price = (price // tick) * tick
            accept_book = before(host.lanes[connector_name], record.accepted_at)
            if side == TradeType.BUY:
                assert record.price < D(str(accept_book[1][0][0]))
            else:
                assert record.price > D(str(accept_book[2][0][0]))
        host.local_orders[ident] = record
        host.lifecycle.append({'event': 'source order', **vars(record)})
        return ident

    @property
    def status(self):
        return self._status

    @property
    def is_closed(self):
        return self.status == RunnableStatus.TERMINATED

    def stop(self):
        self._status = RunnableStatus.TERMINATED
        self.host.lifecycle.append({'event': 'executor terminal', 'at': self.host.now})


class RateOracle:
    @staticmethod
    def get_instance():
        return active_host


class Controller:
    def filter_executors(self, *, executors, filter_func):
        return [entry for entry in executors if filter_func(entry)]


def actual_sources(host, default):
    global active_host
    active_host = host
    attach_methods('trade_fee.py', 'TradeFeeBase', Fee,
                   {'S_DECIMAL_0': D(0), 'split_hb_trading_pair': lambda trading_pair: trading_pair.split('-')},
                   ['fee_amount_in_token'])
    symbols = {'Decimal': D, 'TradeType': TradeType, 'PriceType': SimpleNamespace(MidPrice=0),
               'time': SimpleNamespace(time=lambda: host.now / SECOND), 'ConnectorPair': SimpleNamespace,
               'XEMMExecutorConfig': SimpleNamespace, 'CreateExecutorAction': SimpleNamespace}
    attach_methods('controller.py', 'XEMMMultipleLevels', Controller, symbols, ['determine_executor_actions'])
    controller = Controller()
    controller.market_data_provider = SimpleNamespace(get_price_by_type=lambda name, *_: mid(host.book(name)),
                                                       time=lambda: host.now / SECOND)
    parsed = [[D(value) for value in s.split(',')] for s in default['buy_levels_targets_amount'].split('-')]
    controller.buy_levels_targets_amount = controller.sell_levels_targets_amount = parsed
    budget = mid(host.book('okx')) * D('12') * D('.000100001')
    controller.config = SimpleNamespace(id='offline-5986', maker_connector='okx', taker_connector='binance',
                                         maker_trading_pair=PAIR, taker_trading_pair=PAIR,
                                         total_amount_quote=budget, min_profitability=D(str(default['min_profitability'])),
                                         max_profitability=D(str(default['max_profitability'])),
                                         max_executors_imbalance=default['max_executors_imbalance'])
    controller.executors_info = []
    actions = controller.determine_executor_actions()
    assert len(actions) == 6
    assert {action.executor_config.target_profitability for action in actions} == {D('.003'), D('.006'), D('.009')}
    assert digest('executor.py') == PINS['executor.py']
    symbols.update({'ExecutorBase': ExecutorBase, 'RateOracle': RateOracle, 'OrderType': OrderType,
                    'RunnableStatus': RunnableStatus, 'TrackedOrder': TrackedOrder, 'asyncio': asyncio,
                    'split_hb_trading_pair': lambda trading_pair: trading_pair.split('-'), 'OrderCandidate': SimpleNamespace,
                    'logging': logging, 'CloseType': SimpleNamespace(INSUFFICIENT_BALANCE='insufficient balance')})
    install_nodes([class_ast('executor.py', 'XEMMExecutor')], symbols, 'executor.py')
    return actions, symbols['XEMMExecutor'], budget


def filled(order, price, pct):
    order.is_open = False
    order.is_done = True
    order.average_executed_price = price
    order.executed_amount_base = order.amount
    order.cum_fees_quote = order.amount * price * pct


async def run():
    data = read_json(DATE + '-screen5986.json')
    witness = data['candidates'][0]
    passive, print_witness = witness['maker_order'], witness['through_print']
    tape = {v: books(f'{DATE}-{v}-book.csv.gz') for v in ('okx', 'binance')}
    prints = trades(f'{DATE}-okx-trades.csv.gz')
    quote = next(x for x in prints[1] if x[2] == print_witness[2])
    assert list(quote) == print_witness and quote[3] == 'sell'
    assert D(str(quote[4])) < D(str(passive['limit']))
    host = Host(tape['okx'], tape['binance'], data['launch_first_valid_utc_second']['first_control'])
    actions, executor_class, budget = actual_sources(host, data['published_defaults'])
    config = next(a.executor_config for a in actions if a.executor_config.target_profitability == D(str(passive['target']))
                  and a.executor_config.maker_side.value == passive['side'])
    executor = executor_class(host, config)
    await executor.validate_sufficient_balance()
    assert executor.status == RunnableStatus.RUNNING

    # The full selected executor starts at the session's first data-ready tick.
    for tick in range(host.now, witness['control_at_witness'] + SECOND, SECOND):
        host.now = tick
        await executor.control_task()
        if executor.maker_order and executor.maker_order.order is None:
            order_id = executor.maker_order.order_id
            executor.process_order_created_event(0, host.connectors['okx'], SimpleNamespace(order_id=order_id))
        assert executor.status == RunnableStatus.RUNNING
    maker = executor.maker_order.order
    assert maker.cancel_at is None and maker.created_at == passive['decision']
    assert maker.price == D(str(passive['limit']))
    assert maker.amount == D(str(passive['base_amount'])) and maker.amount <= D(str(quote[5]))
    assert maker.accepted_at < quote[1] <= quote[0]
    assert executor._current_trade_profitability - executor._tx_cost_pct >= config.min_profitability
    host.now = quote[0]
    filled(maker, maker.price, host.rates['okx'][True])
    executor.process_order_completed_event(0, host.connectors['okx'], SimpleNamespace(order_id=maker.order_id))
    assert executor.status == RunnableStatus.SHUTTING_DOWN
    taker = host.local_orders[executor.taker_order.order_id]
    assert taker.order_type == 'MARKET' and taker.side == 'sell'
    assert taker.amount == maker.amount
    execution = read_json('venue_execution5986.json')
    assert taker.accepted_at == execution['earliest_fill_eligible_us']
    host.now = execution['first_matching_event_us']
    assert host.now >= taker.accepted_at
    snapshot = execution['matched_snapshot']
    hedge = D(snapshot['bids[0].price'])
    assert D(snapshot['bids[0].amount']) >= taker.amount
    assert hedge * taker.amount >= D(host.filters['NOTIONAL']['minNotional'])
    taker.event_grid_mapped_fill_us = host.now
    executor.process_order_created_event(0, host.connectors['binance'], SimpleNamespace(order_id=taker.order_id))
    filled(taker, hedge, host.rates['binance'][False])
    host.now = witness['control_at_witness'] + SECOND
    await executor.control_task()
    assert executor.is_closed and maker.is_done and taker.is_done

    gross = taker.amount * taker.average_executed_price - maker.amount * maker.average_executed_price
    cost = maker.cum_fees_quote + taker.cum_fees_quote
    assert gross - cost == executor.get_net_pnl_quote()
    assert cost == executor.get_cum_fees_quote()
    result = {'date': DATE, 'original_callbacks_passed': True, 'base_inventory_before_each': D('.01'),
              'quote_inventory_before_each': D(1000), 'budget_quote': budget,
              'controller_actions': [vars(action.executor_config) for action in actions],
              'history': host.lifecycle, 'maker_order': vars(maker), 'taker_order': vars(taker),
              'maker_trade_witness': quote, 'terminal_status': executor.status.value,
              'terminal_time_us': host.now, 'native_venue_execution': execution,
              'gross_usdt': gross, 'fees_usdt': cost, 'net_usdt': gross - cost,
              'quote_only_net_after_taker_fee': gross - taker.cum_fees_quote,
              'maker_fee_base_btc': maker.amount * host.rates['okx'][True],
              'gross_matched_btc': maker.amount, 'unhedged_base_after_fee_btc': -maker.amount * host.rates['okx'][True],
              'pin_hashes': PINS}
    write_json(sys.argv[1] if len(sys.argv) > 1 else 'verified5986-event-grid.json', result)
    print('Verified', maker.amount, 'BTC, gross', gross, 'fees', cost, 'net', gross - cost)


if __name__ == '__main__':
    asyncio.run(run())
