from argparse import ArgumentParser
import asyncio
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from hashlib import file_digest
from io import TextIOWrapper
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
R95=ROOT.parents[1]/'round95/ai5962'
R72=ROOT.parents[1]/'round72/ai5962'
sys.path.insert(0,str(R95))
from verify_ai5962_gate import method, default
sys.path.pop(0)
D=Decimal
SEED=D('400')
STEP=D('.001')
MIN=D('100')
SHORT='SELL'
LONG='BUY'
DIR=NS(BUY=LONG, SELL=SHORT)
MARKET='MARKET'
ORDER=NS(MARKET=MARKET,LIMIT='LIMIT',LIMIT_MAKER='LIMIT_MAKER')
CLOSE=NS(STOP_LOSS='STOP_LOSS',FAILED='FAILED',POSITION_HOLD='POSITION_HOLD')
STATUS=NS(RUNNING='RUNNING',SHUTTING_DOWN='SHUTTING_DOWN')
ACTION=NS(OPEN='OPEN',CLOSE='CLOSE')
PRICE=NS(BestBid='BestBid',BestAsk='BestAsk',MidPrice='MidPrice')
BINANCE_FEES='https://www.binance.com/en-PH/support/faq/detail/360033544231'
SOURCE='https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/directional_trading/ai_livestream.py'
QA='BTCUSDT-aggTrades-2025-03-07.zip'
TAPE_ID='7837256f8dca01a9f2a9f0cf0ee8d435956294c462bdedd6a77c36dd15255a5b'
BASE_MAIN_FEE=D('.0005')


def digest(path):
    with path.open('rb') as h:return file_digest(h,'sha256').hexdigest()


def iso(ms):return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat()


def funding():
    p=ROOT/'BTCUSDT-fundingRate-2025-03.zip'
    assert p.with_suffix('.zip.CHECKSUM').read_text().split()[0]==digest(p)
    with ZipFile(p) as z, z.open(z.namelist()[0]) as f:
        rows=list(csv.DictReader(TextIOWrapper(f)))
    return {int(x['calc_time']):D(x['last_funding_rate']) for x in rows}


@dataclass(frozen=True)
class Print:
    ms:int
    price:D
    size:D
    maker_buy:bool
    id:str

    def as_receipt(self):
        return {'utc':iso(self.ms),'time_ms':self.ms,'agg_trade_id':self.id,
                'price':self.price,'recorded_size_btc':self.size,'is_buyer_maker':self.maker_buy}


def research_input():
    case=R95/'ai5962-march-2025-replay.json'
    assert digest(case)=='d4f8967db46ab59a9594992ba25afac3df0c791d681ad4cbac90de69b6caf220'
    data=json.loads(case.read_bytes())
    rows=[r for session in data['sessions'] for r in session['first_exact_checks_from_expanding'] if r['signal']==-1]
    assert len(rows)==2 and all(x['direct_all_rows_prediction_check'] for x in rows)
    tape=R95/QA
    assert digest(tape)==TAPE_ID==tape.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    counters={1000*q['observed_epoch']:[] for q in rows}
    start,end=min(counters)-20_000,max(counters)+10_000
    with ZipFile(tape) as z, z.open(z.namelist()[0]) as raw:
        for r in csv.DictReader(TextIOWrapper(raw)):
            n=int(r['transact_time'])
            if n<start:continue
            if n>=end:break
            for t in counters:
                if t-20_000<=n<t+10_000:
                    counters[t].append(Print(n,D(r['price']),D(r['quantity']),r['is_buyer_maker']=='true',r['agg_trade_id']))
    for v in counters.values():
        assert v and all((a.ms,int(a.id))<(b.ms,int(b.id)) for a,b in zip(v,v[1:]))
        assert all(x.size/STEP==(x.size/STEP).to_integral_value() for x in v)
        assert any(x.size==STEP for x in v) and any(x.size==2*STEP for x in v)
    return rows,counters


def source_config(message, midpoint, amount, timestamp):
    shared=R72/'directional_trading_controller_base.py'; specific=R72/'ai_livestream.py'; bar=R72/'data_types.py'
    expected={'position_executor.py':'09aef3092e616822568272e2b75181267913240398779f4cf57791cddae60c09',
              'exchange_py_base.py':'f566952170cce7dd3305d7e5f218d32c512bba4adba52b7c2b82e021d59501e9'}
    for f,sha in expected.items():assert digest(R95/f)==sha
    common='DirectionalTradingControllerConfigBase'
    ns={'Decimal':D}; values={k:default(shared,common,k,ns) for k in ('stop_loss','take_profit','time_limit','leverage','connector_name','max_executors_per_side','cooldown_time')}
    assert values=={'stop_loss':D('.03'),'take_profit':D('.02'),'time_limit':2700,'leverage':20,'connector_name':'binance_perpetual','max_executors_per_side':2,'cooldown_time':300}
    barrier_cfg=method(shared,common,'triple_barrier_config',{'TripleBarrierConfig':NS,'OrderType':ORDER})
    base=barrier_cfg.fget(NS(**values,trailing_stop=None,take_profit_order_type=ORDER.LIMIT))
    adjust=method(bar,'TripleBarrierConfig','new_instance_with_adjusted_volatility',{'Decimal':D,'TripleBarrierConfig':NS})
    base.new_instance_with_adjusted_volatility=lambda volatility_factor:adjust(base,volatility_factor)
    listener=method(specific,'AILivestreamController','_handle_ml_signal',{})
    make_executor=method(specific,'AILivestreamController','get_executor_config',{'PositionExecutorConfig':NS})
    proposal=method(shared,'DirectionalTradingControllerBase','create_actions_proposal',{'PriceType':PRICE,'TradeType':DIR,'Decimal':D,'CreateExecutorAction':NS})
    cfg=NS(**values,trading_pair='BTC-USDT',total_amount_quote=amount,triple_barrier_config=base,short_threshold=.5,long_threshold=.5,id='scratch-model')
    clock=NS(time=lambda:timestamp/1000,get_price_by_type=lambda *_:midpoint)
    can=method(shared,'DirectionalTradingControllerBase','can_create_executor',{'TradeType':DIR})
    st=NS(config=cfg,market_data_provider=clock,processed_data={},executors_info=[],filter_executors=lambda executors,filter_func:list(filter(filter_func,executors)))
    st.can_create_executor=lambda sig:can(st,sig)
    st.get_executor_config=lambda trade_type,price,lot:make_executor(st,trade_type,price,lot)
    listener(st,{'probabilities':message['probabilities'],'target_pct':message['target_pct']},'hbot/predictions/btc_usdt/ML_SIGNALS')
    action,=proposal(st)
    assert st.processed_data['signal']==-1 and action.executor_config.side==SHORT
    action.executor_config.id='local-reconstructed-executor'
    return action.executor_config


def admit(px, qty):
    successes=[]; errors=[]
    create=method(R95/'exchange_py_base.py','ExchangePyBase','_create_order',{'OrderType':ORDER,'s_decimal_0':D(0)})
    async def record(order,**kwargs):successes.append(order)
    g=NS(_trading_rules={'BTC-USDT':NS(min_notional_size=MIN,min_order_size=STEP)},
         quantize_order_amount=lambda trading_pair,amount:amount//STEP*STEP,
         _order_tracker=NS(active_orders={'historical':'local-placement-record'}),
         get_price=lambda *_:px,supported_order_types=lambda:[MARKET],start_tracking_order=lambda **kwargs:None,
         _place_order_and_process_update=record,_update_order_after_failure=lambda **kwargs:errors.append(str(kwargs['exception'])))
    asyncio.run(create(g,SHORT,'historical','BTC-USDT',qty,MARKET))
    assert successes and not errors


def source_executor(config,qty,entry,ask,stop_ms,fees,fill=None):
    e=R95/'position_executor.py'; namespace={'Decimal':D,'RunnableStatus':STATUS,'CloseType':CLOSE,'OrderType':ORDER,'TradeType':DIR,'PriceType':PRICE,'PositionAction':ACTION,'TrackedOrder':NS,'PositionMode':NS(ONEWAY='ONEWAY')}
    methods={k:method(e,'PositionExecutor',k,namespace.copy()) for k in ('control_barriers','control_stop_loss','control_time_limit','control_trailing_stop','control_take_profit','place_close_order_and_cancel_open_orders','close_price','close_order_side','close_position_action','current_market_price','entry_price','trade_pnl_pct','trade_pnl_quote','get_net_pnl_quote','get_cum_fees_quote','get_net_pnl_pct','end_time','is_expired','open_filled_amount_quote','amount_to_close')}
    class Stub:
        def __init__(self):
            self.config=config
            self.trading_rules=NS(min_order_size=STEP,min_notional_size=MIN)
            self._strategy=NS(current_timestamp=stop_ms/1000)
            self._open_order=NS(is_done=True,is_filled=True,average_executed_price=entry,cum_fees_quote=fees[0])
            self.open_filled_amount=qty
            self.close_filled_amount=qty if fill is not None else D(0)
            self._close_order=NS(is_done=True,average_executed_price=fill,cum_fees_quote=fees[1]) if fill is not None else None
            self._take_profit_limit_order=None
            self._status=STATUS.RUNNING
            self.close_type=None
            self.is_perpetual=True
            self.connectors={config.connector_name:NS(position_mode='HEDGE')}
        def get_price(self,connector,pair,price_type):
            assert price_type==PRICE.BestAsk
            return ask
        def cancel_open_orders(self):
            return None
        def place_order(self,**kw):
            assert kw['side']==LONG and kw['position_action']==ACTION.CLOSE and kw['order_type']==MARKET
            assert kw['amount']==qty
            orders.append(kw); return 'model-close '
        @property
        def status(self):return self._status
        @property
        def net_pnl_quote(self):return self.get_net_pnl_quote()
        @property
        def net_pnl_pct(self):return self.get_net_pnl_pct()
        @property
        def cum_fees_quote(self):return self.get_cum_fees_quote()
        def logger(self):return NS(debug=lambda *_:None)
    for k,v in methods.items():setattr(Stub,k,v)
    orders=[]
    z=Stub()
    if fill is not None:
        return z.get_net_pnl_quote()
    old=z.net_pnl_pct
    z.control_barriers()
    assert z.close_type==CLOSE.STOP_LOSS and z.status==STATUS.SHUTTING_DOWN and len(orders)==1
    assert z._take_profit_limit_order is None
    return old


def run(message,rows,fees,offset,funding_clocks):
    received=1000*message['observed_epoch']; t=received+offset
    prior_b=next(r for r in reversed(rows) if r.ms<t and r.maker_buy)
    prior_a=next(r for r in reversed(rows) if r.ms<t and not r.maker_buy)
    assert max(t-prior_b.ms,t-prior_a.ms)<2000
    midpoint=(prior_b.price+prior_a.price)/2
    config=source_config(message,midpoint,SEED,t)
    size=config.amount//STEP*STEP
    assert size==D('.002') and size*midpoint>=MIN
    admit(midpoint,config.amount)
    op=next(r for r in rows if r.ms>t and r.maker_buy and r.size>=size)
    check=(op.ms//1000+1)*1000
    prior_ask=next(r for r in reversed(rows) if r.ms<check and not r.maker_buy)
    assert check-prior_ask.ms<2000
    ex=next(r for r in rows if r.ms>check and not r.maker_buy and r.size>=size)
    assert len({prior_b.id,op.id,ex.id})==3 and size*ex.price>=MIN
    assert not any(op.ms<=s<=ex.ms for s in funding_clocks)
    ofee=op.price*size*fees; cfee=ex.price*size*fees
    marked_pct=source_executor(config,size,op.price,prior_ask.price,check,(ofee,0))
    net_native=source_executor(config,size,op.price,prior_ask.price,check,(ofee,cfee),ex.price)
    gross=(op.price-ex.price)*size; net=gross-ofee-cfee
    assert abs(net_native-net)<D('1e-25')
    assert ex.ms<config.timestamp*1000+2700*1000 and ex.ms-op.ms<4000
    return {'callback_ms':received,'callback_utc':iso(received),'reconstructed_source_short_probability':message['probabilities'][0],
            'native_target_pct_input':message['target_pct'],'submit_clock_ms':t,'submit_utc':iso(t),
            'model_entry_midpoint':midpoint,'sizing_preceding_sell':prior_b.as_receipt(),'sizing_preceding_buy':prior_a.as_receipt(),
            'source_unrounded_quantity':config.amount,'base_size':size,'market_entry':op.as_receipt(),
            'executor_stop_decision_ms':check,'executor_stop_decision_utc':iso(check),'prior_ask_proxy':prior_ask.as_receipt(),
            'pre_exit_net_pnl_percent_fraction':marked_pct,'source_scaled_stop_fraction':config.triple_barrier_config.stop_loss,
            'source_scaled_target_fraction':config.triple_barrier_config.take_profit,'close_reason':'STOP_LOSS','market_exit':ex.as_receipt(),
            'observed_open_duration_ms':ex.ms-op.ms,'model_gross':gross,'model_open_fee':ofee,'model_close_fee':cfee,'model_net':net,
            'actual_funding_boundary_between_modelled_fills':False,'model_unsettled_amount_btc':D(0)}


def equity(rows,col):
    value=SEED;peak=value;dd=D(0);path=[value]
    for row in rows:
        value+=row[col];peak=max(peak,value);dd=max(dd,peak-value);path.append(value)
    return path,dd


def main():
    cli=ArgumentParser();cli.add_argument('--output',type=Path,default=ROOT/'nonpine-round99-hummingbot-ai-livestream-5962-signed.json');a=cli.parse_args()
    choices,archives=research_input(); times=funding()
    cur=json.loads((ROOT/'btc-exchangeinfo-current.json').read_bytes()); x=next(s for s in cur['symbols'] if s['symbol']=='BTCUSDT')
    lot_rules=[f for f in x['filters'] if f['filterType'] in ('LOT_SIZE','MARKET_LOT_SIZE')]
    assert len(lot_rules)==2 and all(D(r['stepSize'])==STEP and D(r['minQty'])==STEP for r in lot_rules)
    utils=ROOT/'binance_perpetual_utils.py'; assert digest(utils)=='edeccb992fa6f33ec6665760c55cde007afa512d1df3fbf6bc2ef038ce13f941'
    assert 'taker_percent_fee_decimal=Decimal("0.0004")' in utils.read_text(encoding='utf-8')
    def run_model(rate,offset):return [run(c,archives[c['observed_epoch']*1000],rate,offset,times) for c in choices]
    rows=run_model(BASE_MAIN_FEE,1000)
    assert all(D(50)/r['model_entry_midpoint']<STEP for r in rows)
    assert rows[1]['callback_ms']>rows[0]['market_exit']['time_ms']+300_000
    assert len({r[f]['agg_trade_id'] for r in rows for f in ('market_entry','market_exit')})==4
    gross=sum(r['model_gross'] for r in rows); net=sum(r['model_net'] for r in rows)
    fees=sum(r['model_open_fee']+r['model_close_fee'] for r in rows)
    assert gross==D('.0046') and net==D('-.3518527') and fees==D('.3564527')
    geq,gdd=equity(rows,'model_gross'); neq,ndd=equity(rows,'model_net')
    checks={}
    for label,rate,offset in [('native_fee_fallback_4bp',D('.0004'),1000),('zero_second_submit_control',BASE_MAIN_FEE,0),('two_second_submit_control',BASE_MAIN_FEE,2000)]:
        other=run_model(rate,offset)
        checks[label]={'summed_model_gross':sum(r['model_gross'] for r in other),'model_fee_sum':sum(r['model_open_fee']+r['model_close_fee'] for r in other),
                       'summed_model_net':sum(r['model_net'] for r in other),'closed_positions':len(other),
                       'model_entry_exit_aggregate_ids':[[r['market_entry']['agg_trade_id'],r['market_exit']['agg_trade_id']] for r in other]}
    ref='https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/'+QA
    stats={'id':5962,'source':SOURCE,'source_sha256':digest(R72/'ai_livestream.py'),'group':'Hummingbot · configured BTC sizing signed-print replay',
       'period':'2025-03-07 two exact BTC callback windows UTC','market':'BTCUSDT','interval':'1s','archive_interval':'1s spot candles and signed USD-M futures aggregates',
       'currency':'USDT','quote_currency':'USDT','market_data':'Official Binance USD-M signed prints; same-direction future tape-size witnesses, missing contemporaneous BBO.',
       'exit':'Pinned fee-inclusive stop-loss control then first same-side aggregate market proxy; no account.',
       'trades':len(rows),'unsettled':0,'execution':0,'gross_wins':sum(r['model_gross']>0 for r in rows),
       'fee_wins':sum(r['model_net']>0 for r in rows),'net_wins':sum(r['model_net']>0 for r in rows),
       'gross':float(gross),'after_fees':float(net),'fees':float(fees),'funding':0,'net':float(net),'gross_dd':float(gdd),'fee_dd':float(ndd),'net_dd':float(ndd),'net_dd_pct':float(ndd/SEED)}
    out={'schema_version':1,'strategy_id':5962,'coverage':[[5962,'Tested · BTC configured sizing and signed-print modeled exits',
        'Exact rebuilt publisher callbacks, pinned controller sizing with configured 400 USDT quote, native volatility-adjusted stop and fee calculation, and sufficient observed directional futures prints support two closed modeled BTC paths. Regular 5bp cost sensitivity and 4bp connector fallback both lose. Original deployed model and contemporaneous BBO unavailable.']],
        'results':[stats],'scope':'Two source-confirmed research callback episodes, no autonomous candidate search and no account. Source’s exact persisted model, real broker receipt and complete historical bot latency are not recovered.',
        'configuration':{'explicit_changes':{'trading_pair':'BTC-USDT','total_amount_quote_usdt':SEED},'nominal_account_start_usdt':SEED,
             'inherited_leverage':20,'inherited_slots_per_side':2,'inherited_cooldown_seconds':300,'inherited_time_limit_seconds':2700,
             'sizing_step_btc':STEP,'historical_minimum_notional_usdt':MIN,
             'step_scope':'Current first-party rule plus contemporaneous observed exact executed .001/.002 BTC quantity-grid support. No March 2025 exchangeInfo snapshot was found.'},
        'execution_basis':{'submit':'First one-second tick after marker; midpoint of most recent strictly preceding observed signed buy and sell prints for source sizing.',
            'fills':'First strictly later aggressive sell/buy print for entry/exit whose recorded size covers the entire lot. An observed historical trade is a replay proxy and does not guarantee matching for our counterfactual.',
            'barrier_clock':'Next one-second tick after entry; ask proxy is most recent strictly earlier BUY-aggressor print. The native position executor calculates fee-inclusive return using that modeled ask. Native first stop branch cancels before the profit limit is created.',
            'fees':'Market orders assumed at publicly documented regular USD-M 5 bps each side. The exact historic account commission schedule is unavailable. Hummingbot reads exchange commission records on live fills; unmodified connector fallback 4 bps also applied in a separate control.',
            'funding':'Official archive establishes no accrual timestamp between either input and close. No impact or additional slippage surcharge, already poor after stated fees.',
            'drawdown':'Realized equity from configured 400 USDT. No full intraposition or portfolio marked drawdown claimed.'},
        'issuer_source_receipts':{'input_callback_report_sha256':digest(R95/'ai5962-march-2025-replay.json'),'signed_aggregate_url':ref,'signed_aggregate_sha256':TAPE_ID,
            'funding_archive_sha256':digest(ROOT/'BTCUSDT-fundingRate-2025-03.zip'),
            'references':[BINANCE_FEES,'https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9','https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc']},
        'execution_ledger':rows,'gross_closed_equity':geq,'net_closed_equity':neq,'independent_sensitivities':checks}
    a.output.write_bytes((json.dumps(out,indent=2,ensure_ascii=False,default=str)+'\n').encode())
    print(a.output.name,digest(a.output),stats,flush=True)


if __name__=='__main__':main()

