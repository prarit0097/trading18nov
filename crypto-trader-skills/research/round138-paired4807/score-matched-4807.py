import itertools
import json
import math
import sys
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

interval_path, terminal_path, feed_dir, out=map(Path,sys.argv[1:])
def read(path):
    return json.loads(path.read_bytes(),parse_float=D)
def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()
trace=read(terminal_path)
evidence=read(interval_path)
assert hash_file(terminal_path)==evidence['native_proof_sha256']
rows=sorted(evidence['pair_fills'],key=lambda x:x['earliest_close_ms'])
assert len(rows)==139
groups=[]
last=-1
for row in rows:
    if row['earliest_close_ms']>last:
        groups.append([])
    groups[-1].append(row)
    last=max(last,row['latest_close_ms'])
def feasible(sequence):
    t=0
    for row in sequence:
        t=max(t,row['earliest_close_ms'])
        if t>row['latest_close_ms']:
            return False
    return True
orders=[[p for p in itertools.permutations(group) if feasible(p)] for group in groups]
assert all(orders) and math.prod(map(len,orders))<=10000
dd=set()
for order in itertools.product(*orders):
    equity=peak=drawdown=D(0)
    for item in itertools.chain.from_iterable(order):
        equity+=D(item['gross'])
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
    dd.add(drawdown)
assert len(dd)==1
gross_drawdown=dd.pop()
stats=evidence['equal_quantity_slices']
assert gross_drawdown==D(stats['gross_drawdown_earliest_close_order'])
net=D(stats['net'])
assert all(D(x['net'])<0 for x in rows) and net==sum(D(row['net']) for row in rows)
limit_start=trace['start']
marked_start=D(0)
for venue in ('htx','okx'):
    market=read(feed_dir/(venue+'-engine-feed.json'))
    seed=market['data'][0]
    assert seed[0]==limit_start and len(seed[2])==3
    marked_start+=D(15000)+2*seed[2][0][0]*market['detail']['priceTick']
def sums(key):
    return sum(D(x[key]) for x in rows)
assert sums('gross')==D(stats['gross'])
assert sums('fee')==D(stats['fees'])
whole=sum(row['both_sides_fully_matched'] for row in rows)
unmatched=140-whole
native_fee=sum(D(venue['terminal_fee_usdt']) for venue in evidence['venues'].values())
base_end=sum(D(venue['last_observed_btc_including_frozen']) for venue in evidence['venues'].values())
frozen=trace['nativeAdministrativeReads'][0]['reads'][-1]['value']['FrozenBalance']
assert whole==12 and unmatched==128 and base_end-D(4)==D('-1.67172712')
assert native_fee-D(stats['fees'])==D('197.09691111630940')
assert frozen==D('24945.96033192186')
date='2026-12-02 13:00–13:16 UTC'
scope='Recorded HTX and OKX BTC/USDT books in the pinned FMZ offline simulator. Limit and resting behavior use the published engine. The original 2017 BTC/CNY deployment remains separately unresolved.'
summary={'coverage':[[4807,'Tested · HTX and OKX matched BTC/USDT legs',
    'All 280 native orders reconcile to fees and balances. Of 140 paired decisions, 139 had a matched quantity and 12 matched in full. The net matched result was -1,914.84 USDT, with no net wins. Residual inventory changed by -1.67172712 BTC and one HTX buy remained open.']],
    'results':[dict(id=4807,period=date,group='FMZ / paired spot ladder',
        market='HTX + OKX BTC/USDT spot',exit='Equal-quantity portions of opposite legs in each source decision',
        trades=len(rows),unsettled=unmatched,gross_wins=stats['gross_wins'],fee_wins=0,net_wins=0,
        quote_currency='USDT',gross=float(D(stats['gross'])),fees=float(D(stats['fees'])),
        after_fees=float(net),execution=0,net=float(net),gross_dd=float(gross_drawdown),fee_dd=float(-net),
        net_dd=float(-net),net_dd_pct=float(-net/marked_start),realized_gross=float(D(stats['gross'])),
        realized_after_fees=float(net),realized_net=float(net),interval='Native request clock; account-confirmed fill intervals',
        archive_interval='Received trades and 3-level books',order_family='Opposing spot limits',funding=0)],
    'source':'https://www.fmz.com/strategy/30573','scope':scope,
    'fee_note':'Matched fees are prorated from native executed notional within each decision. Fee on residual fills remains separately reported. Replayed prices include matched execution and there is no extra spread surcharge.',
    'count_note':'Unsettled counts groups with an unequal leg quantity or no matching quantity. Matched portions of unequal groups are included in the 139 scored lots.',
    'drawdown':{'basis':'Cumulative matched realized P&L starting at zero. Percentage uses combined initial marked seed at each venue’s first bid.',
        'opening_marked_usdt':str(marked_start),'admissible_close_sequences':math.prod(map(len,orders)),
        'gross_drawdown_all_sequences':str(gross_drawdown),'net_drawdown_all_sequences':str(-net),
        'reason_net_invariant':'Every scored matched lot was negative after fees.'},
    'strict_equal_group_only':evidence['whole_hedges'],
    'residual':{'unsettled_groups':unmatched,'BTC_inventory_change_after_all_fills':str(base_end-D(4)),
      'HTX_resting_buy_id':140,'HTX_resting_buy_frozen_usdt':str(frozen),'residual_fills_fees_usdt':str(native_fee-D(stats['fees'])),
      'all_fills_fees_usdt':str(native_fee)},
    'proof_sha256':{path.name:hash_file(path) for path in (terminal_path,interval_path)}}
out.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'scored_lots':len(rows),'gross':stats['gross'],'after_fees':stats['net'],'drawdown':summary['drawdown'],'residual':summary['residual']},indent=2))
