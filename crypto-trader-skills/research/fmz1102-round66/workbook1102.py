"""Generate workbook rows from the verified Bybit inverse ledger."""
import gzip,hashlib,json
from pathlib import Path
from decimal import Decimal as D
from datetime import datetime,timezone
root=Path(__file__).parent
name='fmz-native-round66-1102-bybit-inverse-grid'
def sha(f):
    with f.open('rb') as fh: return hashlib.file_digest(fh,'sha256').hexdigest()
def blob(n):
    with gzip.open(root/n,'rt') as f: return json.load(f)
def utc(us):
    return datetime.fromtimestamp(us/1_000_000,timezone.utc).isoformat().replace('+00:00','Z')
def write(n,x):
    (root/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def dd(seq,start):
    high=start; val=start; cash=D(0); frac=D(0)
    for delta in seq:
        val+=delta
        high=max(high,val)
        cash=max(cash,high-val)
        frac=max(frac,(high-val)/high)
    return float(cash),float(frac)

proof=json.loads((root/'verify1102.json').read_bytes())
results=blob('receipt1102.json.gz')
data=blob('input1102.json.gz')
assert sha(root/'receipt1102.json.gz')==sha(root/'repeat1102.json.gz')==proof['receipt_sha256']
assert sha(root/'input1102.json.gz')==results['pinned_market_data_sha256']==proof['staged_data_sha256']
assert results['id']==1102
assert [x['delay_ms'] for x in results['results']]==[50,100,200]
checks={x['delay_ms']:x for x in proof['checks']}
start,end=map(utc,results['scope'])
primary=100
workbook_rows=[]; details=[]
for res in sorted(results['results'],key=lambda x:(x['delay_ms']!=primary,x['delay_ms'])):
    c=checks[res['delay_ms']]
    legs=c['closed_groups_with_pro_rata_maker_fees']
    assert c['verified_post_only_orders']==16 and c['verified_strict_fill_fragments']==8 and len(legs)==3
    gross=[D(x['gross']) for x in legs]
    fees=[D(x['fees_allocated']) for x in legs]
    net=[D(x['net']) for x in legs]
    m=res['summary']
    cash_start=D(str(res['seed']['start_wallet_btc']))
    gross_dd,_=dd(gross,cash_start)
    fee_dd,ratio=dd(net,cash_start)
    net_wins=sum(x>0 for x in net)
    assert net_wins==m['net_wins']==2
    assert res['matching']=='strict'
    assert m['unsettled_orders']==2 and m['cutoff_size']==-1480
    assert m['source_boot_and_filled_ledger_writes']==8
    assert m['realized_less_all_fees_btc']<float(sum(net))
    assert abs(sum(gross)-sum(fees)-sum(net)) < D('1e-30')
    row={
        'id':1102,
        'group':'Authored FMZ inverse Bybit grid / '+('primary' if res['delay_ms']==primary else 'sensitivity'),
        'period':'2022-06-01 00:10–00:55 UTC',
        'market':'Bybit BTCUSD inverse perpetual',
        'quote_currency':'BTC',
        'exit':'Filled reduce-side limit orders, including reductions in the inherited short',
        'interval':f'{res["delay_ms"]} ms modeled API delay, 3-second source polling',
        'trades':len(legs),'unsettled':1,
        'gross_wins':sum(x>0 for x in gross),'fee_wins':net_wins,'net_wins':net_wins,
        'gross':float(sum(gross)),'fees':float(sum(fees)),'after_fees':float(sum(net)),
        'net':float(sum(net)),'execution':0,'funding':0,'gross_dd':gross_dd,'fee_dd':fee_dd,
        'net_dd':fee_dd,'net_dd_pct':ratio,'realized_gross':m['realized_gross_btc'],
        'realized_after_fees':m['realized_less_all_fees_btc'],'realized_net':m['realized_less_all_fees_btc']}
    workbook_rows.append(row)
    details.append({'latency_ms':res['delay_ms'],'seed':res['seed'],'raw_causal_checks':c,
                    'closed_win_rate':net_wins/len(legs),'closed_pool_pnl':row,
                    'portfolio_and_execution':m,'final_source_bookkeeping':res['source_grid'],
                    'public_print_confirmed_fill_fragments':res['fills'],
                    'order_acknowledgements':res['decisions']})

report={
    'id':1102,'status':'tested_bounded_same_contract_hypothetical_account',
    'title':'Bybit inverse perpetual dynamic grid',
    'source':{'pinned_revision':'7853bb2bf262c4567ac238d3552d97f0e50cb801','archive_sha256':results['source_hash'],
              'executed_body_sha256':results['body_hash'],'fmz_publisher':'https://www.fmz.com/strategy/365406',
              'archive_and_publisher_match':True,'prior_capture':'fmz-native-round57-1102-bybit-grid.json',
              'original_grid_args':results['published_arguments']},
    'scope':{'market':'Bybit BTCUSD inverse perpetual','interval_utc':[start,end],
       'scope_selection':'Predeclared before forward execution. June 1 is the available sample month start after strategy publication.',
       'boot_portfolio':'0.12 BTC research seed. A synthetic short of 1,475 contracts at $31,796 follows 61.3378% target BTC allocation at the causal start book. This is inherited inventory without an entry fill.',
       'physical_account_model':'One USD per contract, net inverse position, BTC wallet, harmonic cost basis and 1× research collateral envelope. Equity uses archived venue marks.',
       'market_and_fill_model':results['trading_policy'],'funding_applied':False,
       'reason_no_funding':'Archive identifies 08:00 UTC as the next nominal funding event, after cutoff.'},
    'provenance':{'prepared_market_data_sha256':results['pinned_market_data_sha256'],
       'model_receipt_sha256':proof['receipt_sha256'],'independent_verifier_receipt_sha256':sha(root/'verify1102.json'),
       'archive_inputs':data['archives'],
       'venue_rules':{'inverse_pnl':'https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts',
          'post_only':'https://www.bybit.com/en/help-center/article/Post-Only-Order',
          'historic_fee_update':'https://www.bybit.com/fr-FR/learn/bybit-vip/bybit-vip-trading-fees',
          'legacy_api':'https://github.com/bybit-exchange/api-connectors/blob/master/swagger-gen/javascript/README.md',
          'tardis_bybit_capture':'https://docs.tardis.dev/historical-data-details/bybit'}},
    'limitations':[
      'The strategy used a hypothetical portfolio. The original author deployment account and execution remain unavailable.',
      'PostOnly orders passed causal book checks. Fills required later opposite trades beyond the posted price and used at most the observed print quantities. Touch-only fills and the true queue are unresolved.',
      'We matched all staged trades against the official trade ID, quantity, side, price and enclosing UTC second.',
      'Three strategy orders reduced short exposure. The closed ledger allocates later opening maker fees pro rata. Initial inherited inventory has no modeled fee.',
      'The source display assumes a 2.5 bps rebate. The actual simulated wallet applies the March 2022 modeled non-VIP fee of 1 bp.',
      'One net short and two unfilled orders remain. All delay cases share the same realized outcomes and count as a single bounded market scope.',
      'The closed curve follows reductions. The full marked curve includes the residual short and archived mark updates.'
    ],
    'results':details,
}
write(name+'.json',report)
coverage='Unchanged FMZ strategy on exact Bybit BTCUSD books, venue-matched prints and derivative marks. Hypothetical 0.12 BTC and inverse short seed. Three position reductions within one 45-minute window with conservative maker fills.'
write(name+'-workbook.json',{'coverage':[[1102,'Tested · Bybit inverse grid with stated seed and signed tape maker fills',coverage]],
    'results':workbook_rows,'source_report':{'path':'fmz1102-round66/'+name+'.json','sha256':sha(root/(name+'.json'))}})
print(name+'.json',sha(root/(name+'.json')),flush=True)
print(name+'-workbook.json',sha(root/(name+'-workbook.json')),flush=True)
for x in details:
    m=x['portfolio_and_execution']; print(x['latency_ms'],x['closed_pool_pnl']['net'],m['marked_net_btc'],m['marked_dd_ratio'])
