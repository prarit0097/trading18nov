from decimal import Decimal as D
from datetime import datetime,timezone
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv,gzip,json

root=Path(__file__).resolve().parent
prior=root.parent.parent/'round64'/'635'
file=lambda x:root/x
sha=lambda x:sha256(file(x).read_bytes()).hexdigest()
text=lambda x:json.loads(file(x).read_bytes())
gzip_json=lambda x:json.loads(gzip.decompress(file(x).read_bytes()))
iso=lambda x:datetime.fromtimestamp(x/1000,timezone.utc).isoformat()
market=gzip_json('input635.json.gz')
run=gzip_json('run635.json.gz')
validated=text('verified635.json')
assert validated['exact_two_sandbox_replay_hash']==sha('run635.json.gz')==sha('rerun635.json.gz')
primary=next(x for x in validated['conditional_results'] if x['latency_ms']==50)
tape=next(x for x in run['runs'] if x['latency_ms']==50)
assert primary['closed']==1 and primary['win_net']==0
assert all(x['win_net']==0 for x in validated['conditional_results'])
entry,exit=tape['orders']
fx_url='https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXCHUS&cosd=2015-05-14&coed=2015-05-18'
with file('fed-2015-usdcny.csv').open('r',newline='',encoding='utf-8') as f:
    fx={x['observation_date']:D(x['DEXCHUS']) for x in csv.DictReader(f)}
legacy_book=(prior/'legacy-weekly-book.body').read_bytes()
legacy_hash=sha256(legacy_book).hexdigest()
assert legacy_hash=='dea377c75d744190f987226ad7243ae447f97bdc2eb11d1b0302ef00f71404e3'
b=json.loads(legacy_book,parse_float=D)
bid, ask=max(b['bids'])[0],min(b['asks'])[0]
rate=fx['2015-05-15']
assert rate==D('6.2051') and bid==D('238.25') and ask==D('238.28')
fx_proof={
  'official_reference_rate_date':'2015-05-15','observed_reference_cny_per_usd':str(rate),
  'weekly_book_utc':'2015-05-16T01:35:29+00:00','weekly_book_sha256':legacy_hash,
  'usd_bid':str(bid),'usd_ask':str(ask),
  'indicative_cny_book_bid_using_prior_business_day_h10':str(bid*rate),
  'indicative_cny_book_ask_using_prior_business_day_h10':str(ask*rate),
  'usd_last_required_under_same_reference':str(D(2000)/rate),
  'remaining_gap':'Book snapshot has no last trade. H.10 is an official prior-business-day reference, with no link to the author’s live FMZ conversion feed.',
  'h10_url':fx_url,'h10_archive_sha':sha('fed-2015-usdcny.csv'),
  'book_capture':'https://web.archive.org/web/20150516013529/https://www.okcoin.com/api/v1/future_depth.do?symbol=btc_usd&contract_type=this_week',
}
def order(o):
 f=o['fill']
 return {'side':o['role'],'requested_limit_usd':o['px'],'size_contracts':o['qty'],'intent_utc':iso(o['sent']),
    'simulated_acceptance_utc':iso(o['accepted']),'fill_utc':iso(f['ms']),
    'fill_at_usd':f['price'],'fee_eth':f['fee_eth'],'reason':f['reason'],
    'verifying_public_witness':f['witness'],'book_at_acceptance':[iso(o['orderbook'][0]),*[x/100 for x in o['orderbook'][1:3]],*o['orderbook'][3:]],
    'triggering_last_trade':o['ticker_trade']}
comparison=tape['unmodified_nominal_10x_no_extra_margin_counterfactual_first_below_current_tier_line']
status='Tested · supplemental-margin USD alternate, one weekly ETH close'
summary='Unchanged FMZ trigger and limit orders on official ETH-USD-250314 depth and signed trades. Published USD selector, one inverse contract, disclosed supplemental isolated margin and one closed loss. Original RMB deployment, exact default-liquidation chronology and original performance remain unresolved.'
artifact_list=['635.md','publisher-arguments.json','module4-eea.okx.com.json','module4-us.okx.com.json','living-contracts.json',
  'maintenance-tiers.json','mark-direct.json','mark-direct-control.json','fed-2015-usdcny.csv','input635.json.gz',
  'stage635.py','replay635.cjs','verify635.py','verified635.json','run635.json.gz','sandbox.ps1']
report={
 'id':635,'title':'OKCoin conditional futures order with stop-loss','status':status,
 'original_scope':{'status':'Pending · original RMB arrival, effective exchange conversion, and fills',
  'source_author':'Zero','source_url':'https://www.fmz.com/strategy/2169',
  'source_markdown_sha256':run['pinned_doc_sha256'],'source_js_sha256':run['source_js_sha256'],
  'source_default_args':market['source_default_args'],'original_currency_probe':fx_proof,
  'original_win_rate':None,'original_gross_pnl':None,'original_net_pnl':None,'original_drawdown':None},
 'alternate_scope':{
  'market':market['market'],'this_week_delivery_utc':market['expiry_utc'],'start_utc':iso(market['start_ms']),
  'source_return_utc':iso(tape['source_return_ms']),'scope_maximum_utc':iso(market['end_ms']),
  'currency':'Published USD selector only change to source settings, affirming SetRate(1) and dollar-order units',
  'source_args_used':run['args'],'settlement_unit':'ETH','face_usd':10,'requested_venue_leverage':10,
  'stated_initial_wallet_eth':0.02,'stated_external_margin_add_eth':0.005,
  'timing_of_external_collateral':'A research-only manual isolated margin adjustment is modeled five seconds after the resting entry fills. This event is outside the authored script. No additional transaction was executed on an exchange.',
  'margin_mechanics':'The 10x requested leverage is observed in the unchanged code. First fill starts with face/entry/10 initial margin. The external contribution increases the isolated position margin and leaves account equity unchanged.',
  'funding_applied_eth':0,'settlement_event':'Position opened after 08:00 UTC March 10 and closed before 08:00 UTC March 11. Inverse weekly futures have no perpetual funding. No Friday expiry or daily settlement occurs within the hold.',
  'venue_fees':{'maker':0.0002,'taker':0.0005,'reference':'https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee'},
  'market_data_limitations':'Daily official prints and 400-level snapshots/increments contain exchange timestamps; original channel receipt delays are absent. The replay applies three fixed delay assumptions. Order matching consumes verified posted level size at arrival or a later through-price opposite-side print for an existing resting limit.',
  'equity_marks':'Running equity uses same-contract last traded prices. Exact expired-instrument mark-history route returned 51001 despite succeeding for the separate ETH perpetual control.',
 },
 'original_source_execution_boundaries':{
  'entry_completion':'The original waits for its entry status to become CLOSED, with no explicit timeout or canceled-state path.',
  'stop_completion':'The original sends its stop limit and logs completion once it receives an ID or exhausts up to two requests. It does not confirm the order is filled. The alternate uses independently reconstructed L2 evidence for an immediately marketable sell.',
  'timestamps_for_last_price':'Entry trigger is strict Last > 2000 in the USD example. Stop trigger includes equality at Last <= 1800.',
 },
 'nominal_no_topup_risk':{
  'estimated_current_2pct_tier_liquidation_level_usd':primary['current_tier_10x_est_liq_usd'],
  'zero_maintenance_10x_bankruptcy_mark_usd':primary['unfunded_10x_zero_maintenance_bankruptcy_usd'],
  'supplemented_2pct_tier_estimate_usd':primary['supplemented_current_tier_est_liq_usd'],
  'first_last_trade_below_current_tier_line_utc':iso(comparison['ms']),
  'first_last_trade_below_current_tier_line_usd':comparison['print'][3]/100,
  'first_last_trade_below_current_tier_line_trade_id':comparison['print'][1],
  'conclusion':'The authored stop is below the maintenance-line estimate with ordinary 10x isolated margin. Actual dated weekly mark and liquidation account fills are unavailable, so the literal 10x scenario has no scored close.',
  'historical_validation_boundary':'The maintenance-rate API response is a current ETH-USD tier lens. The zero-maintenance bankruptcy boundary independently demonstrates the gap to the drafted stop, without presuming the old market’s exact tier.',
 },
 'provenance':market['verified_raw_archive_provenance'],
 'verification':validated,
 'primary_50ms':['One conditional closed cohort, zero profitable after fees',order(entry),order(exit)],
 'references':[
  'https://www.fmz.com/strategy/2169','https://www.fmz.com/syntax-guide/fun/exchange/exchange.setrate',
  'https://www.okx.com/historical-data','https://www.okx.com/docs-v5/en/#public-data-rest-api-get-historical-market-data',
  'https://www.okx.com/en-us/help/expiry-futures','https://www.okx.com/en-us/help/expiry-futures-daily-settlement-mechanism',
  'https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee','https://www.okx.com/en-gb/help/how-to-add-a-deposit-for-leverage-trading',
  'https://www.okx.com/en-eu/help/frequently-issues-of-contracts-for-compulsory-liquidation','https://fred.stlouisfed.org/series/DEXCHUS',
 ],
 'repro_artifacts_sha256':{name:sha(name) for name in artifact_list}
}
out='fmz-native-round69-635-okx-weekly-usd-trigger.json'
save=lambda fn,d:file(fn).write_bytes((json.dumps(d,ensure_ascii=False,indent=2)+'\n').encode())
save(out,report)
gross,fee,net=primary['gross_eth'],primary['fee_eth'],primary['net_eth']
drawdown=primary['drawdown_closed_eth']
assert abs(gross-fee-net)<1e-14
row={'id':635,'group':'FMZ conditional weekly trigger / supplemental margin USD alternate','period':'2025-03-10 to 2025-03-11 UTC',
   'market':market['market']+' inverse weekly','quote_currency':'ETH','exit':'Source stop limit sells one inverse ETH contract into the observed weekly bid',
   'interval':'300 ms strategy poll, 50 ms modeled latency, timestamped trade and 400-level books',
   'trades':1,'unsettled':0,'gross_wins':0,'fee_wins':0,'net_wins':0,
   'gross':gross,'fees':fee,'after_fees':net,'net':net,'execution':0.0,'funding':0.0,
   'gross_dd':-gross,'fee_dd':drawdown,'net_dd':drawdown,'net_dd_pct':drawdown/0.02,
   'realized_gross':gross,'realized_after_fees':net,'realized_net':net}
work='fmz-native-round69-635-okx-weekly-usd-trigger-workbook.json'
save(work,{'coverage':[[635,status,summary]],'results':[row],'source_report':out})
for name in (out,work):
 print(json.dumps({'file':str(file(name)),'sha256':sha(name),'size':file(name).stat().st_size}))
