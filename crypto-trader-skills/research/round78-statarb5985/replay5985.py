import ast
import asyncio
import bisect
import csv
import json
import logging
import sys
from datetime import datetime, timezone
from decimal import Decimal as D
from types import SimpleNamespace as NS
from zipfile import ZipFile

import pandas as pd

from screen5985 import HOLD, OLDER, ORDER_ACK, ROOT, US, archive_hash, extra_tape, r71, write


sys.path.insert(0,str(ROOT.parent/'pmm5982'))
from replay5982 import Status, Tracked

PAIR_KEYS=('BTC-USDT','ETH-USDT')
FEE_RATE=D('.0002')
DATE='2026-09-01'


class StaleQuote(Exception):
    pass


def safe_book(books, pair, at):
    clock, rows = books[pair]
    ix = bisect.bisect_right(clock, at) - 1
    if ix < 0 or at - clock[ix] >= 3*US:
        raise StaleQuote(pair,at,None if ix<0 else at-clock[ix])
    return rows[ix]


class Base:
    def __init__(self,strategy,config,connectors,update_interval,max_retries):
        self._strategy,self.config=strategy,config
        self.connectors={'binance_perpetual':strategy.connector}
        self._status=Status.NOT_STARTED
        self._current_retries=0
        self._max_retries=max_retries
        self.close_type=self.close_timestamp=None
        self._held_position_orders=[]

    @property
    def status(self):
        return self._status

    @property
    def cum_fees_quote(self):
        return self.get_cum_fees_quote()

    @staticmethod
    def is_perpetual_connector(name):
        return name=='binance_perpetual'

    def get_price(self, connector, pair, price_type):
        return self._strategy.provider.get_price_by_type(connector,pair,price_type)

    def get_trading_rules(self,connector,pair):
        return self._strategy.rules[pair]

    def get_in_flight_order(self,connector,order):
        return self._strategy.orders[order]

    def adjust_order_candidates(self, venue, candidates):
        assert all(c.amount*c.price/c.leverage <= self._strategy.start_equity for c in candidates)
        return candidates

    def place_order(self,**request):
        return self._strategy.place(self,request)

    def stop(self):
        self._status=Status.TERMINATED


def bind_full(b,env):
    env.update({'ExecutorBase':Base,'RunnableStatus':Status,'TrackedOrder':Tracked,'logging':logging,'asyncio':asyncio})
    basepath=OLDER/'executor_base.py'
    assert archive_hash(basepath)=='9e2482dec46a68c7ea37e8377a0a95a1275a61f54df3691daff36ea505f9465d'
    frame=next(x.body for x in ast.parse(basepath.read_bytes()).body if getattr(x,'name',None)=='ExecutorBase')
    b.bind([x for x in frame if getattr(x,'name',None)=='is_active'],basepath.name,env)
    Base.is_active=env['is_active']
    path=OLDER/'position_executor.py'
    pinned=next(node for node in ast.parse(path.read_bytes()).body if isinstance(node,ast.ClassDef) and node.name=='PositionExecutor')
    b.bind([pinned],path.name,env)


def bind_controller_clock(b,env):
    class OfflineClock:
        def __init__(self,update_interval):
            self.update_interval=update_interval

        def logger(self):
            return logging.getLogger('statarb5985')

    env['OfflineClock']=OfflineClock
    path=OLDER/'controller_base.py'
    assert archive_hash(path)==b.SOURCES[path.name][1]
    source=next(x for x in ast.parse(path.read_bytes()).body if getattr(x,'name',None)=='ControllerBase')
    methods=[x for x in source.body if getattr(x,'name',None) in ('__init__','filter_executors')]
    b.bind([b.host_class('ControllerBase','OfflineClock',methods)],path.name,env)
    path=OLDER/'stat_arb.py'
    assert archive_hash(path)==b.SOURCES[path.name][1]
    source=next(x for x in ast.parse(path.read_bytes()).body if getattr(x,'name',None)=='StatArb')
    b.bind([source],path.name,env)


class Broker:
    def __init__(self,env,provider,rules,books,capital):
        self.env,self.provider,self.rules,self.books=env,provider,rules,books
        self.connector=provider.connector
        self.start_equity=capital
        self.position={(p,s):D(0) for p in PAIR_KEYS for s in ('BUY','SELL')}
        self.orders,self.active,self.pending,self.executors,self.fills,self.actions={},{},[],{},[],[]
        self.sequence=0
        self.t=0

    @property
    def current_timestamp(self):
        return self.t/US

    def place(self,owner,req):
        self.sequence+=1
        client_id='order-'+str(self.sequence)
        self.pending.append((client_id,owner,req))
        return client_id

    def cancel(self,connector_name,trading_pair,order_id):
        order=self.orders[order_id]
        if order.cancel is None:
            order.cancel=self.t+ORDER_ACK

    def cancellations(self):
        for o in list(self.active.values()):
            if o.cancel and o.cancel<=self.t:
                self.active.pop(o.client_order_id)
                o.is_open,o.is_done=False,True
                o.owner.process_order_canceled_event(0,self.connector,NS(order_id=o.client_order_id))

    async def flush(self):
        for ident,owner,req in self.pending:
            s,p,action=req['side'].name,req['trading_pair'],req['position_action'].name
            if req['order_type'] is not self.env['OrderType'].LIMIT_MAKER:
                raise ValueError('Source requested an exit outside this maker-only predeclared test')
            conn=self.connector
            conn.failure=conn.would_submit=None
            await conn._create_order(req['side'],ident,p,req['amount'],req['order_type'],req['price'],position_action=req['position_action'])
            if conn.would_submit is None:
                self.actions.append({'type':'minimum rejection','time_us':self.t,'pair':p,'side':s,'reason':conn.failure[1]})
                owner.process_order_failed_event(0,conn,NS(order_id=ident))
                continue
            out=conn.would_submit
            px,qty=out['price'],out['amount']
            ack=self.t+ORDER_ACK
            bbo=safe_book(self.books,p,ack)
            if r71.crosses(bbo,s,px):
                self.actions.append({'type':'post-only rejection','time_us':self.t,'pair':p,'side':s,'amount':qty,'price':px})
                owner.process_order_failed_event(0,conn,NS(order_id=ident))
                continue
            o=NS(owner=owner,client_order_id=ident,pair=p,side=s,action=action,price=px,quantity=qty,accepted=ack,
                 is_open=True,is_filled=False,is_done=False,fee_asset='USDT',cum_fees_quote=D(0),
                 executed_amount_base=D(0),average_executed_price=D(0),cancel=None,last_update_timestamp=ack/US)
            self.orders[ident]=self.active[ident]=o
            owner.process_order_created_event(0,conn,NS(order_id=ident))
            self.actions.append({'type':'admitted','id':ident,'executor':owner.config.id,'pair':p,'side':s,'position_action':action,
                                 'quantity':qty,'price':px,'requested_us':self.t,'modeled_ack_us':ack,'receipt_bbo':bbo})
        self.pending.clear()

    def apply(self,p,event):
        visible, actual, aggressor, price, amount, ident=event
        attacking='BUY' if aggressor=='sell' else 'SELL'
        possible=[o for o in self.active.values() if o.pair==p and o.side==attacking and o.accepted<actual and not(o.cancel and o.cancel<=actual)
                  and (price<o.price if o.side=='BUY' else price>o.price)]
        queue=sorted(possible,key=lambda o:((-o.price if o.side=='BUY' else o.price),o.accepted))
        for order in queue:
            available=order.quantity-order.executed_amount_base
            taken=min(amount,available)
            if not taken:
                break
            amount-=taken
            self.t=visible
            order.executed_amount_base+=taken
            order.average_executed_price=order.price
            order.last_update_timestamp=visible/US
            order.cum_fees_quote+=taken*order.price*FEE_RATE
            direction=order.side if order.action=='OPEN' else ('SELL' if order.side=='BUY' else 'BUY')
            self.position[p,direction]+=taken if order.action=='OPEN' else -taken
            assert self.position[p,direction]>=0
            self.fills.append({'order':order.client_order_id,'owner':order.owner.config.id,'pair':p,'side':order.side,
                              'position_action':order.action,'price':order.price,'qty':taken,'public_print':event})
            order.owner.process_order_filled_event(0,self.connector,NS(order_id=order.client_order_id))
            if order.executed_amount_base==order.quantity:
                order.is_filled,order.is_done,order.is_open=True,True,False
                self.active.pop(order.client_order_id)
                order.owner.process_order_completed_event(0,self.connector,NS(order_id=order.client_order_id,base_asset_amount=order.quantity))


async def replay(b,env,cfg,rules,candles,books,tapes,sample,interval):
    class Provider(b.ReplayProvider):
        def get_price_by_type(self,connector_name,trading_pair,price_type):
            q=safe_book(books,trading_pair,self.now*US)
            if price_type.name=='BestBid':
                return q[1]
            if price_type.name=='BestAsk':
                return q[2]
            return (q[1]+q[2])/2

    conn=env['PerpetualDerivativePyBase'](rules,[env['OrderType'].LIMIT_MAKER])
    conn.position_mode=cfg.position_mode

    async def intercept(*,order,**kwargs):
        assert kwargs['position_action'].name in ('OPEN','CLOSE')
        conn.would_submit=order
        conn._order_tracker.active_orders.clear()
    conn._place_order_and_process_update=intercept
    provider=Provider(conn,candles,books)
    provider.dominant,provider.hedge=cfg.connector_pair_dominant,cfg.connector_pair_hedge
    controller=env['StatArb'](cfg,market_data_provider=provider,actions_queue=asyncio.Queue(),update_interval=interval)
    assert controller.update_interval==interval
    broker=Broker(env,provider,rules,books,cfg.total_amount_quote)
    opened={}
    close_state=None

    async def no_sleep(value):
        return None

    start=sample['timestamp']
    for sec in range(start,start+HOLD+2):
        t=sec*US
        provider.now=sec
        broker.t=t
        broker.cancellations()
        controller.executors_info=[NS(id=e.config.id,timestamp=e.config.timestamp,is_active=e.is_active,is_trading=e.is_trading,
                        filled_amount_quote=e.filled_amount_quote,side=e.config.side,type='position_executor',config=e.config,
                        trading_pair=e.config.trading_pair,connector_name=e.config.connector_name) for e in broker.executors.values()]
        actions=[]
        if (sec-start)%controller.update_interval==0:
            await controller.update_processed_data()
            actions=controller.determine_executor_actions()
        for action in actions:
            if hasattr(action,'executor_config'):
                spec=action.executor_config
                if not isinstance(spec,env['PositionExecutorConfig']):
                    close_state={'status':'Market reduction proposed outside isolated maker scope','time':sec}
                    break
                spec.id='executor-'+str(len(broker.executors)+1)
                worker=env['PositionExecutor'](broker,spec)
                worker._sleep=no_sleep
                broker.executors[spec.id]=worker
                opened[spec.id]=sec+1
            else:
                worker=broker.executors[action.executor_id]
                if worker.open_filled_amount>0 and worker.status is Status.RUNNING:
                    close_state={'status':'Original action stops or holds a filled executor','time':sec,'keep_position':action.keep_position,
                                 'signal':controller.processed_data['signal'],'owner':worker.config.id}
                    break
                if worker.is_active:
                    worker.early_stop(action.keep_position)
        if close_state:
            break
        for e in broker.executors.values():
            if e.status is Status.NOT_STARTED and sec>=opened[e.config.id]:
                e._status=Status.RUNNING
                await e.validate_sufficient_balance()
            if e.status in (Status.RUNNING,Status.SHUTTING_DOWN):
                await e.control_task()
        exits=[(e.config.id,e.config.trading_pair,e.config.side.name) for e in broker.executors.values() if e.status is Status.TERMINATED and e.close_type is env['CloseType'].TAKE_PROFIT]
        if {x[1] for x in exits}==set(PAIR_KEYS) and not any(broker.position.values()):
            close_state={'status':'Paired venue-model positions flat','time':sec,'sources':exits}
            break
        await broker.flush()
        events=[]
        for p,(clock,raw) in tapes.items():
            events.extend((p,r) for r in raw[bisect.bisect_right(clock,t):bisect.bisect_right(clock,t+US)])
        for p,r in sorted(events,key=lambda v:v[1][0]):
            broker.apply(p,r)
    return {'candidate':sample,'terminal':close_state,'matched_instrument_positions':{f'{k[0]}:{k[1]}':q for k,q in broker.position.items()},
            'orders':broker.actions,'fills':broker.fills,'connector_mode_calls':conn.mode_calls,'connector_leverage_calls':conn.leverage_calls}


async def main():
    screen=json.loads((ROOT / (DATE+'-screen5985.json')).read_bytes())
    pairs=screen['all_candidates']
    b=r71.base_verifier(OLDER/'verify_statarb5985.py')
    env,_,_=b.runtime(OLDER)
    r71.bind_lifecycle(b,env,OLDER)
    bind_full(b,env)
    bind_controller_clock(b,env)
    interval=int(sys.argv[2]) if len(sys.argv)>2 else 1
    assert interval in (1,60)
    cfg=env['StatArbConfig'](**screen['params'])
    rules,_=await b.rule_data(OLDER)
    b.DAY=int(datetime.fromisoformat(DATE).replace(tzinfo=timezone.utc).timestamp())
    candles={}
    for p in PAIR_KEYS:
        archive=ROOT/f'{p.replace("-","")}-1m-{DATE}.zip'
        with ZipFile(archive) as z,z.open(z.namelist()[0]) as stream:
            bars=list(csv.DictReader(line.decode('ascii') for line in stream))
        candles[p]=pd.DataFrame({'timestamp':[int(x['open_time'])//1000 for x in bars],'close':[float(x['close']) for x in bars]})
    windows=[((p['timestamp']-3)*US,(p['timestamp']+HOLD+3)*US) for p in pairs]
    cache=ROOT/'replay-slices5985.json'
    if not cache.exists():
        books={p:extra_tape(DATE,'quotes',p,windows) for p in PAIR_KEYS}
        prints={p:extra_tape(DATE,'trades',p,windows) for p in PAIR_KEYS}
        write(cache.name,{'windows':windows,'books':{p:v[1] for p,v in books.items()},'prints':{p:v[1] for p,v in prints.items()}})
    else:
        staged=json.loads(cache.read_bytes())
        assert staged['windows']==[list(w) for w in windows]
        bookrows={p:[(x[0],*(D(k) for k in x[1:])) for x in rows] for p,rows in staged['books'].items()}
        printrows={p:[(x[0],x[1],x[2],D(x[3]),D(x[4]),x[5]) for x in rows] for p,rows in staged['prints'].items()}
        books={p:([x[0] for x in rows],rows) for p,rows in bookrows.items()}
        prints={p:([x[0] for x in rows],rows) for p,rows in printrows.items()}
    results=[]
    for candidate in pairs:
        try:
            result=await replay(b,env,cfg,rules,candles,books,prints,candidate,interval)
        except StaleQuote as stale:
            market,instant,age=stale.args
            result={'candidate':candidate,'terminal':{'status':'3s causal quote freshness failed','pair':market,'at_us':instant,'age_us':age},
                    'matched_instrument_positions':{},'fills':[]}
        results.append(result)
        print('Source action arbitration',candidate['timestamp'],result['terminal'],result['matched_instrument_positions'],len(result['fills']),flush=True)
    write(sys.argv[1] if len(sys.argv)>1 else 'source-action5985.json',{'candidate_results':results,'fixed_params':screen['params'],
          'controller_interval_seconds':interval,'position_executor_interval_seconds':1})


if __name__=='__main__':
    asyncio.run(main())
