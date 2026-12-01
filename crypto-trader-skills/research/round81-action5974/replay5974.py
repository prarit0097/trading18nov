import ast
import asyncio
import importlib
import inspect
import json
import logging
import sys
from dataclasses import dataclass
from decimal import Decimal as D
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parent
TREE = ROOT.parent.parent
OLDER = TREE/'round71'/'statarb5985'
sys.dont_write_bytecode = True
sys.path.insert(0,str(TREE/'round78'/'statarb5985'))
import replay5985 as host
sys.path.insert(0,str(TREE/'round79'/'pmm5996'))
import replay5996 as market


PIN = '3351adad0a09f6a57a202219d3e52fe794672421'
EXAMPLE_MODULE='controllers.generic.examples.full_trading_example'
PINS = {
    'full_trading_example.py': ('controllers/generic/examples/full_trading_example.py',
                                'bc74a0644278d4687fd29ab3c9c3367092f69e112ce61b8bd586357e3f4a3830'),
    'strategy_v2_base.py': ('hummingbot/strategy/strategy_v2_base.py',
                            '76d46602f9cb5bc2c1e829663641d90e37dfd29284bdb8a0f668e10db0c0eb21'),
    'executor_orchestrator.py': ('hummingbot/strategy_v2/executors/executor_orchestrator.py',
                                'bc026ea13f71e8ef02e96a8c93818269a6c7788cad309c72630cc23ca6796d6c'),
}
PAIR, VENUE = 'ETH-USDT','binance_perpetual'
US, START = market.US, market.T0+11
CAPITAL, INTERVAL, ACK_US = D(2000),360,250_000
SIZE=D('0.100')


class QueueAction(NS):
    def __init__(self,controller_id,executor_config):
        super().__init__(controller_id=controller_id,executor_config=executor_config)
        if executor_config.id is None:
            executor_config.id=f'{executor_config.type}:{executor_config.timestamp}:{executor_config.side.name}'


class UnsupportedAction(NS):
    pass


class Clock:
    def __init__(self,update_interval):
        self.update_interval=update_interval

    def logger(self):
        return logging.getLogger('full5974')


class StudyOrchestrator(Clock):
    def __init__(self,broker,types):
        super().__init__(1)
        self.strategy=broker
        self._executor_mapping=types
        self.executors_update_interval,self.executors_max_retries=1,10
        self.cached_performance,self.active_executors,self.positions_held={},{},{}

    def get_all_reports(self):
        return {k:{'executors':[w.executor_info for w in workers],'positions':[], 'performance':NS()}
                for k,workers in self.active_executors.items()}


class LiveQueueHost(Clock):
    def __init__(self,provider,orchestrator):
        super().__init__(1)
        self.controllers,self.controller_reports={},{}
        self.actions_queue=asyncio.Queue()
        self.market_data_provider=provider
        self.executor_orchestrator=orchestrator


def pinned_file(b,name):
    return b.verified(ROOT/name,PINS[name][1])


def bind(b):
    env,_,_=b.runtime(OLDER)
    host.r71.bind_lifecycle(b,env,OLDER)
    host.bind_full(b,env)
    env.update({'__name__':__name__,'dataclass':dataclass,'importlib':importlib,'inspect':inspect,
                'CreateExecutorAction':QueueAction,'StopExecutorAction':UnsupportedAction,
                'StoreExecutorAction':UnsupportedAction,'PerformanceReport':NS,'StudyClock':Clock})
    cfile='controller_base.py'
    raw=b.verified(OLDER/cfile,b.SOURCES[cfile][1])
    ctree=ast.parse(raw)
    b.bind([b.item(ctree.body,'ExecutorFilter')],cfile,env)
    node=b.item(ctree.body,'ControllerBase')
    outline=('__init__','control_task','send_actions','buy','sell','_create_order','open_orders','open_positions',
             'filter_executors','_apply_executor_filter','get_current_price')
    b.bind([b.host_class('ControllerBase','StudyClock',[b.item(node.body,k) for k in outline])],cfile,env)
    config_source=b.item(ctree.body,'ControllerConfigBase')
    b.bind([b.item(config_source.body,'get_controller_class')],cfile,env)
    source='full_trading_example.py'
    tree=ast.parse(pinned_file(b,source))
    module=ModuleType(EXAMPLE_MODULE)
    sys.modules[EXAMPLE_MODULE]=module
    env['__name__']=EXAMPLE_MODULE
    b.bind([b.item(tree.body,n) for n in ('FullTradingExampleConfig','FullTradingExample')],source,env)
    env['__name__']=__name__
    module.FullTradingExample=env['FullTradingExample']
    cls=env['FullTradingExampleConfig']
    cls.model_rebuild(_types_namespace=env)
    cls.get_controller_class=env['get_controller_class']
    for filename,class_name,target,names in (
        ('strategy_v2_base.py','StrategyV2Base',LiveQueueHost,
            ('add_controller','listen_to_executor_actions','get_executors_by_controller','update_executors_info')),
        ('executor_orchestrator.py','ExecutorOrchestrator',StudyOrchestrator,('execute_action','execute_actions','create_executor')),
    ):
        module=ast.parse(pinned_file(b,filename))
        parts=b.item(module.body,class_name).body
        b.bind([b.item(parts,name) for name in names],filename,env)
        for name in names:
            setattr(target,name,env[name])
    receipt=json.loads((market.OLDER/'nonpine-round66-hummingbot-perpetual-pmm-5996.json').read_bytes())
    connector_file='binance_perpetual_derivative.py'
    expected=receipt['source_files'][connector_file]['sha256']
    connector=b.verified(market.OLDER/connector_file,expected)
    body=b.item(ast.parse(connector).body,'BinancePerpetualDerivative').body
    b.bind([b.item(body,k) for k in ('_place_order','supported_position_modes','supported_order_types')],connector_file,env)
    env['CONSTANTS']=NS(TIME_IN_FORCE_GTC='GTC',TIME_IN_FORCE_GTX='GTX',ORDER_URL='/fapi/v1/order',POST_ORDER_LIMIT_ID='POST_ORDER')
    return env


class Broker:
    ready=True

    def __init__(self,env,rules):
        self.env,self.rules=env,rules
        self.start_equity=CAPITAL
        self.at=START*US
        self.book=None
        self.position=D(0)
        self.connector=env['PerpetualDerivativePyBase'](rules,[env['OrderType'][k] for k in ('LIMIT','MARKET','LIMIT_MAKER')])
        self.connector.position_mode=env['PositionMode'].ONEWAY
        assert self.connector.position_mode in env['supported_position_modes'](self.connector)
        self.connector.get_price=lambda trading_pair,is_buy: self.book.ask if is_buy else self.book.bid
        self.connector._place_order_and_process_update=self.intercept_admission
        self.provider=self
        self.connector._update_orders_with_error_handler=self.record_query
        self.connector._handle_update_error_for_lost_order=None
        self.orders,self.fills,self.requests,self.actions={},[],[],[]
        self.live={}
        self.pending=[]
        self.fee,self.taker_base_used=D(0),{}

    async def intercept_admission(self,*,order,**kwargs):
        assert kwargs['position_action'].name=='OPEN'
        self.connector.would_submit=order
        self.connector._order_tracker.active_orders.clear()

    async def record_query(self,**_):
        raise ValueError('Unexpected incomplete venue order')

    @property
    def current_timestamp(self):
        return self.at/US

    def time(self):
        return self.current_timestamp

    def best(self,at):
        assert self.book is not None and 0<=at-self.book.received<3*US
        return self.book

    def get_price_by_type(self,venue,pair,kind):
        assert (venue,pair)==(VENUE,PAIR)
        q=self.best(self.at)
        return {'BestBid':q.bid,'BestAsk':q.ask,'MidPrice':(q.bid+q.ask)/2}[kind.name]

    def place(self,owner,request):
        ident=f'paper-{len(self.requests)+1}'
        self.requests.append({'id':ident,'time_us':self.at,'side':request['side'].name,
                              'type':request['order_type'].name,'qty':request['amount'],'price':request['price'],
                              'position_action':request['position_action'].name})
        self.pending.append((self.at+ACK_US,'place',ident,owner,request))
        return ident

    def cancel(self,connector_name,trading_pair,order_id):
        assert (connector_name,trading_pair)==(VENUE,PAIR)
        order=self.orders[order_id]
        if order.cancel is None:
            order.cancel=self.at+ACK_US
            self.pending.append((order.cancel,'cancel',order_id,order.owner,None))

    async def on_ack(self,at,kind,ident,owner,request):
        if kind=='cancel':
            o=self.orders[ident]
            if o.is_open:
                o.is_open,o.is_done=False,True
                self.live.pop(ident)
                owner.process_order_canceled_event(0,self.connector,NS(order_id=ident))
                self.actions.append({'event':'cancel','order':ident,'at_us':at})
            return
        q=self.best(at)
        side,order_type=request['side'],request['order_type']
        self.connector.failure,self.connector.would_submit=None,None
        await self.connector._create_order(side,ident,PAIR,request['amount'],order_type,request['price'],
                                           position_action=request['position_action'])
        candidate=self.connector.would_submit
        assert candidate is not None and self.connector.failure is None
        wire=[]

        async def exchange_symbol(trading_pair):
            assert trading_pair==PAIR
            return 'ETHUSDT'

        async def api(**kwargs):
            assert kwargs['is_auth_required']
            wire.append(kwargs['data'])
            return {'orderId':len(self.actions)+1,'updateTime':at//1000}

        transport=NS(position_mode=self.connector.position_mode,exchange_symbol_associated_to_pair=exchange_symbol,_api_post=api)
        qty,price=candidate['amount'],candidate['price']
        await self.env['_place_order'](transport,ident,PAIR,qty,side,order_type,price,request['position_action'])
        [message]=wire
        o=NS(client_order_id=ident,owner=owner,order_type=order_type.name,side=side.name,quantity=qty,price=price,ack=at,
             is_open=True,is_filled=False,is_done=False,fee_asset='USDT',cum_fees_quote=D(0),executed_amount_base=D(0),
             average_executed_price=D(0),last_update_timestamp=at/US,cancel=None)
        o.trade_type=side
        self.orders[ident]=self.live[ident]=o
        owner.process_order_created_event(0,self.connector,NS(order_id=ident))
        self.actions.append({'event':'admit','order':ident,'at_us':at,'wire':message,'book':vars(q)})
        crossing=(price>=q.ask if side.name=='BUY' else price<=q.bid) if price.is_finite() else False
        if order_type.name=='MARKET' or crossing:
            pk=(q.received,side.name)
            qty_on_book=(q.ask_amount if side.name=='BUY' else q.bid_amount)
            already_used=self.taker_base_used.get(pk,D(0))
            assert already_used+qty<=qty_on_book
            self.taker_base_used[pk]=already_used+qty
            self.fill(o,qty,q.ask if side.name=='BUY' else q.bid,at,'taker',vars(q))

    def on_print(self,t):
        capacity=t.qty
        for o in tuple(self.live.values()):
            agrees=t.side==('sell' if o.side=='BUY' else 'buy')
            through=t.price<o.price if o.side=='BUY' else t.price>o.price
            if agrees and through and t.observed>o.ack and capacity:
                qty=min(capacity,o.quantity-o.executed_amount_base)
                self.fill(o,qty,o.price,t.received,'maker',vars(t))
                capacity-=qty

    def fill(self,o,qty,price,at,liquidity,proof):
        delta=qty if o.side=='BUY' else -qty
        self.position+=delta
        assert 0<=self.position<=SIZE and self.position*price<CAPITAL
        previous=o.executed_amount_base
        o.executed_amount_base+=qty
        o.average_executed_price=(o.average_executed_price*previous+price*qty)/o.executed_amount_base
        o.last_update_timestamp=at/US
        charged=qty*price*market.FEES[liquidity]
        o.cum_fees_quote+=charged
        self.fee+=charged
        self.fills.append({'order':o.client_order_id,'qty':qty,'price':price,'at_us':at,'class':liquidity,
                           'fees_USDT':charged,'remaining_position':self.position,'witness':proof})
        o.owner.process_order_filled_event(0,self.connector,NS(order_id=o.client_order_id))
        if o.executed_amount_base==o.quantity:
            o.is_filled,o.is_done,o.is_open=True,True,False
            self.live.pop(o.client_order_id)
            o.owner.process_order_completed_event(0,self.connector,NS(order_id=o.client_order_id,base_asset_amount=o.quantity))


def projected_worker(env,broker):
    class Worker(env['PositionExecutor']):
        def start(self):
            self.control_start=self._strategy.current_timestamp+1

        @property
        def net_pnl_quote(self):
            return self.get_net_pnl_quote()

        @property
        def net_pnl_pct(self):
            return self.get_net_pnl_pct()

        @property
        def executor_info(self):
            return NS(id=self.config.id,connector_name=VENUE,trading_pair=PAIR,is_active=self.is_active,side=self.config.side,
                      config=self.config,filled_amount_quote=self.filled_amount_quote,status=self.status,
                      net_pnl_pct=self.get_net_pnl_pct(),net_pnl_quote=self.net_pnl_quote,custom_info={},type=self.config.type,
                      timestamp=self.config.timestamp,is_trading=self.is_trading)

        async def _sleep(self,delay):
            assert delay==5.0

    return Worker


async def run():
    b=host.r71.base_verifier(OLDER/'verify_statarb5985.py')
    env=bind(b)
    rules,_=await b.rule_data(OLDER)
    offline=Broker(env,rules)
    cfg=env['FullTradingExampleConfig'](id='full-trading-example-native')
    assert (cfg.connector_name,cfg.trading_pair,cfg.amount)==(VENUE,PAIR,SIZE)
    orchestrator=StudyOrchestrator(offline,{'position_executor':projected_worker(env,offline)})
    live=LiveQueueHost(offline,orchestrator)
    live.add_controller(cfg)
    ctrl=live.controllers[cfg.id]
    assert ctrl.update_interval==1 and ctrl.actions_queue is live.actions_queue
    ctrl.update_interval=INTERVAL
    ctrl.executors_update_event.set()
    listener=asyncio.create_task(live.listen_to_executor_actions())
    qgen,tgen=market.quote_stream(),market.print_stream()
    q,t=next(qgen),next(tgen)
    worker=None
    marks=[]
    try:
        for sec in range(START,START+INTERVAL):
            top=sec*US
            while True:
                ack=offline.pending[0][0] if offline.pending else 10**30
                stamp,kind=min((q.received,0),(ack,1),(t.received,2))
                if stamp>top:
                    break
                offline.at=stamp
                if kind==0:
                    offline.book=q
                    q=next(qgen)
                elif kind==1:
                    await offline.on_ack(*offline.pending.pop(0))
                else:
                    offline.on_print(t)
                    t=next(tgen)
            offline.at=top
            if (sec-START)%ctrl.update_interval==0:
                await ctrl.control_task()
                await asyncio.sleep(0)
                [worker]=orchestrator.active_executors[cfg.id]
                assert worker.config.entry_price==offline.best(top).bid
                assert worker.config.triple_barrier_config.open_order_type.name=='LIMIT'
            if not worker:
                continue
            if worker.status is host.Status.NOT_STARTED and sec>=worker.control_start:
                worker._status=host.Status.RUNNING
                await worker.validate_sufficient_balance()
            if worker.status in (host.Status.RUNNING,host.Status.SHUTTING_DOWN):
                await worker.control_task()
            if offline.position:
                mark=offline.best(top).bid
                marks.append((top,(mark-worker.entry_price)*offline.position-offline.fee-mark*offline.position*market.FEES['taker']))
            if worker.status is host.Status.TERMINATED:
                break
        assert worker.status is host.Status.TERMINATED and not offline.position and not offline.live and not offline.pending
        assert live.actions_queue.empty() and len(orchestrator.active_executors[cfg.id])==1
        live.update_executors_info()
        assert not ctrl.open_orders(VENUE,PAIR) and not ctrl.open_positions(VENUE,PAIR)
    finally:
        listener.cancel()
        try:
            await listener
        except asyncio.CancelledError:
            pass
    costs={'gross_USDT':worker.trade_pnl_quote,'fee_USDT':worker.cum_fees_quote,'net_USDT':worker.net_pnl_quote}
    return {'parameters':cfg.model_dump(mode='json'),'controller_poll_s':ctrl.update_interval,'native_exec_clock_s':1,
            'action':worker.config.model_dump(mode='json'),'orders':offline.requests,'event_receipts':offline.actions,
            'fills':offline.fills,'costs':costs,'native_exit_type':worker.close_type.name,'native_terminal_status':worker.status.name,
            'settled_position':offline.position,'unsettled_orders':len(offline.live),'unprocessed_queue_packets':live.actions_queue.qsize(),
            'native_close_timestamp':worker.close_timestamp,'marks':marks,'funding_rows':market.source.funding(market.OLDER,'ETHUSDT')}


async def main():
    outcome=await run()
    name=sys.argv[1] if len(sys.argv)>1 else 'queue-action5974.json'
    (ROOT/name).write_text(json.dumps(outcome,indent=2,default=str)+'\n',encoding='utf8')
    print(outcome['native_exit_type'],outcome['costs'],outcome['settled_position'])
    print(outcome['orders'],outcome['fills'])


if __name__=='__main__':
    asyncio.run(main())
