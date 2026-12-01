import ast
import asyncio
import csv
import gzip
import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal as D, ROUND_DOWN
from enum import Enum
from functools import lru_cache
from hashlib import file_digest
from pathlib import Path
from types import SimpleNamespace as NS
from typing import NamedTuple, cast

import yaml

from acquire5990 import ROOT, END_TIME, START_TIME, USDT, WETH


PIN='3351adad0a09f6a57a202219d3e52fe794672421'
GATEWAY='f23e91670781fba75eb023edecaf2d992f0918aa'
DATA=ROOT.parent.parent/'round69'/'grid5978'
CEX='binance'
AMM='ethereum-mainnet'
EFEE=D('.001')
AMOUNT=D(1)
MIN=D('.01')
GAS_LIMIT=300_000
MODEL_ACK=250_000
US=10**6
W=10**18
PINS={
    'amm_arb.py':'4eed533ef678cea6c091f03e4fb26e3cbbadbd98f0013fd4cb95507ddf89a0af',
    'amm_arb_config_map.py':'3a599c4d4d69635cc63629e91b95fad8f7b96857c15eb702a512556baffa2242',
    'data_types.py':'6f0879e97dcade824cd315a2d81dd77f9511fa4815fa12ab63d6a7896d7a05f6',
    'start.py':'7f902744142ed00c8b9fa97bf5ce61d87e6c3cc940e32c1e8ddf98e42bd0f566',
    'utils.py':'7bee23ccbea90b8ab47f8a2099f857c13d3c75f4474b4466d82bc1ed119c89c6',
    'template.yml':'7ee23dc9fd99ef2176d8bacea86b57175fba8455c832b4fd0c83d9952adaa8bf',
    'gateway.py':'37acb9d7bd931b80f9a6bfced47d4620f38ac683d060f9d2305d966d462b50fd',
    'gateway_base.py':'f120162ada95e6b5df33ca22f4b7c938be26520db8522422e6ef1b81284b4262',
    'test_amm_arb_start.py':'dff0088f6c709d63fa64313b53c33fa18d2bf7c99e1d2d7c268c4a9fba107586',
    'gateway-uniswap-v217.yml':'ea9ab3089545542db942891c0700cd3cae5020f4379b77cdc032f694145cffba',
    'gw-execute-swap-v217.ts':'58ae32210a2fa640a0f14dc305b3ae5b5a758d4a9e706504eb35e23a7a054338',
    'gw-quote-swap-v217.ts':'5ab8705c7417cfa0fab2d9fd1fde4d6601038d29062a6788ec947f60661c0425',
}


def hash(path):
    with path.open('rb') as src:
        return file_digest(src,'sha256').hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def get_reserves(wire):
    return tuple(int(wire[a:a+64],16) for a in (2,66))


def pool_quotes(reserves):
    x,y=reserves
    assert 0<W<x
    buy=y*W*1000//((x-W)*997)+1
    sell=W*997*y//(1000*x+W*997)
    return D(buy)/US,D(sell)/US


def scan_chain_and_quotes():
    chain=load(ROOT/'public-univ2-chain5990.json')
    events=chain['sync_events']
    assert (chain['token0'],chain['token1'])==(WETH,USDT)
    assert all(int(a['blockNumber'],16)<=int(b['blockNumber'],16) for a,b in zip(events,events[1:]))
    hashes={(r['transactionHash'],r['logIndex']):r for r in events}
    assert len(hashes)==len(events)==1367
    for item in chain['rpc_crosscheck_logs']:
        assert hashes[item['transactionHash'],item['logIndex']]==item
    assert get_reserves(events[-1]['data'])==get_reserves(chain['last_reserves'])
    address=(DATA/'eth-spot-quotes.csv.gz')
    prior=load(DATA/'nonpine-round69-hummingbot-grid-strike-5978.json')
    maxima=[D(-1)]*2
    qualified=[]
    maxima_state=[None]*2
    sample_count=0
    first_sample=None
    cursor=0
    visible_logs=None
    current=None
    prices=pool_quotes(get_reserves(chain['first_reserves']))
    with gzip.open(address,'rt',newline='') as source:
        stream=iter(csv.DictReader(source))
        row=next(stream,None)
        for second in range(START_TIME,END_TIME):
            while cursor<len(events) and int(events[cursor]['blockTimestamp'],16)+1<=second:
                visible_logs=events[cursor]
                prices=pool_quotes(get_reserves(visible_logs['data']))
                cursor+=1
            while row and int(row['local_timestamp'])<=second*US:
                assert row['symbol']=='ETHUSDT' and row['exchange']=='binance'
                assert int(row['timestamp'])<=int(row['local_timestamp'])
                current=row
                row=next(stream,None)
            if current is None:
                continue
            if first_sample is None:
                first_sample=second
            sample_count+=1
            bid,ask=D(current['bid_price']),D(current['ask_price'])
            buy_chain,sell_chain=prices
            margins=(sell_chain/ask-1,bid/buy_chain-1)
            net_upper=((sell_chain-ask*(1+EFEE))/(ask*(1+EFEE)),(bid*(1-EFEE)-buy_chain)/buy_chain)
            for i,edge in enumerate(margins):
                if edge>maxima[i]:
                    maxima[i]=edge
                    maxima_state[i]=(second,bid,ask,buy_chain,sell_chain)
                capacity=D(current['ask_amount' if i==0 else 'bid_amount'])
                if net_upper[i]>=MIN and capacity>=AMOUNT:
                    qualified.append({'second':second,'market_1_direction':'BUY' if i==0 else 'SELL',
                                      'raw_net_before_gas':net_upper[i],'bid':bid,'ask':ask,'ask_qty':D(current['ask_amount']),
                                      'bid_qty':D(current['bid_amount']),'book_row':dict(current),
                                      'pool_buy_quote':buy_chain,'pool_sell_quote':sell_chain,'visible_sync':visible_logs})
    assert sample_count==END_TIME-first_sample and cursor+sum(int(e['blockTimestamp'],16)+1==END_TIME for e in events)==len(events)
    assert maxima[0]<MIN and maxima[1]>MIN
    return {'verified_seconds':sample_count,'first_sample_unix':first_sample,'max_gross_by_cex_side':maxima,'peak_inputs':maxima_state,'qualified_before_gas':qualified,
            'source_tape_hash':hash(address),'pricing_archive_note':prior['date_selection']}


def market_depth_at(instant):
    fname='binance-eth-20260301-book25.csv.gz'
    path=ROOT/fname
    with gzip.open(path,'rt',newline='') as source:
        row=None
        for r in csv.DictReader(source):
            if int(r['local_timestamp'])>instant:
                break
            row=r
    assert row['exchange']=='binance' and row['symbol']=='ETHUSDT'
    assert 0<=instant-int(row['local_timestamp'])<US
    left=AMOUNT
    used=[]
    for i in range(25):
        terms=D(row[f'bids[{i}].price']),D(row[f'bids[{i}].amount'])
        price,capacity=terms
        filled=min(left,capacity)
        if filled:
            used.append({'bid_price':price,'visible_size':capacity,'consumed':filled})
            left-=filled
        if not left:
            break
    assert left==0
    proceeds=sum(x['bid_price']*x['consumed'] for x in used)
    return {'snapshot':row,'fills':used,'quote_proceeds':proceeds,'receipt_us':instant,
            'source':{'sha256':hash(path),'url':'https://datasets.tardis.dev/v1/binance/book_snapshot_25/2026/03/01/ETHUSDT.csv.gz'}}


class TradeType(Enum):
    BUY=1
    SELL=2


class OrderType(Enum):
    MARKET=1


class Pair(NamedTuple):
    market: object
    trading_pair: str
    base_asset: str
    quote_asset: str


class Venue:
    def __init__(self,name,buy,sell):
        self.name=self.display_name=name
        self.buy,self.sell=buy,sell

    async def get_quote_price(self,pair,buy,amount):
        assert amount==AMOUNT
        return self.buy if buy else self.sell

    async def get_order_price(self,pair,buy,amount):
        return await self.get_quote_price(pair,buy,amount)

    def quantize_order_amount(self,pair,amount):
        return amount.quantize(D('.0001')) if self.name==CEX else amount

    def quantize_order_price(self,pair,price):
        decimal_places=D('.01') if self.name==CEX else D('.000001')
        return price.quantize(decimal_places,rounding=ROUND_DOWN)

    def get_available_balance(self,asset):
        return D(2000) if asset=='USDT' else D(2)

    def get_taker_order_type(self):
        return OrderType.MARKET


class HistoryStrategy:
    def add_markets(self,markets):
        self.active_markets=markets

    def log_with_clock(self,*_):
        pass

    def buy_with_specific_market(self,market,amount,order_type,price):
        return self.witness.place(market,True,amount,order_type,price)

    def sell_with_specific_market(self,market,amount,order_type,price):
        return self.witness.place(market,False,amount,order_type,price)


def bind(pinned,env,names):
    tree=ast.parse(pinned)
    content=[x for x in tree.body if getattr(x,'name',None) in names]
    assert len(content)==len(names)
    run=compile(ast.Module(content,type_ignores=[]),'<pinned-original>',mode='exec',flags=__import__('__future__').annotations.compiler_flag)
    exec(run,env)


def settings():
    for name,pin in PINS.items():
        assert hash(ROOT/name)==pin,name
    test=ast.parse((ROOT/'test_amm_arb_start.py').read_bytes())
    tclass=next(x for x in test.body if isinstance(x,ast.ClassDef))
    setup=next(x for x in tclass.body if getattr(x,'name',None)=='setUp')
    values={}
    for exp in setup.body:
        if isinstance(exp,ast.Assign) and isinstance(exp.targets[0],ast.Attribute):
            target=exp.targets[0]
            if target.attr=='value' and isinstance(target.value,ast.Call):
                v=exp.value.args[0] if isinstance(exp.value,ast.Call) else exp.value
                values[ast.literal_eval(target.value.args[0])]=ast.literal_eval(v)
    assert values['connector_1']=='binance' and values['connector_2']=='balancer' and values['min_profitability']=='10'
    assert values['market_1']==values['market_2']=='ETH-USDT' and values['order_amount']=='1'
    assert '"binance": None, "balancer": None' in ast.unparse(setup).replace("'",'"')
    config=yaml.safe_load((ROOT/'template.yml').read_bytes())
    assert all(config[x] is None for x in ('connector_1','connector_2','market_1','market_2','order_amount'))
    raw=(ROOT/'amm_arb_config_map.py').read_text()
    assert 'default=Decimal("1")' in raw and 'default=False' in raw
    assert yaml.safe_load((ROOT/'gateway-uniswap-v217.yml').read_bytes())['slippagePct']==2
    py=(ROOT/'gateway.py').read_text()
    assert 'slippage_pct = kwargs.get("slippage_pct")' in py and 'quote_id = kwargs.get("quote_id")' in py
    ts=(ROOT/'gw-execute-swap-v217.ts').read_text()
    assert 'swapTokensForExactTokens' in ts and 'quote.estimatedAmountIn' in ts and 'AMM_SWAP_GAS_LIMIT = 300000;' in ts
    return values


async def exercise(candidate,settlement,execution):
    signal_gas_wei=int(settlement['blocks']['24565508']['header']['baseFeePerGas'],16)+10**7
    gas_estimate=D(GAS_LIMIT)*D(signal_gas_wei)/D(W)
    signal_mark=(candidate['bid']+candidate['ask'])/2

    class RateOracle:
        @staticmethod
        def get_instance():
            return RateOracle()

        @staticmethod
        def get_pair_rate(pair):
            return {'USDT-USDT':D(1),'ETH-USDT':signal_mark}[pair]

    def fee(exchange,**params):
        percent=EFEE if exchange==CEX else D(0)
        flats=params['extra_flat_fees']
        return NS(fee_amount_in_token=lambda **p: percent*p['price']*p['order_amount']+
                  sum(f.amount*p['rate_source'].get_pair_rate(f.token+'-USDT') for f in flats))

    ns={'__name__':__name__,'Decimal':D,'Enum':Enum,'OrderType':OrderType,'TradeType':TradeType,
        'RateOracle':RateOracle,'safe_gather':asyncio.gather,'s_decimal_0':D(0),'s_decimal_zero':D(0),
        'build_trade_fee':fee,'MarketTradingPairTuple':Pair,'StrategyPyBase':HistoryStrategy,'cast':cast,
        'Callable':__import__('typing').Callable,'dataclass':dataclass,'field':field,'asyncio':asyncio,'logging':logging,
        'lru_cache':lru_cache,'amm_logger':None,'arbprop_logger':None,
        'AllConnectorSettings':NS(get_gateway_amm_connector_names=lambda:[AMM])}
    for name,names in [('data_types.py',('ArbProposal','ArbProposalSide')),('utils.py',('create_arb_proposals','TradeDirection')),
                       ('amm_arb.py',('AmmArbStrategy',)),('start.py',('start',))]:
        bind((ROOT/name).read_bytes(),ns,names)
    m1=Venue(CEX,candidate['ask'],candidate['bid'])
    m2=Venue(AMM,candidate['pool_buy_quote'],candidate['pool_sell_quote'])
    m2.network_transaction_fee=NS(token='ETH',amount=gas_estimate)
    params={'connector_1':CEX,'connector_2':AMM,'market_1':'ETH-USDT','market_2':'WETH-USDT',
            'order_amount':AMOUNT,'min_profitability':D(1),'market_1_slippage_buffer':D(0),'market_2_slippage_buffer':D(1),
            'concurrent_orders_submission':False,'rate_oracle_enabled':True,'quote_conversion_rate':D(1),
            'gas_token':'ETH','gas_price':D(2000)}
    ns['amm_arb_config_map']={k:NS(value=v) for k,v in params.items()}
    calls=[]

    async def init(markets):
        calls.extend(markets)

    app=NS(initialize_markets=init,markets={CEX:m1,AMM:m2})
    await ns['start'](app)
    strategy=app.strategy
    assert calls==[(CEX,['ETH-USDT']),(AMM,['WETH-USDT'])]
    strategy.current_timestamp=candidate['second']
    strategy._last_no_arb_reported=candidate['second']
    ledger=[]

    def place(market,buy,amount,order_type,tracking_price):
        assert order_type is OrderType.MARKET and amount==1
        oid=f'diagnostic-leg-{len(ledger)+1}'
        is_chain=market.market.name==AMM
        if is_chain:
            assert buy and not ledger
            ledger.append({'order':oid,'submitted_us':candidate['second']*US+MODEL_ACK,'venue':AMM,
                           'tracked_limit':tracking_price,'economic_cash_usdt':-execution['base_purchase_USDT'],
                           'asset_movement':AMOUNT,'receipt_us':execution['onchain_model_confirmation_us']})
        else:
            assert not buy and len(ledger)==1 and ledger[0]['completed']
            ledger.append({'order':oid,'venue':CEX,'submitted_us':ledger[0]['receipt_us'],
                           'tracked_market_price_argument':tracking_price,'economic_cash_usdt':execution['quote_proceeds'],
                           'asset_movement':-AMOUNT,'receipt_us':execution['receipt_us']})

        async def complete():
            ledger[-1]['completed']=True
            strategy.set_order_completed(oid)

        asyncio.create_task(complete())
        return oid

    strategy.witness=NS(place=place)
    await asyncio.wait_for(strategy.main(),timeout=4)
    assert len(ledger)==2 and all(row['completed'] for row in ledger)
    both={f'cex_{"buy" if p.first_side.is_buy else "sell"}':p.profit_pct(rate_source=strategy.rate_source,account_for_fee=True)
          for p in strategy._all_arb_proposals}
    assert both['cex_sell']>=MIN and both['cex_buy']<MIN
    assert ledger[0]['tracked_limit']<execution['base_purchase_USDT']<=execution['gateway_max_in_USDT']
    return {'parameters':params,'accepted_net_edges':both,'causal_fee_estimate_ETH':gas_estimate,'native_sequential_proxy_ledger':ledger}


async def main():
    auth=settings()
    scan=scan_chain_and_quotes()
    selected=scan['qualified_before_gas'][0]
    assert selected['second']==1772403188 and selected['market_1_direction']=='SELL'
    settle=load(ROOT/'settlement-inputs5990.json')
    start,next_block=(settle['blocks'][str(x)] for x in (24565508,24565509))
    assert int(start['header']['timestamp'],16)<selected['second']<int(next_block['header']['timestamp'],16)
    assert next_block['header']['parentHash']==start['header']['hash']
    assert int(next_block['header']['gasUsed'],16)+GAS_LIMIT<int(next_block['header']['gasLimit'],16)
    snapshot_price,purchase=(D(x['router_exact_out_words'][2])/US for x in (start,next_block))
    assert snapshot_price==selected['pool_buy_quote']==D('1933.067921')
    assert purchase==D('1964.167661')
    gateway_max=(snapshot_price*D('1.02')).quantize(D('.000001'),rounding=ROUND_DOWN)
    assert purchase<=gateway_max
    arrival=(int(next_block['header']['timestamp'],16)+1)*US
    execution=market_depth_at(arrival+MODEL_ACK)
    execution.update(base_purchase_USDT=purchase,gateway_max_in_USDT=gateway_max,onchain_model_confirmation_us=arrival)
    native=await exercise(selected,settle,execution)
    captured_gas_price=int(settle['repricing_transaction']['effectiveGasPrice'],16)
    gas_wei=GAS_LIMIT*captured_gas_price
    gas_eth=D(gas_wei)/D(W)
    gas_usdt=gas_eth*execution['quote_proceeds']
    cex_fee=execution['quote_proceeds']*EFEE
    gross=execution['quote_proceeds']-purchase
    result={'authored_startup_mock':auth,'archival_scan':scan,'chosen_first_candidate':selected,'execution_depth':execution,
            'chain_settlement_evidence':settle,'native_runner':native,'costs':{'gross_after_lp_swap_effect':gross,
             'cex_fee_USDT':cex_fee,'modeled_gas_use_cap':GAS_LIMIT,'same_block_observed_gas_rate_wei':captured_gas_price,
             'modeled_upper_gas_ETH':gas_eth,'modeled_upper_gas_USDT':gas_usdt,'net_before_gas_USDT':gross-cex_fee,
             'net_at_gas_cap_USDT':gross-cex_fee-gas_usdt},'source_receipts':PINS}
    assert gross>0 and gross-cex_fee<0
    fname=__import__('sys').argv[1] if len(__import__('sys').argv)>1 else 'amm-action5990.json'
    (ROOT/fname).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf8')
    print('Selected native sequential: ',native['native_sequential_proxy_ledger'])
    print('Costs',result['costs'])


if __name__=='__main__':
    asyncio.run(main())
