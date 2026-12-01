import ast
import asyncio
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS


ROOT = Path(__file__).resolve().parent
PRIOR = ROOT.parent.parent / 'round73' / 'multigrid5981'
BASE = ROOT.parent.parent / 'round69' / 'grid5978'
sys.dont_write_bytecode = True
sys.path.insert(0,str(PRIOR))
import verify_multigrid5981 as prior


base = prior.helper(BASE/'verify_grid5978.py')
US, DAY, MARKET, PAIR = base.US, base.DAY, base.MARKET, base.PAIR
ALLOCATION = D('500')
RUNNERS = ('eth-grid-a','eth-grid-b')
ACK_US = 250_000


class SharedSpotVenue(base.ShadowVenue):
    def __init__(self, env, rules):
        super().__init__(env,rules,BASE,ACK_US)
        self.workers={}
        self.working_id=None
        self.max_per_grid=Counter()
        self.venue_bid_spent=defaultdict(D)
        self.exposure_peak=defaultdict(D)

    def submit(self, request):
        assert self.working_id in self.workers and request['connector_name']==MARKET
        assert request['trading_pair']==PAIR
        assert request['order_type'].name in ('LIMIT_MAKER','MARKET')
        order_type=request['order_type'].name
        raw_price,raw_size=request['price'],request['amount']
        price=self.env['quantize_order_price'](self,PAIR,raw_price) if order_type=='LIMIT_MAKER' else raw_price
        size=self.env['quantize_order_amount'](self,PAIR,raw_size)
        order=base.TapeOrder(len(self.orders)+1,request,price,size,self.now)
        order.owner=self.working_id
        self.orders[order.id]=order
        self.stats[f'submitted_{order.side}_{order_type}']+=1
        self.heapq.heappush(self.events,(self.now+self.latency,order.seq,'submit',order.id))
        return order.id

    def attach_worker(self, id, native):
        for level in native.grid_levels:
            for tracked in (level.active_open_order,level.active_close_order):
                if tracked and tracked.order is None:
                    order=self.orders[tracked.order_id]
                    assert order.owner==id
                    tracked.order=order
                    order.level=f'{id}:{level.id}'
        if native._close_order and native._close_order.order is None:
            order=self.orders[native._close_order.order_id]
            assert order.owner==id
            native._close_order.order=order

    def on_ack(self,event):
        _,_,kind,ident=event
        order=self.orders[ident]
        self.native=self.workers[order.owner]
        if kind=='cancel':
            if order.state in ('scheduled','resting'):
                order.state='cancelled'
                self.resting.pop(ident,None)
                self.stats['cancelled']+=1
                self.native.process_order_canceled_event(None,None,NS(order_id=ident))
            return
        if order.state=='cancelled':
            return
        assert order.state=='scheduled' and 0<=self.now-self.book[0]<=2*US
        bid,ask,bid_size,ask_size=self.book[1]
        price=order.price if order.order_type=='LIMIT_MAKER' else bid
        if order.amount<self.rules.min_order_size or order.amount*price<self.rules.min_notional_size:
            self.fail(order,'venue_minimum')
            return
        assert 1800<price<2200 and order.amount<=self.rules.max_market_order_size
        active_on_side=[o for o in self.resting.values() if o.side==order.side]
        signed=order.amount*price if order.side=='BUY' else order.amount
        requested=sum((o.amount*(o.price if o.side=='BUY' else 1) for o in active_on_side),signed)
        if requested>(self.quote_cash if order.side=='BUY' else self.base_cash):
            self.fail(order,'combined_cash')
            return
        order.active_at=self.now
        order.admission={'book_receipt_us':self.book[0],'bid':bid,'ask':ask,'bid_size_eth':bid_size,'ask_size_eth':ask_size}
        if order.order_type=='MARKET':
            assert order.side=='SELL' and order.action=='CLOSE'
            assert not any(o.owner==order.owner for o in self.resting.values())
            if order.amount+self.venue_bid_spent[self.book[0]]>bid_size:
                self.fail(order,'combined_bid_capacity')
                return
            self.venue_bid_spent[self.book[0]]+=order.amount
            self.execute(order,bid,{'method':'market bid at modeled ack','book_receipt_us':self.book[0],
                                   'bid_amount':bid_size,'bid_price':bid})
            return
        if (order.side=='BUY' and price>=ask) or (order.side=='SELL' and price<=bid):
            self.fail(order,'post_only_would_cross')
            return
        order.state='resting'
        self.resting[ident]=order
        self.stats[f'admitted_{order.side}']+=1
        for owner in RUNNERS:
            working_orders=[o for o in self.resting.values() if o.owner==owner and o.action=='OPEN']
            live_qty=sum((o.amount*o.price for o in working_orders),D(0))
            owned_cost=sum((o.amount*o.execution_price for o in self.lots.values() if o.owner==owner),D(0))
            self.exposure_peak[owner]=max(self.exposure_peak[owner],live_qty+owned_cost)
            self.max_per_grid[owner]=max(self.max_per_grid[owner],len(working_orders))
            assert self.max_per_grid[owner]<=2 and self.exposure_peak[owner]<=ALLOCATION
        self.maximum_open_entries=max(self.maximum_open_entries,sum(o.action=='OPEN' for o in self.resting.values()))

    def execute(self,order,price,evidence):
        if order.order_type=='LIMIT_MAKER':
            super().execute(order,price,evidence)
            return
        assert order.level is None and order.state=='scheduled'
        lots=[name for name,o in self.lots.items() if o.owner==order.owner]
        assert lots and sum(self.lots[name].amount for name in lots)==order.amount
        order.filled_at=self.now
        order.execution_price=price
        order.state='filled'
        order.fee_quote=order.amount*price*base.FEE
        order.fill_evidence=evidence
        order.completely_filled_event.set()
        self.fills.append(order)
        self.stats['filled_SELL_MARKET']+=1
        for name in lots:
            self.close_lot(name,order)
        self.base_cash-=order.amount
        self.quote_cash+=order.amount*price-order.fee_quote
        assert self.base_cash>=0 and self.quote_cash>=0


async def run():
    env=base.runtime(BASE)
    path=PRIOR/'multi_grid_strike.py'
    source=prior.load(path,prior.OWN_SOURCES[path.name][1])
    tree=ast.parse(source)
    env['StopExecutorAction']=NS
    base.bind([base.item(tree.body,name) for name in ('GridConfig','MultiGridStrikeConfig','MultiGridStrike')],path.name,env)
    for name in ('GridConfig','MultiGridStrikeConfig'):
        env[name].model_rebuild(_types_namespace=env)
    reference=base.candles(BASE)[0][4]
    single=await base.published_config(env,reference)
    assert single.total_amount_quote==len(RUNNERS)*ALLOCATION
    config=env['MultiGridStrikeConfig'](id='multi-grid-5981-binance-portability',
        connector_name=single.connector_name,trading_pair=single.trading_pair,total_amount_quote=single.total_amount_quote,
        leverage=single.leverage,position_mode=single.position_mode,min_spread_between_orders=single.min_spread_between_orders,
        min_order_amount_quote=single.min_order_amount_quote,max_open_orders=single.max_open_orders,
        max_orders_per_batch=single.max_orders_per_batch,order_frequency=single.order_frequency,
        activation_bounds=single.activation_bounds,keep_position=single.keep_position,triple_barrier_config=single.triple_barrier_config,
        grids=[{'grid_id':id,'start_price':single.start_price,'end_price':single.end_price,'limit_price':single.limit_price,
                'side':single.side,'amount_quote_pct':D('.5'),'enabled':True} for id in RUNNERS])
    venue=SharedSpotVenue(env,base.venue_rules(BASE)[0])
    venue.go((DAY+60)*US)
    controller=env['MultiGridStrike'](config,market_data_provider=venue)
    launch=controller.determine_executor_actions()
    specs=[action.executor_config for action in launch]
    assert [x.level_id for x in specs]==list(RUNNERS) and all(x.total_amount_quote==ALLOCATION for x in specs)
    due={}
    trackers={}
    for spec in specs:
        assert spec.connector_name=='binance' and spec.trading_pair=='ETH-USDT'
        id=spec.level_id
        venue.workers[id]=worker=env['NativeGrid'](venue,spec)
        venue.working_id=id
        await worker.validate_sufficient_balance()
        assert worker.status==base.Status.RUNNING and not worker.is_perpetual
        due[id]=DAY+61
        trackers[id]=None
    terminal=None
    for second in range(DAY+61,DAY+12*3600):
        venue.go(second*US)
        controller.executors_info=[NS(id='executor-'+id,is_active=w.status!=base.Status.TERMINATED,config=w.config)
                                   for id,w in venue.workers.items()]
        await controller.update_processed_data()
        assert len(controller.determine_executor_actions())==0
        for id,worker in venue.workers.items():
            if worker.status==base.Status.TERMINATED or second<due[id]:
                continue
            venue.working_id=id
            venue.native=worker
            was_shutting=worker.status==base.Status.SHUTTING_DOWN
            await worker.control_task()
            venue.attach_worker(id,worker)
            if worker.status==base.Status.SHUTTING_DOWN and trackers[id] is None:
                trackers[id]=second
            due[id]=second+(6 if was_shutting else 1)
        venue.mark_equity()
        if all(w.status==base.Status.TERMINATED for w in venue.workers.values()):
            terminal=second
            break
    assert terminal and set(controller._grid_executor_mapping)==set(RUNNERS)
    assert not (venue.resting or venue.events or venue.lots)
    assert all(o.state in ('filled','failed','cancelled') for o in venue.orders.values())
    assert venue.base_cash==base.RESERVE-venue.fee_base_total
    assert sum(w.realized_pnl_quote for w in venue.workers.values())==venue.net_closed
    worker_state={id:{'status':w.status.name,'close_type':w.close_type.name,
                'levels':len(w.grid_levels),'barrier_utc':base.utc(trackers[id]),'realized_usdt':w.realized_pnl_quote,
                'realized_fees_usdt':w.realized_fees_quote} for id,w in venue.workers.items()}
    assert all(v['close_type'] in ('TAKE_PROFIT','STOP_LOSS') for v in worker_state.values())
    assert all(any(t['level'].startswith(id+':') for t in venue.trades) for id in RUNNERS)
    return venue,config,specs,reference,worker_state,terminal


async def main():
    outcome=await run()
    venue,config,specs,reference,workers,terminal=outcome
    quotes=[{'id':o.id,'owner':o.owner,'state':o.state,'type':o.order_type,'side':o.side,'action':o.action,
             'submitted_us':o.sent_at,'ack_us':o.active_at,'level':o.level,'qty':o.amount,
             'price':str(o.price),'execution_price':o.execution_price,'fill_us':o.filled_at,'admission':o.admission,
             'fill_evidence':o.fill_evidence,'fee_usdt':o.fee_quote} for o in venue.orders.values()]
    result={'configured_controller':config.model_dump(mode='json'),'source_executor_configs':
            [s.model_dump(mode='json',exclude={'id'}) for s in specs],
            'causal_first_reference':reference,'workers':workers,'terminal_utc':base.utc(terminal),
            'orders':quotes,'matched_trades':venue.trades,'event_counts':venue.stats,
            'remaining_quantity':sum((x.amount for x in venue.lots.values()),D(0)),
            'remaining_orders':len(venue.resting),'maximum_open_entries':venue.maximum_open_entries,
            'peak_allocated_margin_usdt':venue.exposure_peak,'max_open_per_grid':venue.max_per_grid,
            'account_quote_final':venue.quote_cash,'account_fee_eth_start':base.RESERVE,
            'account_eth_final':venue.base_cash,'fee_eth_consumed':venue.fee_base_total,
            'gross_closed':venue.gross_closed,'net_closed':venue.net_closed,'observed_net_mark_dd':venue.mark_dd}
    name=sys.argv[1] if len(sys.argv)>1 else 'multi-actions5981.json'
    (ROOT/name).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
    print('Both source grids terminated',workers,result['terminal_utc'],len(result['matched_trades']))
    print('Ledger gross',venue.gross_closed,'net',venue.net_closed,'remaining',result['remaining_quantity'],result['remaining_orders'])


if __name__=='__main__':
    asyncio.run(main())
