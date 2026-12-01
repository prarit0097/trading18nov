from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
import gzip,json

path=Path(__file__).resolve().parent
file=lambda name:path/name
digest=lambda name:sha256(file(name).read_bytes()).hexdigest()
body=lambda name:json.loads(file(name).read_bytes())
stamp=lambda us:datetime.fromtimestamp(us/1000000,timezone.utc).isoformat()
receipt=json.loads(gzip.decompress(file('receipt1101.json.gz').read_bytes()))
checks=body('verify1101.json')
scope=body('scope1101.json')
job=body('job1101.json')
assert digest('receipt1101.json.gz')==checks['receipt_sha256']==digest('repeat1101.json.gz')
assert checks['independent_decimal_reconciles_fee_and_marked_equity']
assert job['author_page_source_match'] and job['script_sha256']==receipt['source_sha256']
primary=next(v for v in checks['validation'] if v['latency_ms']==100 and not v['virtual'])
truth=next(c for c in receipt['cases'] if c['latency_ms']==100)
assert primary['end_contracts']==0
assert primary['n_settled_cohorts']==1
assert primary['closed_gross_btc']>0>primary['closed_net_btc']
assert primary['n_reconstructed_market_orders']==6
ledger=[]
for order in truth['source_order_requests']:
    for row in order['fills']:
        ledger.append({'order_id':order['id'],'direction':row['action'],'request_side':order['direction'],'contracts':row['quantity'],
           'fill_price_usd':row['price'],'placement_at':stamp(order['sent_us']),'venue_acceptance_at':stamp(order['accepted_us']),
           'observed_level_available_contracts':row['level_recorded_qty'],'fee_btc':row['charged_fee_btc'],
           'remaining_contracts':row['post_inventory'],'entry_btc_inverted_average':row['post_entry']})
assert sum(x['contracts'] for x in ledger[:-1])==ledger[-1]['contracts']==2500
label='Tested · Bybit inverse pyramiding and authored timed flat close'
description='Unchanged published long/default taker strategy on native BTCUSD inverse public data. One 13-bar offline nonvirtual session closed 2,500 contracts on the archived order book, with 0 wins after fees. Author’s 2020 session remains unbound.'
output={
  'id':1101,'title':'Bybit swap perpetual pyramiding','status':label,
  'source':{
     'archive_revision':'7853bb2bf262c4567ac238d3552d97f0e50cb801','publisher':'https://www.fmz.com/strategy/205469',
     'publisher_source_matches_pinned':True,'markdown_sha256':job['archive_sha256'],'javascript_sha256':job['script_sha256'],
     'public_parameters_used':receipt['settings'],'author_screenshots_no_proven_market_session_reproduction':True,
     'prior_preserved_author_investigation':'fmz-native-round56-1101-bybit-session.json',
     'execution_mode':'IsVirtual false in offline AppContainer. No live connector, account or order endpoint used.',
     'source_detail':'The connected product/bar interval comes from the replay host. The unchanged script itself only binds swap and the Bybit base. Its own init function is not called. Original capture has no authenticated deployment state.',
  },
  'scope':{
     'market':scope['market'],'quote_unit':'USD', 'settlement_unit':'BTC', 'one_minute_bars':True,
     'started_utc':stamp(scope['start_us']),'primary_flat_exit_utc':stamp(primary['settlement_us']),
     'unconditional_research_cutoff_utc':stamp(scope['maximum_end_us']),
     'selection':'Predeclared June 1 alternate on the previously staged jurisdiction-neutral public Bybit tape. 00:20 provides a causal minute prefix, 13 new source bars and a later virtual-control cutoff.',
     'bootstrap':'Flat research BTC wallet of 0.2 BTC with conservative 1x envelope. Source sends marginLevel=0 cross mode. This alternate research wallet is independent of the publisher’s account.',
     'costs':'Bybit non-VIP derivatives taker fee 6 bps on open and close, effective March 11, 2022. Crossing depth and timing are reflected directly in simulated prices with modeled API latency. No additional ad hoc fee or slippage.',
     'funding_utc':stamp(scope['next_funding_utc_us']), 'funding_charged_btc':0.0,
     'source_finish':'Nonvirtual strategy reads resting orders, closes entire inventory, and waits for commands. A declared operator Stop command exits the offline replay after native cleanup.',
  },
  'market_provenance':scope['original_public_data_archive_provenance'],
  'verification':checks,
  'primary_order_fill_ledger':ledger,
  'primary_settled_order':truth['settled_reduction_orders'][0],
  'primary_model_notices':truth['notices'],
  'source_scope_limitations':[
     'A single alternate does not identify the author’s original date/timezone, product, settings overrides, account fills or original performance.',
     'Matching market orders to public Level 2 capacity approximates an independent small order. It cannot establish individual exchange fills or market impact beyond observed depth.',
     'Further virtual execution intentionally tests the source condition. Its open inventory and marked P&L stay outside the primary closed-trade result.',
     'There were no open lots at primary cutoff. Drawdown within the marked position and realized-equity drawdown are both reported and measure different events.'
  ],
  'references':[
    'https://www.fmz.com/strategy/205469',
    'https://public.bybit.com/trading/BTCUSD/BTCUSD2022-06-01.csv.gz',
    'https://docs.tardis.dev/historical-data-details/bybit',
    'https://www.bybit.com/fr-FR/learn/bybit-vip/bybit-vip-trading-fees',
    'https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts',
  ],
  'artifact_sha256':{name:digest(name) for name in ['1101.md','job1101.json','input1102.json.gz','scope1101.json','stage69.py','replay69.cjs','verify69.py','verify1101.json','sandbox.ps1','receipt1101.json.gz']},
}
write=lambda name,v:file(name).write_bytes((json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode())
detailed='fmz-native-round69-1101-bybit-inverse-lifecycle.json'
write(detailed,output)
gross=primary['closed_gross_btc']
fees=primary['total_fees_btc']
net=primary['closed_net_btc']
dd=primary['closed_net_drawdown_btc']
assert abs(gross-fees-net)<1e-14
score={'id':1101,'group':'FMZ authored Bybit timing / nonvirtual primary','period':'2022-06-01 00:20–00:32 UTC',
  'market':'Bybit BTCUSD inverse perpetual','quote_currency':'BTC','exit':'Source 13-bar cleanup closes entire 2,500-contract long into recorded bids',
  'interval':'1m bars, 100 ms modeled API delay and 1-second source polling','trades':1,'unsettled':0,'gross_wins':1,'fee_wins':0,'net_wins':0,
  'gross':gross,'fees':fees,'after_fees':net,'net':net,'execution':0.0,'funding':0.0,
  'gross_dd':0.0,'fee_dd':dd,'net_dd':dd,'net_dd_pct':dd/scope['baseline_boot_wallet_btc'],
  'realized_gross':gross,'realized_after_fees':net,'realized_net':net}
companion='fmz-native-round69-1101-bybit-inverse-lifecycle-workbook.json'
write(companion,{'coverage':[[1101,label,description]],'results':[score],'source_report':detailed})
for name in (detailed,companion):
 print(json.dumps({'file':str(file(name)), 'sha256':digest(name), 'bytes':file(name).stat().st_size}))
