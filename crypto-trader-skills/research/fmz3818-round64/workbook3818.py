"""Build the compact, workbook-compatible result from independently verified receipts."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
import gzip,hashlib,json
from pathlib import Path
p=Path(__file__).parent
src=p/'replay-July-fresh.json.gz'
verified=json.loads((p/(src.name+'.verified.json')).read_bytes())
NAME='fmz-native-round64-3818-okx-calendar'
def filehash(f):
    with f.open('rb') as x: return hashlib.file_digest(x,'sha256').hexdigest()
assert verified['receipt_sha256']==filehash(src)==filehash(p/'repeat-July-fresh.json.gz')
receipt=json.load(gzip.open(src,'rt'))
assert {r['latency_ms']for r in verified['verified']}=={75,100,225}
assert [r['metrics']['trades'] for r in receipt['results']]==[0,0,1]

depth=json.loads((p/'execution-depth3818.json').read_bytes())
assert {r['symbol'] for r in depth}=={'ETH-USDT-SWAP','ETH-USDT-210924'}
assert max(row['max_execution_quote_age_us'] for row in verified['verified'])<=250000

def money(n): return D(str(n))
def utc(t): return datetime.fromtimestamp(t/1000,tz=timezone.utc).isoformat().replace('+00:00','Z')
def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

funding_source='https://docs.tardis.dev/downloadable-csv-files/data-types#derivative_ticker'
start=utc(receipt['start_ms']); cutoff=utc(receipt['stop_ms'])
stats=[]
workbook=[]
for r in sorted(receipt['results'],key=lambda r:(r['delay']!=100,r['delay'])):
    m=r['metrics']
    for name,x in r['finalPositions'].items(): assert x['qty'] in (-1,0,1)
    flat_closed_fee=sum((money(c['fees']) for c in r['cycles']),D(0))
    gross=money(m['gross_pnl']); after_fees=gross-flat_closed_fee; net=money(m['net_pnl'])
    funds=money(m['closed_funding']); all_funds=money(m['total_funding'])
    wallet_close=money(m['total_fees'])
    assert abs(after_fees+funds-net)<D('.000000001')
    assert all(c['net']>0 for c in r['cycles']) and m['max_drawdown']==0
    stats.append({'api_latency_ms':r['delay'],'primary':r['delay']==100,'polls':r['counters']['polls'],
        'closed_hedge_pairs':m['trades'],'completed_pairs':[{**c,'closed_at_utc':utc(c['at_ms'])} for c in r['cycles']],
        'win_rate_after_fees_and_funding':m['win_rate'],'closed_pnl_before_fees_usdt':float(gross),
        'closed_pnl_after_fees_usdt':float(after_fees),'closed_funding_cashflow_usdt':float(funds),
        'closed_net_pnl_usdt':float(net),'closed_max_drawdown_ratio':m['max_drawdown'],
        'all_trade_fees_usdt':float(wallet_close),'all_funding_cashflow_usdt':float(all_funds),
        'marked_net_equity_change_usdt':m['marked_net'],'marked_drawdown_ratio':m['marked_dd_ratio'],
        'modeled_peak_initial_margin_usdt':m['margin_max_used'],'modeled_min_initial_margin_headroom_usdt':m['margin_min_headroom'],
        'modeled_min_headroom_less_10pct_notional_usdt':m['mark_stress_min_headroom'],'open_pairs_at_cutoff':m['open_pairs'],
        'cutoff_positions':{s:v for s,v in r['finalPositions'].items() if v['qty']},
        'market_fills':[{**f,'fill_at_utc':utc(f['at_ms'])} for f in r['fills']],
        'funding_settlements':[{**x,'funding_clock_utc':utc(x['at_ms'])} for x in r['funding']]})
    workbook.append({'id':3818,'group':'Authored FMZ OKX calendar hedge / '+('primary' if r['delay']==100 else 'sensitivity'),
        'period':'2021-07-01 00:10 to 23:50 UTC','market':'OKX BTC/ETH/TRX/LTC swap + 210924 quarter',
        'quote_currency':'USDT','exit':'Grid crossing closes both legs at market',
        'interval':f'{r["delay"]} ms modeled API latency, 8-second source polling','trades':m['trades'],
        'unsettled':m['open_pairs'],'gross_wins':sum(c['gross']>0 for c in r['cycles']),
        'fee_wins':sum(money(c['gross'])-money(c['fees'])>0 for c in r['cycles']),'net_wins':m['wins'],
        'gross':float(gross),'fees':float(flat_closed_fee),'after_fees':float(after_fees),'net':float(net),
        'execution':0,'funding':float(funds),'gross_dd':0,'fee_dd':0,'net_dd':0,'net_dd_pct':0,
        'realized_gross':float(gross),'realized_after_fees':float(gross-wallet_close),
        'realized_net':float(gross-wallet_close+all_funds)})
qstreams={}
for sym,proof in verified['streams'].items():
    venue=proof['venue']
    qstreams[sym]={**proof,'url':f'https://datasets.tardis.dev/v1/{venue}/quotes/2021/07/01/{sym}.csv.gz'}
report={
    'id':3818,'name':'Multi-symbol futures calendar hedge','status':'tested_bounded_authored_scope',
    'strategy_url':'https://www.fmz.com/strategy/288559','author_article_url':'https://www.fmz.com/digest-topic/7373',
    'template_url':'https://www.fmz.com/strategy/276298','pinned_github_revision':'7853bb2bf262c4567ac238d3552d97f0e50cb801',
    'strategy_archive_sha256':receipt['source_sha256'],'strategy_code_sha256':receipt['source_body_sha256'],
    'template_archive_sha256':receipt['official_helper_sha256'],'template_code_sha256':receipt['helper_body_sha256'],
    'publisher_html_sha256':filehash(p/'author-288559.html'),'original_template_page_sha256':filehash(p/'template-276298.html'),
    'proof_sha256':verified['receipt_sha256'],'second_offline_run_sha256':filehash(p/'repeat-July-fresh.json.gz'),
    'verification':{'tool':'verify3818.py','independent_verification_sha256':filehash(p/(src.name+'.verified.json')),
        'windows_and_counts':verified['verified'],'depth_crosscheck_sha256':filehash(p/'execution-depth3818.json')},
    'scope':{'from_utc':start,'to_utc':cutoff,'venue':'OKX','instruments_used':receipt['instruments'],
        'source_parameters':{'grid_step_fraction':.005,'order_contracts_each_leg':1,'sleep_ms':8000,'reset':False,
            'simulate':True,'venues':'original OKEX V5 adapter with no network or account access'},
        'initial_wallet_usdt':receipt['initial_wallet'],'assumed_cross_margin_leverage':receipt['leverage'],
        'assumed_market_fee_fraction':receipt['fee_rate'],'money_ledger':'Linear USD Tether across hedge positions',
        'scenario_type':'Public production historical quotes and funding feed. Stateless simulated orders/positions on modeled account. No actual private account or matching-engine records.',
        'order_price_and_capacity':'Latest received same-instrument opposite top of book at order arrival. Full one-contract displayed availability verified, with no quote consumed twice beyond capacity.',
        'declared_maintenance_bound_fraction':receipt['maintenance_bound'],
        'anchor_selection':'One month-start full-scope window after discovery in exploratory July, August and September 2021 samples. August exact native 16:10 to 23:50 UTC had no closure at any delay. July sensitivity-only closure is not a holdout.'},
    'evidence':{'venue_face_value_announced_rollback':'https://www.okx.com/en-gb/help/postponement-of-face-value-adjustment',
        'quote_capture':'https://docs.tardis.dev/downloadable-csv-files/data-types#quotes','funding_capture':funding_source,
        'historical_daily_settlement':'https://www.okx.com/en-gb/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time',
        'historical_futures_contract_specs':'https://www.okx.com/en-gb/help/okx-launches-usdt-margined-futures',
        'historical_cross_period_funding':'https://www.okx.com/en-au/help/okx-to-change-funding-fee-collection-mechanism',
        'quote_streams':qstreams,'eth_both_legs_top_five_depth_and_prints':depth,
        'funding_streams':{x['symbol']:{'raw_sha256':x['archive_sha256'],'url':f"https://datasets.tardis.dev/v1/okex-swap/derivative_ticker/2021/07/01/{x['symbol']}.csv.gz"} for x in stats[0]['funding_settlements']}},
    'qualifications':[
        'The coarse 8.1-second fixed-grid preview suggested a possible close near 17:00 UTC. It omitted initialization waits and earlier trade calls. Native source has no close at baseline 100 ms or the 75 ms case. The exploratory 225 ms case selects a close at 17:00:44.275 UTC. The exploratory 50 and 200 ms native variants signaled near 08:00:07.500 and 08:00:09.200 UTC. Those settlement-adjacent diagnostics are excluded because the swap quotes and trades did not refresh in the relevant interval, so continuous execution could not be verified.',
        'The completed ETH hedge is a single exploratory cycle on one date. The two latency controls and the exploratory run use the same four exact instrument pairs and identical window with an assumed cross-margin wallet. Three unresolved hedge positions are omitted from closed-cycle metrics and kept in the marked book.',
        'The model applies perpetual funding at the venue’s nominal funding timestamp. The exploratory closed ETH cohort held across both 08:00 and 16:00 UTC. Its modeled 08:00 debit of 0.04423682333 USDT and 16:00 credit of 0.01923173280 USDT use the observed rates and marks. Net carry is −0.02500509053 USDT. Exact exchange account funding postings are outside the public data.',
        'Daily contract revaluation and P&L transfer are separate from perpetual funding. Lifetime entry-to-exit P&L and equity are invariant to splitting a position gain across daily balance postings and final close when the quantities and prices are unchanged. Ledger uses the original execution-cost basis, without claiming reconstruction of private settlement posting or average-entry resets.',
        'At cutoff, BBO midpoint marks use every held instrument. All three full-wallet marked outcomes are negative. Drawdown on the closed calendar hedge curve is zero for this tiny window, while the marked equity curve shows nonzero drawdown.',
        'Cross initial margin and 10%-of-notional resource reserve are conservative modeled checks, not expiry venue historical liquidation and requirement tier reconstruction. No observed mark-equity dip approached the reserve.'
    ],'results':stats,
}
write(p/(NAME+'.json'),report)
companion={'coverage':[[3818,'Tested · OKX calendar hedge, recorded quotes and funding',
    'Unchanged FMZ strategy and original public MultiSymbolCtrlLib ran on all eight original contracts. Neither 100 ms baseline nor 75 ms control closed a hedge. Exploratory 225 ms closed one ETH cycle with both legs confirmed by then-visible top-five depth. Marked equity was negative in every case.']],
    'results':workbook,'source_report':{'path':'fmz3818-round64/'+NAME+'.json','sha256':filehash(p/(NAME+'.json'))}}
write(p/(NAME+'-workbook.json'),companion)
print('canonical',filehash(p/(NAME+'.json')))
print('workbook',filehash(p/(NAME+'-workbook.json')))
