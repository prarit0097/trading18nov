
"""Run PMM V1 source orders with signed print and acknowledgement clocks."""
from argparse import ArgumentParser
from collections import Counter, deque
from decimal import Decimal as D
import asyncio
import csv
import gzip
import heapq
from hashlib import file_digest
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as S
from enum import Enum
import logging

DAY = 1769904000
US = 1_000_000
DELAY = 250_000
FEE = D("0.001")
INPUTS = {
    "BTC": (
        "23f324efe314c6c75c84c2c3ecf82e552783649749b14ee9cd4b24812567779b",
        "e97312e54ff58064dfa8fad5c2899808eedd98d4aea29d701308db2c06d6dcf0",
        "f43a87d0ade7c4bcda1309aa0ae6bdbaf2d73f8e62b2ada9f7e713d3d2870b3f",
    ),
    "ETH": (
        "dae26fc1358bb40064d91573831a9d66a81a73bea19ce93721e34cf874b4f3aa",
        "395efcc692f9a3f3b71bc3c2973369197257eccd7d0c0486c528f575cdec59b0",
        "22ea44554bf577e81df0ebdc41158a12d0a7ff352dfd662d5839c53f3255e084",
    ),
}


class Status(Enum):
    RUNNING = "RUNNING"
    SHUTTING_DOWN = "SHUTTING_DOWN"
    TERMINATED = "TERMINATED"


class Close(Enum):
    POSITION_HOLD = "POSITION_HOLD"
    EARLY_STOP = "EARLY_STOP"
    FAILED = "FAILED"


def load_prior(file):
    spec = importlib.util.spec_from_file_location("pmm64",file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def digest(path):
    with path.open("rb") as fh:
        return file_digest(fh,"sha256").hexdigest()


def quotes(path, asset):
    previous = 0
    with gzip.open(path,"rt",encoding="ascii",newline="") as stream:
        for r in csv.DictReader(stream):
            recv, stamp = int(r["local_timestamp"]), int(r["timestamp"])
            bid, ask = D(r["bid_price"]), D(r["ask_price"])
            assert recv >= previous and stamp <= recv and 0 < bid <= ask
            assert r["exchange"] == "binance" and r["symbol"] == f"{asset}USDT"
            previous = recv
            yield recv, stamp, bid, ask


def native_executor(prior, trees, env):
    class Tracked:
        def __init__(self, order_id):
            self.order_id = order_id
            self.order = None

        @property
        def executed_amount_base(self):
            return self.order.filled if self.order else D(0)

        @property
        def average_executed_price(self):
            return self.order.price

        @property
        def is_open(self):
            return bool(self.order and self.order.state == "resting")

        @property
        def is_filled(self):
            return bool(self.order and self.order.state == "filled")

    class Host:
        _logger = logging.getLogger("pmm5983")

        def __init__(self, strategy, config, connectors, update_interval, max_retries):
            assert connectors == ["binance"] and update_interval == 1 and max_retries == 10
            self._strategy = strategy
            self.connectors = {"binance": S()}
            self._status = Status.RUNNING
            self._held_position_orders = []
            self.close_type = None

        @property
        def status(self):
            return self._status

        def place_order(self, **order):
            return self._strategy.place(self, order)

        def get_in_flight_order(self, connector, order_id):
            assert connector == "binance"
            return self._strategy.orders[order_id]

        def stop(self):
            self._status = Status.TERMINATED
            if self.close_type == Close.POSITION_HOLD:
                total = sum(D(row["filled"]) for row in self._held_position_orders)
                assert total == self.executed_amount_base > 0

        async def _sleep(self, delay):
            assert delay == 5

    class Gateway:
        pass

    env = dict(env, TrackedOrder=Tracked, ExecutorHost=Host, RunnableStatus=Status, CloseType=Close,
               GatewayBase=Gateway, HummingbotLogger=type(logging.getLogger()), StrategyV2Base=S,
               MarketOrderFailureEvent=S, BuyOrderCreatedEvent=S, SellOrderCreatedEvent=S,
               BuyOrderCompletedEvent=S, SellOrderCompletedEvent=S, OrderFilledEvent=S,
               OrderCancelledEvent=S, ConnectorBase=S)
    env["Union"] = prior.typing.Union if hasattr(prior,"typing") else __import__("typing").Union
    import ast
    src = prior.klass(trees["order_executor.py"], "OrderExecutor")
    src.bases = [ast.Name(id="ExecutorHost",ctx=ast.Load())]
    names = {
        "__init__", "logger", "MAX_SHUTDOWN_TICKS", "executed_amount_base", "average_executed_price",
        "control_task", "control_order", "early_stop", "control_shutdown_process", "place_open_order",
        "get_order_type", "get_order_price", "cancel_order", "update_tracked_order_with_order_id",
        "process_order_created_event", "process_order_filled_event", "process_order_completed_event",
        "process_order_canceled_event",
    }
    src.body = [node for node in src.body if (
        getattr(node,"name",None) in names or
        isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id == "MAX_SHUTDOWN_TICKS"
    )]
    prior.bind([ast.fix_missing_locations(src)],"order_executor.py",env)
    return env["OrderExecutor"]


class Order:
    def __init__(self, owner, order, clock, seq):
        self.seq, self.owner = seq, owner
        self.id = f"paper-{seq}"
        self.side = order["side"]
        self.size, self.price = order["amount"], order["price"]
        self.filled = D(0)
        self.state = "queued"
        self.ack = clock + DELAY
        self.cancel_pending = False

    @property
    def is_open(self):
        return self.state == "resting"

    def to_json(self):
        return {"client_order_id":self.id,"filled":str(self.filled),"price":str(self.price)}


class Venue:
    def __init__(self, inputs, asset, provider, prior):
        self.clock = (DAY+1)*US
        self.book, self.seed = None, None
        self.cash_delta = D(0)
        folder = inputs
        self.provider = provider
        self.books = quotes(folder/f"feb-{asset}USDT-quotes.csv.gz",asset)
        self.prints = prior.archive_prints(folder/f"feb-{asset}USDT-trades.csv.gz",asset)
        self.book_next = next(self.books,None)
        self.print_next = next(self.prints,None)
        self.orders, self.resting, self.events = {}, {}, []
        self.seq = 0
        self.counts = Counter()
        self.fills, self.matched = [], []
        self.open_lots = deque()
        self.remaining_base = D(0)
        self.fees = D(0)
        self.prior = prior

    def place(self, owner, order):
        assert order["connector_name"] == "binance"
        assert order["position_action"] == "OPEN"
        assert order["order_type"] == self.prior.OrderType.LIMIT
        self.seq += 1
        record = Order(owner,order,self.clock,self.seq)
        self.orders[record.id] = record
        heapq.heappush(self.events,(record.ack,record.seq,"place",record.id))
        return record.id

    def cancel(self, connector_name, trading_pair, order_id):
        assert connector_name == "binance"
        order = self.orders[order_id]
        if not order.cancel_pending and order.state == "resting":
            order.cancel_pending = True
            heapq.heappush(self.events,(self.clock+DELAY,order.seq,"cancel",order.id))

    def scheduled(self):
        _, _, kind, key = heapq.heappop(self.events)
        o = self.orders[key]
        evt = S(order_id=o.id)
        if kind == "place":
            assert o.state == "queued" and self.book is not None
            bid,ask = self.book[2:]
            assert o.price < ask if o.side.name=="BUY" else o.price > bid, ("marketable",o.id,self.clock)
            reserved = [r for r in self.resting.values() if r.side==o.side]
            quantity = sum((r.size-r.filled for r in reserved),D(0))+o.size
            if o.side.name=="BUY":
                buying_power = self.seed*6+self.cash_delta
                quote_needed = sum(((r.size-r.filled)*r.price for r in reserved),D(0))+o.size*o.price
                assert quote_needed*(1+FEE)<=buying_power
            else:
                assert quantity<=D(4)+self.remaining_base
            o.state = "resting"
            self.resting[o.id] = o
            o.owner.process_order_created_event(None,None,evt)
            self.counts["accepted"] += 1
        elif o.state == "resting":
            o.state = "canceled"
            del self.resting[o.id]
            o.owner.process_order_canceled_event(None,None,evt)
            self.counts["canceled"] += 1

    def print_fill(self, row):
        trade_id,stamp,price,available,side,recv = row
        assert stamp <= recv
        for o in list(self.resting.values()):
            if not available:
                return
            if o.ack >= stamp or o.side == side:
                continue
            if o.side.name=="BUY" and price >= o.price or o.side.name=="SELL" and price <= o.price:
                continue
            amount = min(available,o.size-o.filled)
            assert amount > 0
            available -= amount
            o.filled += amount
            item = {"order":o.id,"side":o.side.name,"price":str(o.price),"size":str(amount),
                    "trade_id":trade_id,"trade_price":str(price),"trade_quantity":str(row[3]),
                    "exchange_us":stamp,"receipt_us":recv,"ack_us":o.ack}
            self.fills.append(item)
            cost = amount*o.price
            self.fees += cost*FEE
            self.cash_delta += (-cost if o.side.name=="BUY" else cost) - cost*FEE
            self.remaining_base += amount if o.side.name=="BUY" else -amount
            self.account_lot(item, amount, o.price)
            evt = S(order_id=o.id)
            o.owner.process_order_filled_event(None,None,evt)
            if o.filled == o.size:
                o.state = "filled"
                del self.resting[o.id]
                o.owner.process_order_completed_event(None,None,evt)
                self.counts["full_orders"] += 1

    def account_lot(self, item, amount, price):
        while amount and self.open_lots and self.open_lots[0][0]["side"] != item["side"]:
            old, left = self.open_lots[0]
            closed = min(left,amount)
            sign = 1 if old["side"]=="BUY" else -1
            old_price = D(old["price"])
            gross = (price-old_price)*closed*sign
            fees = (price+old_price)*closed*FEE
            self.matched.append({"entry_trade":old["trade_id"],"exit_trade":item["trade_id"],
                                 "size":str(closed),"gross":str(gross),"fees":str(fees),"net":str(gross-fees)})
            amount -= closed
            if left == closed:
                self.open_lots.popleft()
            else:
                self.open_lots[0] = (old,left-closed)
        if amount:
            self.open_lots.append((item,amount))

    def advance(self, until):
        infinity = 1 << 63
        while True:
            books = self.book_next[0] if self.book_next else infinity
            prints = self.print_next[-1] if self.print_next else infinity
            acks = self.events[0][0] if self.events else infinity
            when = min(books,prints,acks)
            if when > until:
                break
            self.clock = when
            if when == books:
                self.book = self.book_next
                self.book_next = next(self.books,None)
                self.counts["quotes"] += 1
            elif when == prints:
                self.counts["prints"] += 1
                self.print_fill(self.print_next)
                self.print_next = next(self.prints,None)
            else:
                self.scheduled()
        self.clock = until


async def replay(prior, pins, market, asset):
    for kind, pin in zip(("quotes","trades","official"),INPUTS[asset],strict=True):
        path = market/f"feb-{asset}USDT-{kind}.csv.gz" if kind!="official" else market/f"{asset}USDT-trades-2026-02-01.zip"
        assert digest(path) == pin
    env, trees = prior.runtime(pins)
    executor_class = native_executor(prior,trees,env)
    provider = prior.make_market(env,asset,None,DAY+1)
    ctrl = env["PMMV1"](prior.explicit_config(env,asset),provider,asyncio.Queue())
    venue = Venue(market,asset,provider,prior)
    active, states, cooldowns, next_control = {}, {}, [], {}
    initial = None
    for tick in range(DAY+1,DAY+86400):
        venue.advance(tick*US)
        if venue.book is None:
            venue.counts["initial_no_quote_seconds"] += 1
            continue
        venue.counts["maximum_reference_age_us"] = max(venue.counts["maximum_reference_age_us"], tick*US-venue.book[0])
        _, _, bid, ask = venue.book
        provider.mid = (bid+ask)/2
        provider._time = tick
        if initial is None:
            initial = venue.seed = provider.mid
        cash, inventory = initial*6+venue.cash_delta, D(4)+venue.remaining_base
        assert cash>0 and inventory>0
        provider.get_balance = lambda exchange, name: inventory if name==asset else cash
        for key, e in list(active.items()):
            if e.status == Status.TERMINATED:
                if e.close_type==Close.POSITION_HOLD:
                    states[e.config.level_id] = S(id=key,is_active=False,is_trading=False,
                        close_type=prior.CloseType.POSITION_HOLD,
                        custom_info={"level_id":e.config.level_id},timestamp=e.config.timestamp,config=e.config)
                del active[key]
                del next_control[key]
        ctrl.executors_info = list(states.values()) + [
            S(id=key,is_active=e.status==Status.RUNNING,is_trading=bool(e.executed_amount_base),close_type=None,
              custom_info={"level_id":e.config.level_id},timestamp=e.config.timestamp,config=e.config)
            for key,e in active.items()
        ]
        ctrl.executors_update_event.set()
        actions = await prior.author_actions(ctrl)
        for action in actions:
            if isinstance(action,prior.CreateExecutorAction):
                c = action.executor_config
                c.id = f"{c.level_id}-{tick}"
                c.slippage_pct = D("0.05")
                c.position_action = "OPEN"
                assert c.amount == 1 and c.price > 0
                active[c.id] = executor_class(venue,c)
                next_control[c.id] = tick+1
                if c.level_id in ctrl._level_next_create_timestamps:
                    minimum = ctrl._level_next_create_timestamps[c.level_id]
                    assert tick >= minimum
                    cooldowns.append([c.level_id,tick,minimum])
            else:
                active[action.executor_id].early_stop(action.keep_position)
        for key,e in active.items():
            if tick >= next_control[key] and e.status!=Status.TERMINATED:
                before = e.status
                await e.control_task()
                next_control[key] = tick+(6 if before==Status.SHUTTING_DOWN else 1)
    return {"asset":asset, "counters":venue.counts,"fills":venue.fills,"matched_fifo_lots":venue.matched,
            "inventory_delta":str(venue.remaining_base),"all_fees_quote":str(venue.fees),"cooldown_requotes":cooldowns,
            "open_order_count":len(venue.resting), "maker_rate":str(FEE),"initial_mid":str(initial),"cash_delta":str(venue.cash_delta)}


async def main(args):
    prior = load_prior(args.prior)
    result = await replay(prior,args.pins,args.market,args.asset)
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    print(args.asset,"fill events",len(result["fills"]),"matched lots",len(result["matched_fifo_lots"]),
          "inventory delta",result["inventory_delta"],flush=True)


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("prior","pins","market","output"):
        parser.add_argument(f"--{name}",required=True,type=Path)
    parser.add_argument("--asset",required=True,choices=tuple(INPUTS))
    asyncio.run(main(parser.parse_args()))
