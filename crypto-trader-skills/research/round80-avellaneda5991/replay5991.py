import ast
import asyncio
import csv
import gzip
import json
import math
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from enum import Enum
from pathlib import Path
from types import SimpleNamespace as NS
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
OLDER = ROOT.parent.parent / 'round67' / 'avellaneda5991'
SPOT = ROOT.parent.parent / 'round66' / 'pmm5996'
sys.dont_write_bytecode = True
sys.path.insert(0,str(OLDER))
import verify_avellaneda5991 as source


DAY, US = source.DAY_WITNESS, source.US
START, END = DAY+15*3600, DAY+16*3600
NATIVE_CLEANUP_END = END+61
POST_ACK = 250_000
SIZE = D('0.1000')
FEE_RATE = D('0.00075')
STARTING_BNB = D('1')


def read_tape(path, symbol):
    with gzip.open(path,'rt',newline='',encoding='ascii') as stream:
        for row in csv.DictReader(stream):
            assert row['symbol']==symbol and row['exchange']=='binance'
            arrival, event = int(row['local_timestamp']), int(row['timestamp'])
            assert event<=arrival
            yield arrival,event,row


def warm_inputs():
    tapes=[(OLDER/'ETHBTC-quotes-2021-11-01.csv.gz','ETHBTC','top'),
           (OLDER/'ETHBTC-trades-2021-11-01.csv.gz','ETHBTC','print'),
           (ROOT/'ETHBTC-book5-2021-11-01.csv.gz','ETHBTC','depth')]
    for path,symbol,key in tapes:
        if path.parent==OLDER:
            source.verified(path,source.INPUTS[path.name][1])
        before=None
        for stamp,ex,row in read_tape(path,symbol):
            if stamp < (START-603)*US:
                before=(stamp,ex,row)
                continue
            if before:
                yield before[0],key,before[1],before[2]
                before=None
            if stamp>NATIVE_CLEANUP_END*US:
                break
            yield stamp,key,ex,row


def bnb_archive():
    fname='BNBBTC-trades-2021-11-01.zip'
    target=ROOT/fname
    sha=(ROOT/(fname+'.CHECKSUM')).read_text().split()[0]
    source.verified(target,sha)
    with ZipFile(target) as file,file.open(file.namelist()[0]) as raw:
        for row in csv.reader(line.decode('ascii') for line in raw):
            ident,px,qty,quote,t,*_=row
            yield int(t)*1000,int(ident),D(px),D(qty)


class EmptyHangingTracker:
    def process_tick(self):
        pass

    def update_strategy_orders_with_equivalent_orders(self):
        pass

    def candidate_hanging_orders_from_pairs(self):
        return []

    def is_potential_hanging_order(self,_):
        return False

    is_order_id_in_hanging_orders=is_order_id_in_completed_hanging_orders=is_potential_hanging_order


class StrategyClock:
    @staticmethod
    def c_tick(bot,t):
        bot._current_timestamp=t


class Market(source.BookMarket):
    ready=True

    def __init__(self,rules):
        super().__init__(rules)
        self.top=self.depth=None
        self.now=0
        self.depth_queries=Counter()

    def use_top(self, receive, exchange, row):
        self.bid,self.ask=D(row['bid_price']),D(row['ask_price'])
        self.top={'received':receive,'exchange':exchange,'bid':self.bid,'ask':self.ask,
                  'bid_qty':D(row['bid_amount']),'ask_qty':D(row['ask_amount'])}

    def get_price_for_volume(self,_pair,is_buy,quantity):
        self.depth_queries['count']+=1
        side='ask' if is_buy else 'bid'
        if quantity==0 or self.top[side+'_qty']>=quantity:
            return NS(result_price=self.top[side])
        self.depth_queries['beyond_best']+=1
        seen,row=self.depth
        assert self.now-3*US<=seen<=self.now
        native='asks' if is_buy else 'bids'
        assert D(row[f'{native}[0].price'])==self.top[side]
        left=quantity
        left-=self.top[side+'_qty']
        for depth in range(1,5):
            market_size=D(row[f'{native}[{depth}].amount'])
            left-=market_size
            if left<=0:
                return NS(result_price=D(row[f'{native}[{depth}].price']))
        raise ValueError('Public top five levels do not cover the native optimization quantity')

    def c_get_fee(self,*_):
        return NS(percent=FEE_RATE)

    def c_get_available_balance(self,asset):
        want_buy=asset=='BTC'
        reserved=sum((order.left*(order.price if want_buy else 1) for order in self.strategy.active_orders
                      if order.is_buy==want_buy),D(0))
        return self.balance[asset]-reserved


class Strategy(source.Projection):
    OPTION_LOG_STATUS_REPORT=OPTION_LOG_MAKER_ORDER_FILLED=OPTION_LOG_CREATE_ORDER=0
    _logging_options=0
    _status_report_interval=900
    order_refresh_time=60
    filled_order_delay=60
    order_refresh_tolerance=D(0)
    _hanging_orders_enabled=False

    def __init__(self,env,market,cfg,defaults,levels,state):
        super().__init__(env,market,cfg,defaults,levels,state)
        self.market_info=self._market_info
        self._sb_markets=[market]
        self._current_timestamp=self._last_timestamp=0
        self._create_timestamp=self._cancel_timestamp=0
        self._all_markets_ready=False
        self._filled_buys_balance=self._filled_sells_balance=0
        self._ticks_to_be_ready=200
        self._last_own_trade_price=D('NaN')
        self.hanging_orders_tracker=self._hanging_orders_tracker=EmptyHangingTracker()
        self._limit_order_type=market.get_maker_order_type()
        self._sb_order_tracker=NS(in_flight_cancels={},get_limit_orders=lambda:{self.market_info:{o.client_order_id:o for o in self.active_orders}},
                                  c_get_limit_order=lambda _market,ident:next((o for o in self.active_orders if o.client_order_id==ident),None),
                                  c_get_shadow_market_pair_from_order_id=lambda ident:self.market_info,
                                  c_get_shadow_limit_order=lambda ident:next((o for o in self.active_orders if o.client_order_id==ident),None))
        self._order_seq=0

    @property
    def active_non_hanging_orders(self):
        return self.active_orders

    def update_from_config_map(self):
        # Fixed source configuration for this replay. No hot changes are supplied.
        assert self.order_levels==0 and self._config_map.min_spread==self.eta==0

    def log_with_clock(self,*args):
        pass

    def notify_hb_app_with_timestamp(self,*args):
        pass

    def c_buy_with_specific_market(self,market,quantity,**request):
        return self.broker.submit(market,quantity,True,request)

    def c_sell_with_specific_market(self,market,quantity,**request):
        return self.broker.submit(market,quantity,False,request)

    def c_cancel_order(self,market,order_id):
        self.broker.cancel(order_id)


def bind_runtime():
    env,raw=source.source_runtime(OLDER)
    enacted, cfg, defaults, _=source.publisher_fixture(raw,env)
    cfg.update(min_spread=D(0),order_amount_shape_factor=D(0),order_amount=SIZE)
    levels={'order_levels':0,'level_distances':0}
    assert all(D(value)==0 for value in (cfg['min_spread'],cfg['order_amount_shape_factor']))
    timeout=raw['avellaneda_market_making_config_map_pydantic.py'].decode()
    assert all(item in timeout for item in ('SingleOrderLevelModel.model_construct()','default=IgnoreHangingOrdersModel()',
                                            'default=Decimal("0")','ge=0'))
    spotmeta=json.loads((SPOT/source_spot_report()).read_bytes())['source_files']
    env.update({'StrategyBase':StrategyClock,'NaN':math.nan,'Enum':Enum,'order_age':lambda order,now:now-order.born})
    commons=source.verified(SPOT/'trade_common.py',spotmeta['trade_common.py']['sha256'])
    tree=ast.parse(commons)
    source.bind([source.item(tree.body,x) for x in ('OrderType','TradeType')],'trade_common.py',env)
    env['CONSTANTS']=NS(SIDE_BUY='BUY',SIDE_SELL='SELL',ORDER_PATH_URL='/api/v3/order',TIME_IN_FORCE_GTC='GTC')
    exchange=source.verified(SPOT/'exchange_base.pyx',spotmeta['exchange_base.pyx']['sha256']).decode()
    node=ast.parse(source.cython_method(exchange,'get_maker_order_type','')).body
    source.bind(node,'exchange_base.pyx',env)
    Market.get_maker_order_type=env['get_maker_order_type']
    Market.supported_order_types=lambda self:[env['OrderType'][k] for k in ('LIMIT','LIMIT_MAKER','MARKET')]
    binance=source.verified(SPOT/'binance_exchange.py',spotmeta['binance_exchange.py']['sha256'])
    spot=source.item(ast.parse(binance).body,'BinanceExchange')
    source.bind([source.item(spot.body,k) for k in ('_place_order','binance_order_type')],'binance_exchange.py',env)
    env['BinanceExchange']=NS(binance_order_type=env['binance_order_type'].__func__)
    trading_intensity=raw['trading_intensity.pyx'].decode()
    for name,args in (('current_value',''),('is_sampling_buffer_changed',''),('calculate','timestamp')):
        source.bind(ast.parse(source.cython_method(trading_intensity,name,args)).body,'trading_intensity.pyx',env)
        setattr(env['Intensity'],name,env[name] if name=='calculate' else property(env[name]))
    body=raw['avellaneda_market_making.pyx'].decode()
    body=body.replace('        cdef double next_cycle =','        next_cycle =')
    body=body.replace('            str bid_order_id, ask_order_id\n','')
    controls={'c_tick':'timestamp','process_tick':'timestamp','c_measure_order_book_liquidity':'',
              'c_collect_market_variables':'timestamp','c_is_algorithm_changed':'','_create_basic_proposal':'',
              'c_apply_order_price_modifiers':'proposal','adjusted_available_balance_for_orders_budget_constrain':'',
              'c_get_adjusted_available_balance':'orders','c_apply_budget_constraint':'proposal',
              'c_did_fill_order':'order_filled_event','c_did_complete_order':'order_completed_event',
              'c_is_within_tolerance':'current_prices, proposal_prices','c_cancel_active_orders_on_max_age_limit':'',
              'c_cancel_active_orders':'proposal','cancel_active_orders':'proposal=None','c_to_create_orders':'proposal',
              'c_execute_orders_proposal':'proposal','c_set_timers':''}
    for name,args in controls.items():
        projected=source.cython_method(body,name,args).replace('<int64_t>','')
        if name=='c_tick':
            projected=re.sub(r'^\s*object proposal\n','\n',projected,flags=re.MULTILINE)
        source.bind(ast.parse(projected).body,'avellaneda_market_making.pyx',env)
        setattr(Strategy,name,env[name])
    return env,enacted,cfg,defaults,levels,spotmeta


def source_spot_report():
    return 'nonpine-round66-hummingbot-perpetual-pmm-5996.json'


class TrackedOrder(NS):
    __hash__=object.__hash__
    __eq__=object.__eq__


class Broker:
    def __init__(self,env,bot,market):
        self.env,self.bot,self.market=env,bot,market
        self.pending,self.admitted,self.orders,self.fills=[],{},[],[]
        self.fee_bnb=STARTING_BNB
        self.fee_btc=D(0)
        self.trade_delta=self.cash_delta=D(0)
        self.marked=[]
        self.bnb_feed=bnb_archive()
        self.next_bnb=next(self.bnb_feed)
        self.ref_bnb=None

    def submit(self,market,amount,buy,request):
        assert market==self.bot.market_info and request['order_type'].name=='LIMIT_MAKER'
        assert amount==SIZE
        self.bot._order_seq+=1
        ident=f'order-{self.bot._order_seq}'
        item=TrackedOrder(client_order_id=ident,born=self.bot._current_timestamp,requested=self.market.now,
                is_buy=buy,quantity=amount,left=amount,price=request['price'],order_type=request['order_type'],
                base_currency='ETH',quote_currency='BTC',cancel=False,decision_book=self.market.top,
                ack=self.market.now+POST_ACK)
        self.bot.active_orders.append(item)
        self.pending.append((item.ack,'create',item))
        return ident

    def cancel(self,ident):
        order=next(o for o in self.bot.active_orders if o.client_order_id==ident)
        if not order.cancel:
            order.cancel=True
            self.pending.append((self.market.now+POST_ACK,'cancel',order))
            self.bot._sb_order_tracker.in_flight_cancels[ident]=True

    async def run_pending(self,cutoff):
        while self.pending and self.pending[0][0]<=cutoff:
            ack,kind,item=self.pending.pop(0)
            ident=item.client_order_id
            if kind=='cancel':
                self.remove(item)
                self.orders.append({'event':kind,'id':ident,'ack_us':ack})
                continue
            await self.place(ack,item)

    async def place(self,ack,item):
        q=self.market.top
        assert 0<=ack-q['received']<5*US
        price,amount=item.price,item.quantity
        assert price>0 and price%D(self.market.rules['price_tick'])==0 and amount%D(self.market.rules['quantity_step'])==0
        assert price*amount>=D(self.market.rules['minimum_btc_value'])
        wire=[]

        async def symbol(trading_pair):
            assert trading_pair=='ETH-BTC'
            return 'ETHBTC'

        async def post(**kwargs):
            assert kwargs['is_auth_required']
            wire.append(kwargs['data'])
            return {'orderId':self.bot._order_seq,'transactTime':ack//1000}

        adapter=NS(_api_post=post,exchange_symbol_associated_to_pair=symbol)
        await self.env['_place_order'](adapter,item.client_order_id,'ETH-BTC',amount,self.env['TradeType']['BUY' if item.is_buy else 'SELL'],item.order_type,price)
        [message]=wire
        assert message['type']=='LIMIT_MAKER' and 'timeInForce' not in message
        accepted=price<q['ask'] if item.is_buy else price>q['bid']
        self.orders.append({'event':'admit' if accepted else 'maker_would_cross','id':item.client_order_id,'ack_us':ack,
                            'decision_us':item.requested,'decision_book':item.decision_book,'book':q,'wire':message})
        if accepted:
            self.admitted[item.client_order_id]=item
        else:
            self.remove(item)

    def remove(self,item):
        self.admitted.pop(item.client_order_id,None)
        self.bot._sb_order_tracker.in_flight_cancels.pop(item.client_order_id,None)
        if item in self.bot.active_orders:
            self.bot.active_orders.remove(item)

    def trade(self,at,ex,r):
        sign,px,remaining=r['side'],D(r['price']),D(r['amount'])
        self.bot._trading_intensity.c_register_trade(NS(timestamp=ex/US,price=float(px),amount=float(remaining)))
        for item in tuple(self.admitted.values()):
            if not remaining:
                break
            through=(sign=='sell' and px<item.price) if item.is_buy else (sign=='buy' and px>item.price)
            if ex>item.ack and through:
                used=min(item.left,remaining)
                self.fill(item,used,at,ex,r)
                remaining-=used

    def fill(self,item,amount,at,ex,r):
        while self.next_bnb and self.next_bnb[0]<ex:
            self.ref_bnb=self.next_bnb
            self.next_bnb=next(self.bnb_feed,None)
        assert self.ref_bnb and 0<ex-self.ref_bnb[0]<180*US
        gross=amount*item.price
        btc_fee=gross*FEE_RATE
        bnb_fee=btc_fee/self.ref_bnb[2]
        self.fee_bnb-=bnb_fee
        assert self.fee_bnb>0
        self.fee_btc+=btc_fee
        eth_delta,btc_delta=(amount,-gross) if item.is_buy else (-amount,gross)
        self.trade_delta+=eth_delta
        self.cash_delta+=btc_delta
        self.market.balance['ETH']+=eth_delta
        self.market.balance['BTC']+=btc_delta
        item.left-=amount
        self.fills.append({'order':item.client_order_id,'direction':'BUY' if item.is_buy else 'SELL','at_us':at,'event_us':ex,
                           'qty':amount,'price':item.price,'printed_price':r['price'],'printed_qty':r['amount'],'trade_id':int(r['id']),
                           'taker_side':r['side'],'fee_bnb':bnb_fee,'fee_btc_equivalent':btc_fee,'bnb_conversion_trade':self.ref_bnb,
                           'ETH_inventory_delta':self.trade_delta,'BTC_cash_delta':self.cash_delta,'order_remaining':item.left})
        notice=NS(order_id=item.client_order_id,trade_type=self.env['TradeType']['BUY' if item.is_buy else 'SELL'],amount=amount)
        self.bot.c_did_fill_order(notice)
        if item.left==0:
            self.bot.c_did_complete_order(notice)
            self.remove(item)

    def remember_mark(self,t):
        if self.fills:
            mark=self.market.bid if self.trade_delta>0 else self.market.ask
            self.marked.append((t,self.cash_delta+self.trade_delta*mark-self.fee_btc))


async def replay():
    env,original,cfg,defaults,levels,connector_src=bind_runtime()
    data=source.rules(OLDER)
    market=Market(data)
    scheduler=env['RunInTimeConditionalExecutionState'](datetime.fromtimestamp(START,UTC),datetime.fromtimestamp(END,UTC))
    bot=Strategy(env,market,cfg,defaults,levels,scheduler)
    market.strategy=bot
    broker=Broker(env,bot,market)
    bot.broker=broker
    events=iter(sorted(warm_inputs(),key=lambda item:(item[0],item[1])))
    row=next(events,None)
    origin=None
    ending='session ended before first closed cycle'
    ticks=Counter()
    for sec in range(START-600,NATIVE_CLEANUP_END+1):
        at=sec*US
        while row and row[0]<=at:
            received,kind,exchange,event=row
            if broker.pending and broker.pending[0][0]<=received:
                await broker.run_pending(received)
            if kind=='top':
                market.use_top(received,exchange,event)
            elif kind=='depth':
                market.depth=(received,event)
            elif received>=(START-600)*US:
                broker.trade(received,exchange,event)
            row=next(events,None)
        await broker.run_pending(at)
        market.now=at
        if not market.balance:
            assert market.top
            market.balance={'ETH':D(240),'BTC':D(240)*bot.get_price()}
            origin=market.balance.copy()
        broker.remember_mark(at)
        if broker.fills and broker.trade_delta==0 and not bot.active_orders and not broker.pending:
            ending='First source-controlled inventory-restored roundtrip with no orders outstanding'
            break
        if sec>=END and not bot.active_orders and not broker.pending:
            break
        ticks['control']+=1
        bot.c_tick(sec)
        if START<=sec<END:
            ticks['session']+=1
    return {'status':ending,'source_order_type':bot._limit_order_type.name,'source_fixture':original,'parameter_choices':cfg,
            'one_level_config':levels,'balances_initial':origin,'balances_final':market.balance,'bnb_initial':STARTING_BNB,
            'bnb_final':broker.fee_bnb,'gross_cash_delta_btc':broker.cash_delta,'inventory_delta_eth':broker.trade_delta,
            'fee_cost_btc':broker.fee_btc,'fee_rate':FEE_RATE,'marks':broker.marked,'order_events':broker.orders,'fills':broker.fills,
            'outstanding_orders':[o.client_order_id for o in bot.active_orders], 'clock_ticks':dict(ticks),'end_us':market.now,
            'depth_queries':dict(market.depth_queries), 'minimum_venue_rules':data, 'connector_files':connector_src,
            'final_book':market.top}


async def main():
    result=await replay()
    dest=sys.argv[1] if len(sys.argv)>1 else 'exact-action5991.json'
    (ROOT/dest).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
    print(result['status'],result['clock_ticks'],result['depth_queries'],result['inventory_delta_eth'],result['gross_cash_delta_btc'],result['fee_cost_btc'])
    print('Orders',len(result['order_events']),'Fills',len(result['fills']),'first',result['fills'][:1],'last',result['fills'][-1:])


if __name__=='__main__':
    asyncio.run(main())
