
"""Run exact OctoBot BTC spot distribution and live producer/consumer bodies offline."""
from argparse import ArgumentParser
from bisect import bisect_right
from collections import Counter, deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal as D
from enum import Enum
from hashlib import file_digest
from io import TextIOWrapper
from pathlib import Path
from types import ModuleType, SimpleNamespace as S
from zipfile import ZipFile
import ast
import asyncio
import collections
import copy
import csv
import dataclasses
import decimal
import gzip
import json
import math
import sys
import typing

US = 1_000_000
DAY = int(datetime(2020,12,1,tzinfo=UTC).timestamp())
START,END = (DAY+10*3600)*US,(DAY+14*3600)*US
STEP = 250_000
FEE = D(".001")
SOURCES = {
    "market_making_trading.py":"083ca9d67096b4108d8853e938ae6a6fbe207060325d43e6dc0156f6fb578073",
    "order_book_distribution.py":"ac5e486c782ad078dddbbccca3acb3daac402f49d21f3669df45644e5cf5c563",
    "decimal_order_adapter.py":"95933b8f76d9845d2b894a2813ac2eacdfba8b14ae13f1f327a327732df9cb7a",
    "MarketMakingTradingMode.json":"c383c31d34447d3d671883254d7598299028c4b11a9ae4a6233c247c99852a43",
    "test_market_making_trading.py":"5ce2b4b7a62a1e9b906697a658fce5bb616261ccbf726fa1536afc533ef88631",
    "prices_updater.py":"0b393cee05d6e2145939b02d7443d0ec61307f515b57903daec5fc6cb836f1e4",
}
TAPES = {
    "feb-BTCUSDT-quotes.csv.gz":"d832a2b75b051dd0e0e99eff820caea48f4c280bb0529026fa73fc3376ad4db8",
    "feb-BTCUSDT-trades.csv.gz":"54dd710fd851ff140ecde35ad6b6b078a2547fa40591c9f2e706be477e0fc55e",
}


class Side(Enum):
    BUY="buy"
    SELL="sell"


class Trace:
    def __init__(self):
        self.failures=[]

    def debug(self,*args):
        pass

    def info(self,*args):
        pass

    def warning(self,*args):
        pass

    def error(self,*args):
        self.failures.append(list(map(str,args)))

    def exception(self,error,*args):
        raise error


class Order:
    def __init__(self, order_type, symbol, quantity, price, trader):
        self.trader=trader
        self.side=Side.BUY if order_type=="buy_limit" else Side.SELL
        self.symbol=symbol
        self.origin_quantity=quantity
        self.origin_price=price
        self.filled_quantity=D(0)
        self.filled_price=price
        self.state="queued"

    def is_open(self):
        return self.state=="open"

    def is_counted_in_available_funds(self):
        return self.is_open()


class Buy(Order):
    pass


class Sell(Order):
    pass


def checked(path, expected):
    with path.open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()==expected,path.name


def AST(path, label, scope):
    tree=ast.parse(path.read_bytes())
    tree.body=[node for node in tree.body if not isinstance(node,(ast.Import,ast.ImportFrom))]
    tree.body=ast.parse("from __future__ import annotations").body+tree.body
    module=ModuleType(label)
    sys.modules[label]=module
    module.__dict__.update(scope)
    exec(compile(ast.fix_missing_locations(tree),path.name,"exec"),module.__dict__)
    return module


def parse_symbol(symbol):
    assert symbol=="BTC/USDT"
    return S(base="BTC",quote="USDT",base_and_quote=lambda:("BTC","USDT"))


class ProducerBase:
    def __init__(self, channel, config, trading_mode, exchange_manager):
        self.trading_mode=trading_mode
        self.exchange_manager=exchange_manager
        self.logger=exchange_manager.venue.trace
        self.subscribed_exchange_ids={1}

    @asynccontextmanager
    async def trading_mode_trigger(self, **_):
        yield

    async def submit_trading_evaluation(self, **kwargs):
        await self.trading_mode.consumer.create_new_orders(
            self.trading_mode.symbol, None, kwargs["state"], data=kwargs["data"]
        )

    async def sent_once_critical_notification(self,*args):
        self.exchange_manager.venue.notifications.append(list(map(str,args)))


class ConsumerBase:
    CREATE_ORDER_DATA_PARAM = "data"


class ModeBase:
    pass


def setup(folder, market):
    for name,sha in SOURCES.items():
        checked(folder/name,sha)
    for name,sha in TAPES.items():
        checked(market/name,sha)
    trace=Trace()
    constants=S(ZERO=D(0),ONE=D(1),ONE_HUNDRED=D(100),CURRENCY_DEFAULT_MAX_PRICE_DIGITS=8)
    col={k:S(value=v) for k,v in {
        "PRECISION":"precision","PRECISION_PRICE":"price","PRECISION_AMOUNT":"amount","LIMITS":"limits",
        "LIMITS_AMOUNT":"amount","LIMITS_COST":"cost","LIMITS_PRICE":"price",
        "LIMITS_AMOUNT_MIN":"min","LIMITS_PRICE_MIN":"min","LIMITS_COST_MIN":"min",
        "LIMITS_AMOUNT_MAX":"max","LIMITS_PRICE_MAX":"max","LIMITS_COST_MAX":"max",
    }.items()}
    enums=S(TradeOrderSide=Side,TraderOrderType=S(BUY_LIMIT="buy_limit",SELL_LIMIT="sell_limit"),
            EvaluatorStates=S(NEUTRAL="neutral"),ExchangeConstantsOrderColumns=S(
                SIDE=S(value="side"),STATUS=S(value="status"),TYPE=S(value="type")),
            TradeOrderType=S(LIMIT=S(value="limit")),OrderStatus=S(FILLED=S(value="filled")),
            ExchangeConstantsMarketPropertyColumns=S(TAKER=S(value="taker")),
            ExchangeConstantsMarketStatusColumns=S(**col))
    common=S(get_logger=lambda *args,**kwargs:trace)
    personal=S(Order=Order,BuyLimitOrder=Buy,SellLimitOrder=Sell,
               is_valid=lambda d,k,zero_valid: d.get(k) is not None and (zero_valid or d[k]!=0),
               check_cost=lambda actual,minimum: D(str(actual))>=minimum,
               get_fees_for_currency=lambda fees,asset: fees[asset] if asset in fees else D(0),
               create_order_instance=lambda trader,order_type,symbol,current_price,quantity,price:
                   (Buy if order_type=="buy_limit" else Sell)(order_type,symbol,quantity,price,trader))
    market_data=AST(folder/"decimal_order_adapter.py","octobot_decimal_fixture",{
        "decimal":decimal,"math":math,"constants":constants,"enums":enums,
        "Ecmsc":enums.ExchangeConstantsMarketStatusColumns,"personal_data":personal,
        "commons_symbols":S(parse_symbol=parse_symbol),"logging":common,
    })
    for name in ("decimal_adapt_price","decimal_adapt_quantity","decimal_adapt_order_quantity_because_fees",
                 "decimal_check_and_adapt_order_details_if_necessary"):
        setattr(personal,name,getattr(market_data,name))
    shared={
        "copy":copy,"asyncio":asyncio,"collections":collections,"dataclasses":dataclasses,
        "decimal":decimal,"typing":typing,"commons_logging":common,
        "trading_constants":constants,"trading_enums":enums,"trading_personal_data":personal,
    }
    distribution=AST(folder/"order_book_distribution.py","octobot_distribution_fixture",shared)
    module=AST(folder/"market_making_trading.py","octobot_making_fixture",dict(
        shared,order_book_distribution=distribution,
        reference_price_import=S(PriceSource=lambda exchange,pair:S(exchange=exchange,pair=pair)),
        trading_modes=S(AbstractTradingMode=ModeBase,AbstractTradingModeConsumer=ConsumerBase,
                        AbstractTradingModeProducer=ProducerBase),
        trading_exchanges=S(get_enabled_exchanges=lambda _:{"binance"}),
        symbol_util=S(parse_symbol=parse_symbol),
        octobot_commons=S(pretty_printer=S(get_min_string_from_number=str)),
        trading_errors=S(UnexpectedExchangeSideOrderStateError=RuntimeError,OrderCancelError=RuntimeError,
                         MissingFunds=ArithmeticError),
        trading_api=S(),
    ))
    test=ast.parse((folder/"test_market_making_trading.py").read_bytes())
    market_spec=ast.literal_eval(next(n.value for n in test.body if isinstance(n,ast.Assign)
                                     and any(isinstance(t,ast.Name) and t.id=="SYMBOL_MARKET" for t in n.targets)))
    imports=(folder/"prices_updater.py").read_text()
    assert "MarkPriceSources.TICKER_CLOSE_PRICE" in imports
    return module,personal,market_spec,trace


def read_tape(path, kind):
    previous=0
    with gzip.open(path,"rt",encoding="ascii",newline="") as fp:
        for row in csv.DictReader(fp):
            assert row["exchange"]=="binance" and row["symbol"]=="BTCUSDT"
            stamp,received=int(row["timestamp"]),int(row["local_timestamp"])
            assert stamp<=received and previous<=received
            previous=received
            if kind=="quotes":
                levels=tuple(D(row[key]) for key in ("bid_price","ask_price","bid_amount","ask_amount"))
                assert D(0)<levels[0]<=levels[1]
                yield received,stamp,levels
            else:
                yield received,stamp,(row["id"],D(row["price"]),D(row["amount"]),Side(row["side"]))


def load_volumes(prior, today):
    rows=[]
    for path in (prior,today):
        with path.with_suffix(".zip.CHECKSUM").open() as fp:
            checked(path,fp.readline().split()[0])
        with ZipFile(path) as archive:
            [member]=archive.namelist()
            with archive.open(member) as file:
                for row in csv.reader(TextIOWrapper(file,encoding="ascii",newline="")):
                    if row[0].isdigit():
                        rows.append(((int(row[6])+1)*1000,D(row[5]),D(row[7])))
    rows = [row for row in rows if row[0] > START - 86400*US]
    assert rows[0][0] == START - 86400*US + 60*US
    assert all(b[0]-a[0]==60*US for a,b in zip(rows,rows[1:]))
    prefix_base,prefix_quote=[D(0)],[D(0)]
    for _,v,q in rows:
        prefix_base.append(prefix_base[-1]+v)
        prefix_quote.append(prefix_quote[-1]+q)
    clocks=[r[0] for r in rows]
    return clocks,prefix_base,prefix_quote


class Venue:
    def __init__(self,module,trace,market,volumes):
        self.module=module
        self.trace=trace
        self.clock=START
        self.orders={}
        self.seq=0
        self.book=None
        self.trade=None
        self.quantities={"BTC":D(10),"USDT":D(1000)}
        self.quotes=read_tape(market/"feb-BTCUSDT-quotes.csv.gz","quotes")
        self.trades=read_tape(market/"feb-BTCUSDT-trades.csv.gz","trades")
        self.next_quote=next(self.quotes,None)
        self.next_trade=next(self.trades,None)
        self.fills=[]
        self.completed=[]
        self.actions=[]
        self.seen=Counter()
        self.notifications=[]
        self.current_reference=None
        self.volume_clock,self.base_volume,self.quote_volume=volumes

    def funds(self,asset):
        reserved=D(0)
        for order in self.orders.values():
            if order.is_open():
                remaining=order.origin_quantity-order.filled_quantity
                if order.side==Side.BUY and asset=="USDT":
                    reserved+=remaining*order.origin_price
                if order.side==Side.SELL and asset=="BTC":
                    reserved+=remaining
        balance=self.quantities[asset]
        assert balance-reserved>=-D(".00000001")
        return S(available=max(D(0),balance-reserved),total=balance)

    def daily_volumes(self):
        stop=bisect_right(self.volume_clock,self.clock)
        start=bisect_right(self.volume_clock,self.clock-86400*US)
        assert stop-start==1440
        return self.base_volume[stop]-self.base_volume[start],self.quote_volume[stop]-self.quote_volume[start]

    def step(self,timestamp):
        bound=1<<64
        while True:
            q=self.next_quote[0] if self.next_quote else bound
            t=self.next_trade[0] if self.next_trade else bound
            later=min(q,t)
            if later>timestamp:
                break
            self.clock=later
            if q<=t:
                self.book=self.next_quote
                self.next_quote=next(self.quotes,None)
                self.seen["quotes"]+=1
            else:
                self.trade=self.next_trade
                if self.clock>=START:
                    self.on_print(self.next_trade)
                self.next_trade=next(self.trades,None)
                self.seen["trades"]+=1
        self.clock=timestamp

    def on_print(self,trade):
        receive,stamp,(identifier,price,available,aggressor)=trade
        compatible=sorted((o for o in self.orders.values() if o.is_open() and o.side!=aggressor),
                          key=lambda o:((-1 if o.side==Side.BUY else 1)*o.origin_price,o.ack))
        for o in compatible:
            if not available:
                break
            if stamp<=o.ack or (o.side==Side.BUY and price>=o.origin_price) or (o.side==Side.SELL and price<=o.origin_price):
                continue
            actual=min(available,o.origin_quantity-o.filled_quantity)
            available-=actual
            self.fill(o,actual,o.origin_price,trade)

    def fill(self,o,amount,price,trade):
        o.filled_quantity+=amount
        assert o.filled_quantity<=o.origin_quantity
        notion=amount*price
        buy=o.side==Side.BUY
        fee=amount*FEE if buy else notion*FEE
        self.quantities["BTC"]+=amount-fee if buy else -amount
        self.quantities["USDT"]+=-notion if buy else notion-fee
        received,stamp,(identifier,print_price,print_qty,taker)=trade
        self.fills.append({"id":o.order_id,"side":o.side.value,"fill_qty":str(amount),"limit":str(price),
                           "fee_paid":str(fee),"fee_asset":"BTC" if buy else "USDT",
                           "print":[identifier,stamp,received,str(print_price),str(print_qty),taker.value],
                           "order_ack_us":o.ack})
        if o.filled_quantity==o.origin_quantity:
            o.state="filled"
            self.completed.append({"status":"filled","type":"limit","side":o.side.value})

    async def create(self,o):
        requested=self.clock
        self.step(self.clock+STEP)
        self.seq+=1
        o.order_id=f"case-{self.seq}"
        o.ack=self.clock
        o.requested=requested
        bid,ask,*_=self.book[2]
        if o.origin_price>=ask if o.side==Side.BUY else o.origin_price<=bid:
            raise AssertionError(f"Marketable limit needs depth proof at {o.ack}: {o.side} {o.origin_price}")
        used="USDT" if o.side==Side.BUY else "BTC"
        required=o.origin_quantity*o.origin_price if used=="USDT" else o.origin_quantity
        assert required<=self.funds(used).available
        o.state="open"
        self.orders[o.order_id]=o
        self.actions.append({"event":"place","id":o.order_id,"side":o.side.value,"price":str(o.origin_price),
                             "size":str(o.origin_quantity),"receipt_us":o.ack,"plan_at_us":requested})
        return o

    async def cancel(self,o):
        self.step(self.clock+STEP)
        if o.is_open():
            o.state="canceled"
            self.actions.append({"event":"cancel","id":o.order_id,"receipt_us":self.clock})

    def set_reference(self):
        assert self.book and self.trade
        book_age=self.clock-self.book[0]
        trade_age=self.clock-self.trade[0]
        if not (0<=book_age<=3*US and 0<=trade_age<=3*US):
            return False
        price=self.trade[2][1]
        changed=price!=self.current_reference
        self.current_reference=price
        return changed


async def replay(args):
    m,personal,symbol_market,trace=setup(args.sources,args.market)
    volumes=load_volumes(args.prior_candles,args.day_candles)
    venue=Venue(m,trace,args.market,volumes)
    em=S(venue=venue,id=1,exchange_name="binance",config={},is_future=False,
         exchange_config=S(traded_symbols=["BTC/USDT"]),trader=S(is_enabled=True,simulate=False))
    em.exchange=S(get_exchange_current_time=lambda:venue.clock/US,
                  get_trade_fee=lambda symbol,kind,quantity,price,liquidity:(
                      {"BTC":quantity*FEE} if kind=="buy_limit" else {"USDT":quantity*price*FEE}))
    em.exchange_personal_data=S(orders_manager=S(get_open_orders=lambda **kw:[
        o for o in venue.orders.values() if o.is_open()]),
        portfolio_manager=S(portfolio=S(get_currency_portfolio=venue.funds)))
    em.exchange_symbols_data=S(get_exchange_symbol_data=lambda *a,**kw:S())
    mode=m.MarketMakingTradingMode()
    mode.symbol="BTC/USDT"
    mode.cryptocurrency="BTC"
    config=json.loads((args.sources/"MarketMakingTradingMode.json").read_bytes())
    mode.get_pair_settings=lambda:[config]
    mode.create_order=venue.create
    mode.cancel_order=venue.cancel
    consumer=m.MarketMakingTradingModeConsumer()
    consumer.trading_mode,consumer.exchange_manager,consumer.logger=mode,em,trace
    mode.consumer=consumer
    em.trading_modes=[mode]
    m.trading_api.get_portfolio_currency=lambda manager,currency:venue.funds(currency)
    m.trading_api.get_daily_base_and_quote_volume=lambda _data,reference:venue.daily_volumes()
    m.trading_api.get_all_exchange_ids_with_same_matrix_id=lambda name,ident:[ident]
    m.trading_api.get_exchange_manager_from_exchange_id=lambda ident:em
    personal.get_potentially_outdated_price=lambda manager,pair:(venue.current_reference,True)

    async def pre_order_data(manager,symbol,timeout):
        assert symbol=="BTC/USDT"
        return (None,None,None,venue.current_reference,symbol_market)

    personal.get_pre_order_data=pre_order_data
    producer=m.MarketMakingTradingModeProducer(None,{},mode,em)
    mode.producers=[producer]
    assert producer.healthy and not mode.is_backtestable()
    venue.step(START)
    assert venue.set_reference()
    assert await producer._ensure_market_making_orders("initial trigger")
    was=venue.clock
    for ts in range(START+US,END,US):
        if ts<venue.clock:
            continue
        venue.step(ts)
        while venue.completed:
            order=venue.completed.pop(0)
            if venue.set_reference() or venue.current_reference:
                await mode._order_notification_callback("binance",1,"BTC",mode.symbol,order,None,True)
        if venue.set_reference():
            await producer._on_reference_price_update()
        assert venue.clock>=was
        was=venue.clock
    live=[o.order_id for o in venue.orders.values() if o.is_open()]
    result={"source_pins":SOURCES,"market_pins":TAPES,"archived_window_utc":[START,END],
            "config":config,"initial_portfolio":{"BTC":"10","USDT":"1000"},
            "orders":venue.actions,"fills":venue.fills,
            "ending_portfolio":{k:str(v) for k,v in venue.quantities.items()},
            "end_open_orders":live,"messages":venue.seen,"notifications":venue.notifications,
            "source_error_messages":trace.failures,"fixture":"One-second Ticker close callback sample and sequential 250 ms adapter receipts."}
    print("Completed",len(venue.actions),"actions",len(venue.fills),"fills","tail",result["ending_portfolio"])
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("sources","market","prior-candles","day-candles","output"):
        p.add_argument("--"+name,type=Path,required=True)
    asyncio.run(replay(p.parse_args()))
