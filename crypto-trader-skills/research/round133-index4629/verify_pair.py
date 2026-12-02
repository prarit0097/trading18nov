from argparse import ArgumentParser
import ast
from bisect import bisect_right
from datetime import UTC,datetime
from decimal import Decimal, ROUND_DOWN
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import csv,gzip,io,json
import time
import re
from bs4 import BeautifulSoup

ap=ArgumentParser()
ap.add_argument('research',type=Path)
ap.add_argument('quotes',type=Path)
ap.add_argument('filters',type=Path)
ap.add_argument('native_report',type=Path)
ap.add_argument('venue_docs',type=Path)
args=ap.parse_args()

here=Path(__file__).resolve().parent
spec=spec_from_file_location('frozen_4629',args.research/'round92-4629/verify4629.py')
old=module_from_spec(spec)
spec.loader.exec_module(old)
code,defaults=old.read_source(args.quotes/'source4629.md')
authored_md=(args.quotes/'source4629.md').read_text(encoding='utf-8')
authored_body=re.search(r"`{3} python\s+([\s\S]+?)\n`{3}",authored_md)[1].strip()
assert old.digest(authored_body.encode())==old.CODE_SHA
repaired_body='import json\n'+authored_body
original_ast=ast.parse(authored_body)
repaired_ast=ast.parse(repaired_body)
assert ast.dump(repaired_ast.body[0])==ast.dump(ast.parse('import json').body[0])
assert [ast.dump(node) for node in original_ast.body]==[ast.dump(node) for node in repaired_ast.body[1:]]
repaired=compile(repaired_ast,'pinned FMZ #4629 plus import json','exec')
window_start=old.START+old.FIVE_SEC
window_end=old.START+2*60*60*1_000_000
quote_folder=args.quotes/'extended-quotes'
raw=(quote_folder/'archive-quotes-manifest.json').read_bytes()
manifest_digest=old.digest(raw)
assert manifest_digest=='d57932b126418588688b99d3bbc990e21f103c7e74272c398e72e5ab8b3254cb'
manifest=json.loads(raw)
tapes={}
clocks={}
for asset in ('BTC','ETH'):
    receipt=manifest[asset]
    raw=(quote_folder/(asset+'.csv')).read_bytes()
    assert old.digest(raw)==receipt['bounded_slice_sha256']
    rows=list(csv.DictReader(io.StringIO(raw.decode())))
    assert len(rows)==receipt['rows']
    timestamps=[int(row['local_timestamp']) for row in rows]
    assert timestamps==sorted(timestamps)
    assert all(int(r['timestamp'])<=stamp and Decimal(r['ask_price'])>Decimal(r['bid_price'])>0
               for r,stamp in zip(rows,timestamps,strict=True))
    tapes[asset]=rows
    clocks[asset]=timestamps

archives=[
 ('20211014214606','5ddf57c2d2693b18acb4bf3000d7cf917e35e28cf5807e38abe5e278814fee2b'),
 ('20211113214732','6fb38da3c0b67dd8042f5f938c5b5a83a5a2d26a8555dd9543c873b2d0408985'),
]
catalogues=[]
for stamp,digest in archives:
    raw=(args.filters/f'exchangeInfo-{stamp}.body').read_bytes()
    assert old.digest(raw)==digest,(stamp,old.digest(raw))
    expand=gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw
    capture=json.loads(expand)
    rows={r['symbol'][:3]:r for r in capture['symbols'] if r['symbol'] in ('BTCUSDT','ETHUSDT')}
    assert set(rows)=={'BTC','ETH'}
    for asset,rule in rows.items():
        filters=rule['filters']
        assert filters[0]['filterType']=='PRICE_FILTER' and filters[0]['tickSize']=='0.01',(asset,filters[0])
        assert filters[1]['filterType']=='LOT_SIZE' and filters[1]['minQty']==filters[1]['stepSize']=='0.001'
    catalogues.append(rows)

venue_bytes=args.venue_docs.read_bytes()
venue_digest=old.digest(venue_bytes)
assert venue_digest=='c5517aeb999a9e40a2066696c64cfbb2dd6a2fb9dd4de819ecd15ce070e230ad'
venue=BeautifulSoup(venue_bytes,'html.parser')
def section(section_id):
    start=venue.find(id=section_id)
    parts=[]
    for el in start.next_siblings:
        if el.name in ('h1','h2'):
            break
        if el.name:
            parts.append(el.get_text(' ',strip=True))
    return ' '.join(parts)
account_doc=section('account-information-v2-user_data')
position_doc=section('position-information-v2-user_data')
leverage_doc=section('change-initial-leverage-trade')
assert all(f'"{k}"' in account_doc for k in ('assets','positions','totalMarginBalance','totalWalletBalance','totalInitialMargin','totalMaintMargin','totalUnrealizedProfit'))
assert all(f'"{k}"' in position_doc for k in ('entryPrice','marginType','liquidationPrice','positionAmt','symbol','unRealizedProfit','positionSide'))
assert '"BOTH"' in position_doc and 'GET /fapi/v2/positionRisk' in position_doc
assert 'POST /fapi/v1/leverage' in leverage_doc and '1 to 125' in leverage_doc

class FrozenEnd(Exception):
    pass

class Host(old.Runtime):
    def __init__(self, trade_symbols, host_json, script=code, listed_zero_positions=False):
        self.pull_times=[]
        self.status_count=0
        self.margin_requests=[]
        self.checks=[]
        self.now=window_start
        self.order_count=0
        self.profit_logs=[]
        self.zero_position_rows=listed_zero_positions
        self.position_calls=0
        self.raw_position_calls=0
        super().__init__(script,{**defaults,'TradeSymbols':trade_symbols})
        if host_json:
            self.scope['json']=json
        self.scope.update({
            'Sleep':self.sleep,'_D':self.timestamp,'LogStatus':self.log_status,
            'SetErrorFilter':lambda _:None,'LogProfit':lambda *args:self.profit_logs.append(args),
        })
        self.scope['exchange'].SetMarginLevel=self.margin_requests.append
        self.scope['exchange'].GetRawJSON=self.raw_position
        self.set_clock(window_start)

    def stub_import(self,name,*a,**kw):
        if name=='_strptime':
            return __import__(name,*a,**kw)
        if name=='json':
            return json
        if name=='time':
            from types import SimpleNamespace
            return SimpleNamespace(time=lambda:self.now/1_000_000,mktime=lambda tm:datetime(*tm[:6],tzinfo=UTC).timestamp(),
                                   strptime=time.strptime)
        return super().stub_import(name,*a,**kw)

    def local_market(self,url):
        if url.endswith('/exchangeInfo'):
            from types import SimpleNamespace
            return SimpleNamespace(json=lambda:list_in_symbols(catalogues[0]))
        assert url.endswith('/ticker/bookTicker')
        self.pull_times.append(self.now)
        return super().local_market(url)

    def account(self):
        account=super().account()
        account['Info']['assets']=[dict(asset='USDT',initialMargin='0',maintMargin='0',marginBalance='1000',
            maxWithdrawAmount='1000',openOrderInitialMargin='0',positionInitialMargin='0',
            unrealizedProfit='0',walletBalance='1000')]
        if self.zero_position_rows:
            account['Info']['positions']=[
                dict(symbol=asset+'USDT',positionSide='BOTH',positionAmt='0.000',initialMargin='0',maintMargin='0',
                     unrealizedProfit='0',positionInitialMargin='0',leverage='20') for asset in self.symbols
            ]
        return account

    def get_position(self):
        self.position_calls+=1
        return []

    def raw_position(self):
        self.raw_position_calls+=1
        rows=[
            dict(symbol=asset+'USDT',positionSide='BOTH',entryPrice='0',positionAmt='0.000',
                 unRealizedProfit='0',liquidationPrice='0',marginType='cross')
            for asset in self.symbols
        ] if self.zero_position_rows else []
        return json.dumps(rows)

    def record_intent(self,*a):
        self.order_count+=1
        raise AssertionError(f'Unexpected {a[:4]} call in zero-order model')

    def timestamp(self):
        return datetime.fromtimestamp(self.now/1_000_000,UTC).strftime('%Y-%m-%d %H:%M:%S')

    def set_clock(self,clock):
        self.now=clock
        for asset,w in tapes.items():
            i=bisect_right(clocks[asset],clock)-1
            assert i>=0
            r=w[i]
            self.snapshot[asset]=dict(symbol=r['symbol'],bidPrice=r['bid_price'],askPrice=r['ask_price'])

    def log_status(self,status):
        assert 'Version:0.0.1' in status
        self.status_count+=1

    def sleep(self,ms):
        assert ms==5000
        assert set(self.scope['assets'])=={'BTC','ETH','USDT'}
        assert self.scope['assets']['USDT']['margin_balance']==1000
        for asset in ('BTC','ETH'):
            state=self.scope['assets'][asset]
            assert state['amount']==0
            target=-defaults['TradeValue']*old.truncate(state['btc_diff']/0.01,3)
            assert -defaults['DeviateValue']<target<defaults['DeviateValue']
            self.checks.append((self.now,asset,target))
        self.sleeps.append(ms)
        if self.now==window_end:
            raise FrozenEnd()
        self.set_clock(self.now+ms*1000)

def list_in_symbols(data):
    return {'symbols':list(data.values())}

def terminal_boundary(symbols,with_json,expected_error,expected_name):
    host=Host(symbols,with_json)
    try:
        host.call('main')
    except expected_error as exc:
        failure=exc.name if isinstance(exc,NameError) else exc.args[0]
        assert failure==expected_name
        assert host.order_count==host.status_count==0
        return {'error_type':type(exc).__name__,'error_name':failure,'completed_market_calls':len(host.pull_times),'order_dispatches':0}
    raise AssertionError('expected startup boundary')

def complete(host):
    try:
        host.call('main')
    except FrozenEnd:
        pass
    else:
        raise AssertionError('full source loop returned unexpectedly')
    assert host.pull_times==list(range(window_start,window_end+1,old.FIVE_SEC))
    assert host.margin_requests==[20] and host.order_count==0 and len(host.orders)==0
    assert host.status_count==2*len(host.pull_times)==len(host.checks)
    assert host.position_calls==host.raw_position_calls==len(host.pull_times)
    assert all(args[0]==0 for args in host.profit_logs)
    return host

pair=complete(Host('BTC,ETH',True))
repaired_empty=complete(Host('BTC,ETH',False,repaired))
repaired_zeros=complete(Host('BTC,ETH',False,repaired,listed_zero_positions=True))
assert repaired_empty.checks==repaired_zeros.checks==pair.checks

def decimal_target(quote_clocks):
    four=Decimal('.0001')
    alpha=Decimal('.001')
    midpoint=lambda row: Decimal(row['bid_price'])+Decimal(row['ask_price'])
    state={}
    out=[]
    for clock in quote_clocks:
        btc,eth=(tapes[a][bisect_right(clocks[a],clock)-1] for a in ('BTC','ETH'))
        rates={'BTC':Decimal(1),'ETH':midpoint(eth)/midpoint(btc)}
        if not state:
            state=rates.copy()
        for asset in rates:
            state[asset]=state[asset]*(1-alpha)+rates[asset]*alpha
        changes={a:(rates[a]/state[a]).quantize(four,ROUND_DOWN) for a in rates}
        index=(sum(changes.values())/2).quantize(four,ROUND_DOWN)
        for asset,change in changes.items():
            gap=(change-index).quantize(four,ROUND_DOWN)
            target=-Decimal(defaults['TradeValue'])*(gap/Decimal('.01')).quantize(Decimal('.001'),ROUND_DOWN)
            assert abs(target)<defaults['DeviateValue']
            out.append((clock,asset,float(target)))
    return out

independent=decimal_target(pair.pull_times)
# The live runner applies float arithmetic before truncating. Independent exact Decimal
# bounds both directions and catches any crossing obscured by floating-point representation.
assert len(independent)==len(pair.checks)
assert all(a[:2]==b[:2] and abs(a[2]-b[2])<=1.0 for a,b in zip(independent,pair.checks,strict=True))
max_age={a:max(t-clocks[a][bisect_right(clocks[a],t)-1] for t in pair.pull_times) for a in tapes}
states={asset:[n for _,a,n in pair.checks if asset==a] for asset in ('BTC','ETH')}
summary={asset:{'target_usdt_min':min(v),'target_usdt_max':max(v)} for asset,v in states.items()}
assert summary['ETH']=={'target_usdt_min':-8.0,'target_usdt_max':5.0}
eth_only=terminal_boundary('ETH',True,KeyError,'BTC')
without_json=terminal_boundary('BTC,ETH',False,NameError,'json')
native_raw=args.native_report.read_bytes()
assert old.digest(native_raw)=='83c276ceb9b2a36ddb3ad4d4c950487235af05d438fe1ad9980931247e68711a'
native=json.loads(native_raw)
assert len(native['modeled_arrivals'])==4
report={'strategy_id':4629,'results':[],
  'coverage':[[4629,'Pending · BTC/ETH scope completes with zero IOC requests',
    'The unchanged main loop produced no order requests in 1,440 five-second checks on the configured BTC/ETH index when an offline host supplied JSON. The ETH-only setup stops because BTC is required. Without a host JSON binding the unchanged pair raises before its first quote request. The prior default-basket conditional ETH trades remain unresolved.']],
  'source':{'url':old.SOURCE,'document_sha256':old.SOURCE_SHA,'code_sha256':old.CODE_SHA,
            'config':{**defaults,'TradeSymbols':'BTC,ETH'}},
  'data':{'manifest_sha256':manifest_digest,'quote_receipts':{a:manifest[a] for a in tapes},
          'bracketing_issuer_filter_receipts':[
              {'url':f'https://web.archive.org/web/{s}id_/https://fapi.binance.com/fapi/v1/exchangeInfo','sha256':d}
              for s,d in archives]},
  'complete_offline_loop':{'start_utc':old.utc(window_start),'end_utc':old.utc(window_end),'polls':len(pair.pull_times),
                           'status_updates':pair.status_count,'funded_seed_wallet_usdt':1000,'end_wallet_usdt':1000,
                           'last_positions':{a:pair.scope['assets'][a]['amount'] for a in states},
                           'target_ranges':summary,'order_dispatches':pair.order_count,
                           'ending_modeled_cash_delta':0,'ending_modeled_fees':0,
                           'end_mechanism':'The infinite source loop was stopped when the 1,440th iteration reached its final Sleep at the inherited fixed window boundary.'},
  'startup_controls':{'eth_only':eth_only,'btc_eth_without_json_binding':without_json},
  'prior_native_ioc_report':{'sha256':old.digest(native_raw),'scope':'Different 24-symbol index with only ETH conditionally filled. Native book confirms capacity at the first two ETH order arrival times.'},
  'qualification_boundary':'The offline host supplies Python json explicitly and uses a fresh flat USDT balance and inherited request clocks. There is no dated production evidence for an implicit global json binding. The pair still gives no ETH IOC close. The default-basket two conditional ETH closures depend on a different index, restored original position and wallet state, signed requests, and leg-level attributable fills.'}
raw=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode()
(here/'round133-4629-btc-eth-pair-boundary.json').write_bytes(raw)
print(old.digest(raw),report['complete_offline_loop'],report['startup_controls'])

zeros={k:0 for k in ('trades','unsettled','gross_wins','fee_wins','net_wins','gross','fees','after_fees','execution',
                     'funding','net','gross_dd','fee_dd','net_dd','net_dd_pct','realized_gross','realized_after_fees','realized_net')}
scoped={
 'id':4629,'round':133,
 'coverage':[[4629,'Tested · repaired BTC/ETH basket, zero IOC requests',
              'With a one-line Python import repair, the published main loop completed 1,440 causal polls on its configurable BTC/ETH index. An independent Decimal check confirmed the unchanged ±20 USDT gates were never reached. No orders, fees, funding or P&L accrued in this scoped model. The prior default-basket conditional ETH closes remain unverified.']],
 'results':[dict(id=4629,period='2021-11-01 00:00:05–02:00 UTC',group='FMZ source replay / USD-M index hedge',
                 market='Binance BTCUSDT + ETHUSDT perpetuals',exit='No eligible order in the fixed window',
                 archive_interval='Native top of book',quote_currency='USDT',interval='5s',
                 order_family='IOC limit',repairs=['Add import json; all original statements unchanged'],**zeros)],
 'source':report['source'],'repaired_python_sha256':old.digest(repaired_body.encode()),
 'causal_quote_receipts':report['data'],'maximum_quote_age_us':max_age,
 'complete_loop':report['complete_offline_loop'],'original_exact_controls':report['startup_controls'],
 'independent_target_ranges':{a:[min(v for _,s,v in independent if s==a),max(v for _,s,v in independent if s==a)] for a in tapes},
 'account_and_position_contract':{
    'dated_binance_docs':{'url':'https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/','sha256':venue_digest},
    'fmz_raw_response':'https://www.fmz.com/syntax-guide/fun/market/exchange.getrawjson',
    'fmz_flat_positions_and_contract':'https://www.fmz.com/bbs-topic/5447',
    'historically_documented_zero_rows':'https://www.fmz.com/bbs-topic/6278',
    'verified_repaired_shapes':['FMZ flat GetPosition and empty venue array','FMZ flat GetPosition and explicit native BOTH zero rows'],
    'modeled_max_leverage_request':20,'position_reads_per_run':repaired_zeros.position_calls,
    'all_positions_flat_through_stop_check':True,'order_IO_invoked':False,
 },
 'default_24_market_status':'The two prior conditional ETH closes use the 24-symbol index with other orders inert. The current result contains no attributed default-basket fills and makes no claim about the historical production signer or original portfolio P&L.',
 'scope':'Fixed prior November 1 two-hour feed, published five-second loop and economic settings, its explicit BTC,ETH parameter, one standard import, and a fresh modeled USDT-only 1,000 wallet with both positions flat. The quote model uses the last recorded BBO available at each poll and zero extra polling transport. The source intentionally disables its native backtest, so the offline host models the documented live API without external calls. Only the scoped zero-order outcome is scored.',
}
qualified=(json.dumps(scoped,indent=2,ensure_ascii=False)+'\n').encode()
(here/'round133-4629-repaired-pair-zero-orders.json').write_bytes(qualified)
print('qualified',old.digest(qualified),scoped['independent_target_ranges'],max_age)

