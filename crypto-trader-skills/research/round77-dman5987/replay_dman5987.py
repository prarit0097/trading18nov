"""Replay the pinned D-Man Maker controller and DCA executor on archived ETH."""
import argparse
import ast
import asyncio
from bisect import bisect_right
import csv
from decimal import Decimal as D
from hashlib import sha256
import heapq
import importlib.util
import json
import logging
from pathlib import Path
from types import SimpleNamespace as S

from stage_dman5987 import START, END, SECOND


PAIR = "ETH-USDT"
CONNECTOR = "binance_perpetual"
CAPITAL = D(5000)
GROSS_BUDGET = D(2000)
MAKER = D(".0002")
TAKER = D(".0005")


def module(name, path):
    loader=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(loader)
    loader.loader.exec_module(m)
    return m


async def simulation_sleep(seconds):
    assert seconds==5.0


def native(args):
    previous=module("dman76",args.diagnostic)
    env=previous.official_env(S(base=args.host,prior=args.original_host,folder=args.sources))
    original=env["ShadowTracked"]
    runner=env["Status"]

    class Tracked(original):
        @property
        def average_executed_price(self):
            return self.order.execution_price if self.is_filled else D(0)

    async def poll_order_status(orders, error_handler):
        # The event tape updates these same order objects through venue.go().
        assert all(order.state in ("scheduled", "market_wait", "filled", "failed", "canceled")
                   for order in orders)

    def handle_status_error(*args):
        raise AssertionError("Unexpected status error in the offline order adapter")

    class ExecutorHost:
        def __init__(self, strategy, config, connectors, update_interval, max_retries):
            assert connectors==[CONNECTOR] and update_interval==1.0 and max_retries==15
            self._strategy=strategy
            self.config=config
            self.connectors = {CONNECTOR: S(
                trading_rules={PAIR: strategy.rules},
                _update_orders_with_error_handler=poll_order_status,
                _handle_update_error_for_active_order=handle_status_error,
            )}
            self._status=runner.RUNNING
            self._current_retries=0
            self._max_retries=max_retries
            self.close_type=None
            self.close_timestamp=None
            self._held_position_orders=[]

        def logger(self):
            return logging.getLogger("dman5987")

        def stop(self):
            self._status=runner.TERMINATED

        @property
        def status(self):
            return self._status

        @property
        def net_pnl_quote(self):
            return self.get_net_pnl_quote()

        @property
        def net_pnl_pct(self):
            return self.get_net_pnl_pct()

        @property
        def cum_fees_quote(self):
            return self.get_cum_fees_quote()

        def get_price(self,connector_name,trading_pair,price_type=None):
            return self._strategy.get_price_by_type(connector_name,trading_pair,price_type or env["PriceType"].MidPrice)

        def get_trading_rules(self,connector_name,trading_pair):
            assert (connector_name,trading_pair)==(CONNECTOR,PAIR)
            return self._strategy.rules

        def is_perpetual_connector(self,connector_name):
            assert connector_name==CONNECTOR
            return True

        def adjust_order_candidates(self,connector,candidates):
            assert connector==CONNECTOR
            planned=sum(c.amount*c.price/c.leverage for c in candidates)
            assert planned<D(30) and all(c.leverage==20 for c in candidates)
            return candidates

        def place_order(self,**order):
            return self._strategy.place(self,order)

        def get_in_flight_order(self,connector,order_id):
            assert connector==CONNECTOR
            return self._strategy.orders[order_id]

    env.update({"TrackedOrder":Tracked,"ExecutorHost":ExecutorHost,"asyncio":S(sleep=simulation_sleep)})
    raw=(args.sources/"dca_executor.py").read_bytes()
    assert sha256(raw).hexdigest()=="62c41c054e4bdb6519015c3667e54064d7e8bb4526d70e865f9947ebb9f0d29e"
    base=module("grid76",args.host)
    base.Status=runner
    cls=base.item(ast.parse(raw).body,"DCAExecutor")
    keep=[n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name not in ("logger","on_start")]
    base.bind([base.host_class("ReplayDCA","ExecutorHost",keep)],"dca_executor.py",env)
    return base,env


def read_tape(file):
    with file.open(encoding="utf8",newline="") as rows:
        for r in csv.DictReader(rows):
            yield int(r.pop("local_timestamp")),int(r.pop("timestamp")),r


class InsufficientFirstLevelDepth(Exception):
    def __init__(self, witness):
        self.witness = witness


def load_window(root):
    manifest=json.loads((root/"window-manifest.json").read_bytes())
    tape={}
    for kind,x in manifest.items():
        file=root/f"{kind}.csv"
        assert sha256(file.read_bytes()).hexdigest()==x["window_sha256"]
        tape[kind]=file if kind=="trades" else list(read_tape(file))
        if kind!="trades":
            assert len(tape[kind])==x["selected"]
    return manifest,tape


def filters(path):
    raw=path.read_bytes()
    assert sha256(raw).hexdigest()=="eb5f3908625ff68bc938190e627eecef60dd7f6f07ae31b9550db62a10c94eb1"
    item=next(r for r in json.loads(raw)["symbols"] if r["symbol"]=="ETHUSDT")
    rules={r["filterType"]:r for r in item["filters"]}
    return S(min_order_size=D(rules["LOT_SIZE"]["minQty"]),
             min_notional_size=D(rules["MIN_NOTIONAL"]["notional"]),
             step=D(rules["LOT_SIZE"]["stepSize"]),tick=D(rules["PRICE_FILTER"]["tickSize"]))


class Venue:
    def __init__(self, base, rules, tape, delay):
        self.order_class=base.TapeOrder
        self.rules=rules
        self.tape=tape
        self.quote_clock=[r[0] for r in tape["quotes"]]
        self.depth_clock=[r[0] for r in tape["book_snapshot_5"]]
        self.mark_clock=[r[0] for r in tape["derivative_ticker"]]
        self.delay=delay
        self.clock=START*SECOND
        self.mark_index=-1
        self.current_mark=None
        self.prints=read_tape(tape["trades"])
        self.next_print=next(self.prints,None)
        self.depth_consumed={}
        self.orders={}
        self.resting={}
        self.events=[]
        self.cum_fees=D(0)
        self.cash_pnl=D(0)
        self.closed=[]
        self.peak=CAPITAL
        self.mark_dd=D(0)
        self.max_reserved_margin=D(0)
        self.min_surplus=CAPITAL
        self.history=[]

    @property
    def current_timestamp(self):
        return self.clock/SECOND

    def time(self):
        return self.current_timestamp

    def initialize_rate_sources(self,pairs):
        assert [(p.connector_name,p.trading_pair) for p in pairs]==[(CONNECTOR,PAIR)]

    def quote(self,t):
        i=bisect_right(self.quote_clock,t)-1
        assert i>=0
        local,exchange,row=self.tape["quotes"][i]
        assert 0<=t-local<=2*SECOND and exchange<=local
        return local,exchange,row

    def get_price_by_type(self,connector,pair,price_type):
        assert (connector,pair)==(CONNECTOR,PAIR)
        _,_,row=self.quote(self.clock)
        bid,ask=D(row["bid_price"]),D(row["ask_price"])
        return {"MidPrice":(bid+ask)/2,"BestAsk":ask,"BestBid":bid}[price_type.name]

    def place(self,executor,order):
        assert order["connector_name"]==CONNECTOR and order["trading_pair"]==PAIR
        n=len(self.orders)+1
        q=order["amount"]//self.rules.step*self.rules.step
        limit=order["price"]
        if order["order_type"].name=="LIMIT":
            limit=limit//self.rules.tick*self.rules.tick
        r=self.order_class(n,order,limit,q,self.clock)
        r.executor=executor
        r.is_open=True
        r.is_done=False
        r.cancel_pending=False
        self.orders[r.id]=r
        heapq.heappush(self.events,(self.clock+self.delay,n,"placement",r.id))
        return r.id

    def cancel(self,connector_name,trading_pair,order_id):
        assert (connector_name,trading_pair)==(CONNECTOR,PAIR)
        r=self.orders[order_id]
        if r.is_open and not r.cancel_pending:
            r.cancel_pending=True
            heapq.heappush(self.events,(self.clock+self.delay,r.seq,"cancel",r.id))

    def change_state(self,r,state):
        r.state=state
        r.is_open=state in ("scheduled","resting","market_wait")
        r.is_done=not r.is_open
        if state!="resting":
            self.resting.pop(r.id,None)

    def placement(self,r):
        assert r.state=="scheduled"
        r.active_at=self.clock
        r.executor.process_order_created_event(None,None,S(order_id=r.id))
        _,_,q=self.quote(self.clock)
        side="ask" if r.side=="BUY" else "bid"
        reference=D(q[f"{side}_price"])
        price=r.price if r.order_type=="LIMIT" else reference
        if r.amount<self.rules.min_order_size or (r.action=="OPEN" and r.amount*price<self.rules.min_notional_size):
            self.change_state(r,"failed")
            r.executor.process_order_failed_event(None,None,S(order_id=r.id))
            return
        crossing=r.order_type=="MARKET" or (r.side=="BUY" and price>=reference) or (r.side=="SELL" and price<=reference)
        if crossing:
            # A market order settles in this model on the first delivered depth
            # event at or after eligible arrival, with a 250ms witness-age cap.
            i=bisect_right(self.depth_clock,self.clock-1)
            receipt,exchange,row=self.tape["book_snapshot_5"][i]
            assert self.clock<=receipt<=self.clock+250_000
            assert exchange<=receipt and receipt-exchange<=250_000
            self.change_state(r,"market_wait")
            heapq.heappush(self.events,(receipt,r.seq,"cross",r.id))
        else:
            assert r.action=="OPEN" and r.order_type=="LIMIT"
            self.change_state(r,"resting")
            self.resting[r.id]=r

    def cross(self,r):
        assert r.state=="market_wait"
        i=bisect_right(self.depth_clock,self.clock)-1
        receipt,exchange,book=self.tape["book_snapshot_5"][i]
        assert receipt==self.clock
        side="asks" if r.side=="BUY" else "bids"
        price=D(book[f"{side}[0].price"])
        key=(receipt,side)
        available=D(book[f"{side}[0].amount"])-self.depth_consumed.get(key,D(0))
        if r.order_type=="LIMIT":
            must_rest=price>r.price if r.side=="BUY" else price<r.price
            if must_rest:
                self.change_state(r,"resting")
                self.resting[r.id]=r
                return
        if available < r.amount:
            raise InsufficientFirstLevelDepth({
                "order_side": r.side, "order_action": r.action, "order_amount_eth": str(r.amount),
                "first_level_available_eth": str(available), "first_level_price": str(price),
                "book_exchange_us": exchange, "book_receipt_us": receipt,
                "source_level": r.executor.config.level_id,
                "maker_fills_before_depth_failure": [
                    {"side": order.side, "action": order.action, "amount_eth": str(order.amount),
                     "witness": order.fill_evidence}
                    for order in self.orders.values()
                    if order.state == "filled" and order.fill_evidence["type"] != "event_grid_cross"
                ],
            })
        self.depth_consumed[key]=self.depth_consumed.get(key,D(0))+r.amount
        self.fill(r,price,TAKER,{"type":"event_grid_cross","exchange_us":exchange,
                                  "receipt_us":receipt,"displayed_amount":str(available)})

    def fill(self,r,price,fee,witness):
        r.execution_price=price
        r.fee_quote=r.amount*price*fee
        self.cum_fees+=r.fee_quote
        if r.action=="CLOSE":
            remainder=r.executor.open_filled_amount-r.executor.close_filled_amount
            assert remainder>=r.amount
            sign=1 if r.executor.config.side.name=="BUY" else -1
            self.cash_pnl+=(price-r.executor.current_position_average_price)*r.amount*sign
        r.filled_at=self.clock
        r.fill_evidence=witness
        self.change_state(r,"filled")
        r.completely_filled_event.set()
        r.executor.process_order_filled_event(None,None,S(order_id=r.id,amount=r.amount))

    def print_trade(self,observation):
        _,ex,trade=observation
        price,available=D(trade["price"]),D(trade["amount"])
        native_side="BUY" if trade["side"]=="sell" else "SELL"
        book=sorted((r for r in self.resting.values() if r.side==native_side),
                     key=lambda r:(-r.price if native_side=="BUY" else r.price,r.seq))
        for r in book:
            passes=price<r.price if native_side=="BUY" else price>r.price
            if not passes or r.active_at>=ex:
                continue
            if available<r.amount:
                break
            self.fill(r,r.price,MAKER,{"type":"strict_signed_print","exchange_us":ex,"receipt_us":self.clock,
                                       **trade,"allocated_from":str(available)})
            available-=r.amount

    def go(self,until):
        while True:
            next_print=self.next_print[0] if self.next_print is not None else 10**30
            next_job=self.events[0][0] if self.events else 10**30
            self.clock=min(next_print,next_job)
            if self.clock>until:
                break
            if next_job<=next_print:
                _,_,op,oid=heapq.heappop(self.events)
                r=self.orders[oid]
                if op=="placement":
                    self.placement(r)
                elif op=="cancel" and r.is_open:
                    self.change_state(r,"cancelled")
                elif op=="cross" and r.is_open:
                    self.cross(r)
            else:
                self.print_trade(self.next_print)
                self.next_print=next(self.prints,None)
        self.clock=until

    def risk(self,executors):
        while self.mark_index+1<len(self.mark_clock) and self.mark_clock[self.mark_index+1]<=self.clock:
            self.mark_index+=1
            _,_,row=self.tape["derivative_ticker"][self.mark_index]
            if row["mark_price"]:
                self.current_mark=D(row["mark_price"])
        assert self.current_mark is not None
        mark=self.current_mark
        exposure=D(0)
        unrealized=D(0)
        for e in executors:
            residual=e.open_filled_amount-e.close_filled_amount
            assert residual>=0
            if residual:
                exposure+=residual*mark
                sign=1 if e.config.side.name=="BUY" else -1
                unrealized+=sign*residual*(mark-e.current_position_average_price)
        reserved=exposure/20+sum((r.amount*r.price/20 for r in self.resting.values()),D(0))
        equity=CAPITAL+self.cash_pnl+unrealized-self.cum_fees
        self.peak=max(self.peak,equity)
        self.mark_dd=max(self.mark_dd,self.peak-equity)
        self.max_reserved_margin=max(self.max_reserved_margin,reserved)
        self.min_surplus=min(self.min_surplus,equity-reserved)
        assert self.min_surplus>D(4000)


def record_closed(e, venue):
    fills=[r for r in venue.orders.values() if r.executor is e and r.state=="filled"]
    opens=[r for r in fills if r.action=="OPEN"]
    closes=[r for r in fills if r.action=="CLOSE"]
    q0=sum((r.amount for r in opens),D(0))
    q1=sum((r.amount for r in closes),D(0))
    assert q0==q1>0
    gross=(sum((r.amount*r.execution_price for r in closes),D(0))-
           sum((r.amount*r.execution_price for r in opens),D(0)))*(1 if e.config.side.name=="BUY" else -1)
    fee=sum((r.fee_quote for r in fills),D(0))
    assert abs(e.trade_pnl_quote-gross)<D("1e-20")
    assert e.get_cum_fees_quote()==fee
    return {"level":e.config.level_id,"side":e.config.side.name,"begin_s":e.config.timestamp,"end_s":e.close_timestamp,
            "close_type":e.close_type.name,"base_qty":str(q0),"gross":str(gross),"fees":str(fee),"net":str(gross-fee),
            "fills":[{"action":r.action,"side":r.side,"order_id":r.id,"price":str(r.execution_price),
                       "amount":str(r.amount),"fee":str(r.fee_quote),"filled_us":r.filled_at,
                       "eligible_from_us":r.active_at,"receipt":r.fill_evidence} for r in fills]}


async def replay(base, env, rules, tape, delay):
    venue=Venue(base,rules,tape,delay)
    C=env["DManMakerV2Config"]
    defaults=C(id="offline")
    submitted={name:getattr(defaults,name) for name in ("dca_amounts","dca_spreads","buy_spreads","sell_spreads","position_mode")}
    cfg=C(id="offline",trading_pair=PAIR,total_amount_quote=GROSS_BUDGET,buy_amounts_pct=None,sell_amounts_pct=None,**submitted)
    controller=env["DManMakerV2"](cfg,market_data_provider=venue)
    active,terminal,scheduled,refresh={},[],{},0
    source_level_max=0
    launch_mid=venue.get_price_by_type(CONNECTOR,PAIR,env["PriceType"].MidPrice)
    for tick in range(START,END):
        venue.go(tick*SECOND)
        controller.executors_info=terminal+[
            S(id=e.config.id,config=e.config,is_active=True,is_trading=e.open_filled_amount>0,
              timestamp=e.config.timestamp,custom_info={"level_id":e.config.level_id}) for e in active.values()
        ]
        await controller.update_processed_data()
        actions=controller.determine_executor_actions() if tick<END-10 else []
        for e in actions:
            if hasattr(e,"executor_id"):
                dying=active[e.executor_id]
                if dying.status==base.Status.RUNNING:
                    assert not dying.open_filled_amount
                    dying.early_stop()
                    refresh+=1
            else:
                c=e.executor_config
                c.id=f"{c.level_id}-{tick}"
                instance=env["ReplayDCA"](venue,c)
                assert instance.status==base.Status.RUNNING
                await instance.validate_sufficient_balance()
                assert instance.status==base.Status.RUNNING
                active[c.id]=instance
                scheduled[c.id]=tick+1
        source_level_max=max(source_level_max,len(active))

        for key,e in list(active.items()):
            if tick<scheduled[key]:
                continue
            previous=e.status
            await e.control_task()
            if e.status==base.Status.TERMINATED:
                if e.open_filled_amount:
                    venue.closed.append(record_closed(e,venue))
                terminal.append(S(is_active=False,is_trading=False,
                                  close_type=e.close_type,close_timestamp=e.close_timestamp,
                                  custom_info={"level_id":e.config.level_id}))
                del active[key]
            else:
                scheduled[key]=tick+(6 if previous==base.Status.SHUTTING_DOWN else 1)
        venue.risk(list(active.values()))
    exposure=[]
    for e in active.values():
        q=e.open_filled_amount-e.close_filled_amount
        if q:
            exposure.append({"level":e.config.level_id,"side":e.config.side.name,"base":str(q),
                             "mean_entry":str(e.current_position_average_price),"paid_fees":str(e.get_cum_fees_quote())})
    assert not any(START*SECOND<int(row["funding_timestamp"])<END*SECOND
                   for _,_,row in tape["derivative_ticker"] if row["funding_timestamp"])
    return {"fixed_delay_us":delay,"launch_mid":str(launch_mid),"closed":venue.closed,
            "unsettled_exposure":exposure,"active_or_working_order_count":len(venue.resting),
            "source_max_active_executor_count":source_level_max,"exact_unfilled_refresh_calls":refresh,
            "modeled_orders":len(venue.orders),"reserved_margin_peak_usdt":str(venue.max_reserved_margin),
            "min_modeled_cash_after_initial_margin_usdt":str(venue.min_surplus),
            "mark_drawdown_usdt":str(venue.mark_dd),
            "start_usdt":str(CAPITAL),"quote_budget_usdt":str(GROSS_BUDGET)}


def main(args):
    base,env=native(args)
    manifest,tape=load_window(args.window)
    venue_rules=filters(args.metadata)
    evidence={"market_input":manifest,"results":[]}
    for delay in (250_000,1_000_000):
        try:
            run = asyncio.run(replay(base, env, venue_rules, tape, delay))
        except InsufficientFirstLevelDepth as error:
            run = {"fixed_delay_us": delay, "scope": "insufficient first-level depth",
                   "witness": error.witness}
        print("replay", delay, run.get("scope", "completed"), len(run.get("closed", [])), flush=True)
        evidence["results"].append(run)
    args.output.write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("diagnostic","host","original_host","sources","window","metadata","output"):
        p.add_argument(f"--{name.replace('_','-')}",required=True,type=Path)
    main(p.parse_args())
