from bs4 import BeautifulSoup
from decimal import Decimal as D
from pathlib import Path
import hashlib, json, re

HERE=Path(__file__).resolve().parent
STATUS='Pending - native BTC short observed, NGAS provider and four-hour history unverified'
REASON=('The publisher chart reports one BTC short with no close and pins to a unique Binance minute archive window. '
        'The screenshot account residual is consistent with public short funding after opening. The independent EIA/NYMEX '
        'daily proxy would block that first short. Neither the 2015 Pine v2 author publication nor the 2024 FMZ Pine v4 listing '
        'identifies the actual NGAS provider, historical four-hour prices, or merge clock.')


def path(name): return HERE/name

def sha(name): return hashlib.file_digest(path(name).open('rb'),'sha256').hexdigest()

def read(name): return path(name).read_text(encoding='utf-8')

def load(name): return json.loads(read(name))


assert sha('source3845.md')=='d2cb6ab96f7af90578cb38787eba29d3410872d191963e7bc992ca4136efb090'
assert sha('publisher3845.png')=='5e83997bca364e98493f248397835b061b556d3adf715b2e7d0299c855ea1e80'
source_current=re.search(r'``` pinescript\n([\s\S]+?)\n```',read('source3845.md'))[1]
assert re.findall(r"security\('([^']+)', '([^']+)'",source_current)==[('NGAS','D'),('NGAS','240')]
assert 'lookahead' not in source_current and 'ignore_invalid_symbol' not in source_current
assert 'input(title=\'Trade Size in USD:\', type=float, defval=1)' in source_current
assert 'sel_open = sel_trade and not daily_trigger and not h4_trigger' in source_current
assert 'buy_open = buy_trade and daily_trigger and h4_trigger' in source_current
assert 'long=false, qty=trade_size' in source_current
assert 'start: 2024-01-09 00:00:00' in source_current and 'end: 2024-01-16 00:00:00' in source_current
assert 'period: 1m' in source_current and 'basePeriod: 1m' in source_current
assert 'exchanges: [{"eid":"Futures_Binance","currency":"BTC_USDT"}]' in source_current
assert 'initial_capital=100000, currency=currency.USD' in source_current
html=read('publisher3845.html')
assert '1a2d435d9c8a513d0a6.png' in html and 'period: 1m' in html and '2024-01-09 00:00:00' in html

first_pub=BeautifulSoup(read('tradingview3845.html'),'html.parser')
idea=[]
for node in first_pub.find_all('script',type='application/prs.init-data+json'):
    data=json.loads(node.string or node.get_text())
    idea.extend(v['ssrIdeaData'] for v in data.values() if isinstance(v,dict) and 'ssrIdeaData' in v)
assert len(idea)==1 and idea[0]['uuid']=='xSCahcKw'
author=idea[0]['script']['content']
assert author.encode()==path('author-source-3845-3057.pine').read_bytes()
assert author.startswith('//@version=2\r\n') and 'lookahead' not in author
assert source_current.count('//@version=4')==1
assert re.findall(r"security\('NGAS', '[^']+'[^\n]+",source_current)==re.findall(r"security\('NGAS', '[^']+'[^\r\n]+",author)
assert '\\"symbol\\":\\"AMEX:UGAZ\\"' in read('tradingview3845.html')
assert '\\"interval\\":\\"240\\"' in read('tradingview3845.html')
trview=read('tv-ngas.html')
assert '"pro_symbol":"FX:NGAS"' in trview and '"exchange_full_name":"FXCM"' in trview and '"timezone":"America/New_York"' in trview
pine=read('official-pine-doc.html')
assert '<s><code>initial_capital</code></s>' in pine and '<s><code>currency</code></s>' in pine
assert 'Default value is barmerge.lookahead_off starting from version 3' in pine

btc=load('price3845.json')
native=btc['native_publisher_chart']
assert native['open_trades']==1 and native['closed_trades']==0 and native['direction']=='short'
assert native['first_minute_utc']=='2024-01-08T16:00:00.000+00:00' and native['last_minute_utc']=='2024-01-15T15:59:00.000+00:00'
assert D(btc['funding_reconciliation']['screenshot_estimated_return_minus_open_pnl_plus_commission'])==D('89.6748265860026')
assert abs(D(btc['funding_reconciliation']['post_open_estimate_minus_printed_residual']))<D('.004')
assert btc['funding_reconciliation']['post_open_funding_event_count']==20
assert len(btc['input_receipts'])==3
model=load('settlement3845.json')
for n,rows in model['warmup_samples_and_recent_states'].values():
    assert [x['daily_gate'] for x in rows]==[True,True,True,True,False,False,False,False]
for record in model['timing_sensitivity'].values():
    assert record['at_start_source_bar_time_utc'].startswith('2024-01-05')
    assert next(st for t,st in record['raw_confirmation_times'] if t==record['at_start_source_bar_time_utc'])

result={
    'schema_version':1,'strategy_id':3845,'title':'FMZ #3845 source lineage, native BTC short and independent gas-input gate',
    'coverage':[[3845,STATUS,REASON]],'results':[],
    'metrics':{'win_rate':None,'gross_pnl':None,'net_pnl':None,'drawdown':None},
    'catalogue_source':{'archive_sha256':sha('source3845.md'),'publisher':'https://www.fmz.com/strategy/439065',
      'publisher_html_sha256':sha('publisher3845.html'),'publisher_image':'https://www.fmz.com/upload/asset/1a2d435d9c8a513d0a6.png',
      'publisher_image_sha256':sha('publisher3845.png'),'pine_version':4,'gate_symbol':'NGAS','gate_intervals':['D','240'],
      'backtest_execution_market':'Futures_Binance:BTC_USDT swap','execution_chart_period':'1m','chart_base_period':'1m',
      'source_initial_capital':100000,'observed_publisher_initial_capital':50000,
      'fee_and_capital_limitation':'Current FMZ documentation excludes initial_capital and currency inline. Original native settings and exact original local defaults are unexported.'},
    'tradingview_original':{'publisher':'RicardoSantos','published_date':'2015-12-12','pine_version':2,
      'source_publish_url':'https://www.tradingview.com/script/xSCahcKw-RS-Khizon-UGAZ-Strategy-V0/',
      'public_page_sha256':sha('tradingview3845.html'),'pine_source_sha256':sha('author-source-3845-3057.pine'),
      'saved_traded_chart':'AMEX:UGAZ','saved_traded_chart_minutes':240,'same_unqualified_ngas_indicator_expressions':True,
      'scope':'The open-source 2015 UGAZ chart predates FMZ. Both NGAS expression texts match. The move from Pine v2 to v4 changes standard historical lookahead behavior and the original ETF execution results cannot authenticate FMZ BTC gates.'},
    'possible_reference_provider':{'tradingview_symbol_url':'https://www.tradingview.com/symbols/NGAS/',
      'public_symbol_page_sha256':sha('tv-ngas.html'),'current_symbol_code':'FX:NGAS','provider':'FXCM','timezone':'America/New_York',
      'reference_contract_model':'FXCM Henry Hub natural-gas CFD references NYMEX natural gas futures, and broker expiry/reference months have their own rules. The current TradingView symbol listing is positive origin evidence but has no proof of the broker or series used by the independent FMZ backtest.',
      'provider_historical_export':'FXCM free public historical download docs cover 17 currency pairs. The earlier R59 sampled public NGAS archive requests returned 404. No exact 2024 FXCM historical daily or 4h file was recovered in this case.',
      'candidate_public_session':'CME NYMEX rule ends natural gas futures trading in the third business day before delivery month. FXCM public product docs describe a distinct broker expiry at 17:00 NY. Current public FXCM GMT hours put ordinary NGAS daily maintenance at 22:00–23:00 UTC. January 2024 exact rollover mapping and bucket anchoring remain unverified.'},
    'native_publisher_account_diagnostic':btc,'independent_daily_settlement_proxy':model,
    'diagnostic_provider_result':'The warmed daily near-month NYMEX EIA settlement proxy is bullish at the published opening wall clock in all four warmups and both confirmation timings. Source short requires both daily and H4 false. Under this proxy, the first short cannot occur for any H4 state. This does not rule out genuine FXCM or alternate FMZ supplier results.',
    'recovery_requirement':'Retrieve original FMZ 439065 confirmed NGAS symbol identity, the exact daily and four-hour historical quote series with sufficient warmup, calendar/roll and bar merge configuration, plus per-fill/account history. Publisher data establish no closed trades in that native displayed week, without independently scoring the strategy.',
    'references':['https://www.fxcm.com/markets/help/commodities-NGAS/','https://www.fxcm.com/pro/market-data/fx-price-feed/',
      'https://www.eia.gov/dnav/ng/ng_pri_fut_s1_a.htm','https://www.cmegroup.com/rulebook/NYMEX/2/220.pdf',
      'https://www.tradingview.com/pine-script-docs/v4/essential/context-switching-the-security-function/',
      'https://www.fmz.com/doc/9293','https://www.fmz.com/bbs-topic/10145'],
}
name='fmz-native-round88-3845-ngas-btc-evidence.json'
path(name).write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(name,sha(name))
