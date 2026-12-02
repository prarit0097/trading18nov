from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json

p=Path(__file__).parent
def load(name):
    return json.loads((p/name).read_bytes(),parse_float=D)
def full_sha(name):
    return sha256((p/name).read_bytes()).hexdigest()
def iso(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec='milliseconds')
run=load('first-minute-official-exact-numeric.json')
probe=load('initial-pair-probe-numeric.json')
bool_run=load('first-minute-official-exact.json')
for k in ('operations','orderCalls','logs','requests','reason'):
    assert run[k]==bool_run[k]
for k in ('Snapshots','RuntimeLogs','Time','Status','Finished','TaskStatus','BacktestStatus'):
    assert run['joined'][k]==bool_run['joined'][k]
assert run['parameters']['jizhun']==run['parameters']['lirun']==1
assert run['reason']=='FMZ native EOF' and run['joined']['Finished']
assert run['start']==1796216400000 and run['end']==1796216460000
labels=['HTX','OKX']
native=[r for r in run['joined']['RuntimeLogs'] if r[2] in (0,1)]
assert len(native)==len(run['orderCalls'])==46
assert probe['orderCalls']==run['orderCalls'][:2]
for req,r in zip(run['orderCalls'],native):
    assert req['end']==r[1] and labels[r[3]-1]==req['venue']
    assert ('Buy' if r[2]==0 else 'Sell')==req['method']
    if not req['async']:
        assert req['result']==r[4]
assert all([r[4] for r in native if r[3]==i]==list(range(1,24)) for i in (1,2))
clock,snapshot=run['joined']['Snapshots'][-1]
assert clock==run['end']
initial=[]
for venue,row in zip(labels,probe['inspected']):
    order=row['order']
    assert row['venue']==venue and order['Id']==1 and order['Status']==1 and order['DealAmount']==D('.02')
    assert order['Time']==next(r[1] for r in native if labels[r[3]-1]==venue)
    notional=order['AvgPrice']*order['DealAmount']
    cash=row['account']['Balance']
    fee=D(15000)-cash-notional if order['Type']==0 else notional-(cash-D(15000))
    assert fee==notional*D('.002')
    initial.append({'venue':venue,'side':'buy' if order['Type']==0 else 'sell',
      'order_id':order['Id'],'ack_time_utc':iso(order['Time']),
      'normalized_limit_usdt':str(order['Price']),'modeled_fill_price_usdt':str(order['AvgPrice']),
      'filled_btc':str(order['DealAmount']),'fee_usdt':str(fee),'notional_usdt':str(notional)})
gross=D(initial[1]['notional_usdt'])-D(initial[0]['notional_usdt'])
initial_fees=sum(D(x['fee_usdt']) for x in initial)
assert gross==D('-.0366') and initial_fees==D('4.8026492')
terminal={}
for venue,ex in zip(labels,snapshot):
    assert venue==ex['Id']
    assets={x['Currency']:x for x in ex['Assets']}
    st=ex['Symbols']['BTC_USDT']['TradeStatus']
    btc=assets['BTC'];usdt=assets['USDT']
    assert btc['Amount']+btc['FrozenAmount']==D(2)+st['BuyDealAmount']-st['SellDealAmount']
    assert st['BuyOrderCount']+st['SellOrderCount']==23
    terminal[venue]={
      'model_bought_btc':str(st['BuyDealAmount']), 'model_sold_btc':str(st['SellDealAmount']),
      'submitted_buys':st['BuyOrderCount'],'submitted_sells':st['SellOrderCount'],
      'available_btc':str(btc['Amount']),'frozen_btc':str(btc['FrozenAmount']),
      'available_usdt':str(usdt['Amount']),'frozen_usdt':str(usdt['FrozenAmount']),
      'total_usdt_commission':str(usdt['Commission']),
    }
fee_total=sum(D(x['total_usdt_commission']) for x in terminal.values())
delta=sum(D(x['available_btc'])+D(x['frozen_btc']) for x in terminal.values())-D(4)
assert fee_total==D('122.81312007943') and delta==D('-.05456427')
report={
 'round':137,'id':4807,
 'coverage':[[4807,'Pending · exact dual-venue simulator replay leaves open orders and unmatched inventory',
   'The unchanged source ran on native public HTX and OKX BTC/USDT captures for December 2, 2026 13:00–13:01 UTC. FMZ recognized 46 order submissions. Both initial simulated legs filled, with 4.8026492 USDT combined fees. Later orders and unbalanced inventory remained at cutoff. No complete result for the fixed successor-market configuration.']],
 'results':[],
 'source':'https://www.fmz.com/strategy/30573',
 'official_engine':'https://github.com/fmzquant/backtest_javascript/tree/342baf9e74fdf83f3ef0b4c010200b1c3ddb9924',
 'execution_clock':[iso(run['start']),iso(run['end'])],
 'funding_and_simulated_fees':run['funded'],'numeric_author_parameters':run['parameters'],
 'numeric_comparison':'All 46 requests, every instrumented API observation, and all native order records and venue snapshots are identical to the earlier boolean harness.',
 'source_port_protocol':{
   'venue_roles':'Current HTX and OKX spot, with per-venue offline account funding. Historical deployment and BTC/CNY fills remain distinct.',
   'time':'Raw exchange snapshots and prints become eligible by collector receipt clocks, preserving order within each venue feed. Native FMZ exchanges advance the simulation clock by their normal request delays. The prior interception adapter’s independently modeled delays are different.',
   'quantity':'Converter retains 3 levels. One HTX depth amount and one HTX print quantity were rounded down to HTX venue precision. OKX source quantities remain exact.',
   'orders':'Native engine normalizes limits and models full fills when its rules match. Native submission logs identify every order but lack complete per-order fill detail. The initial pair was re-run with identical calls and queried through GetOrder in an isolated diagnostic fork.',
   'ports':'The FMZ trading source and strategy entry point were unchanged. No remote accounts, live orders or order acknowledgments.',
 },
 'initial_pair_fork':{'legs':initial,'gross_usdt':str(gross),'fee_usdt':str(initial_fees),'quote_delta_after_fees_usdt':str(gross-initial_fees)},
 'terminal_full_minute':{'orders_recognized':len(native),'quote_fees_usdt':str(fee_total),'btc_inventory_change_including_frozen':str(delta),'venues':terminal},
 'proofs':{x:full_sha(x) for x in [
   'run-exact-dual-4807.cjs','probe-initial-pair-4807.cjs','first-minute-official-exact-numeric.json','initial-pair-probe-numeric.json',
   'first-minute/engine-feed-manifest.json','analyze-first-minute.py',
 ]},
}
out=p/'round137-4807-first-minute-exact-fmz.json'
out.write_text(json.dumps(report,ensure_ascii=True,indent=2,default=str)+'\n',encoding='utf-8')
print(out,full_sha(out.name))

