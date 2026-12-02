from bisect import bisect_right
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json

root=Path(__file__).parent
def data(name): return json.loads((root/name).read_bytes(),parse_float=D)
def digest(name): return sha256((root/name).read_bytes()).hexdigest()
def when(ms):return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat(timespec='milliseconds')
engine=data('official-engine-first-cycle.json')
tape=data('native-engine-weekly-tape.json')
native_receipts=data('last-week-native-receipts.json')
book=[r for r in tape['data'] if r[1]]
times=[r[0] for r in book]
assert engine['reason']=='first authored realized cycle' and engine['finished']
assert engine['tape_sha256']==digest('native-engine-weekly-tape.json')
post=engine['post']
end=post['clock']
assert post['orders']==post['positions']==[] and post['account']['FrozenStocks']==0
assert len(engine['profits'])==1 and end==engine['profits'][0][0]==1788480448685
assert [o['Id'] for o in post['history']]==list(range(1,6))
p={o['Id']:o for o in post['history']}
assert [(o['Status'],o['Amount'],o['DealAmount']) for o in p.values()]==[(1,1,1),(2,1,0),(1,1,1),(1,2,2),(1,2,2)]
witnesses=[]
trading=[]
for id_,rate in ((1,D('.0005')),(3,D('.0005')),(4,D('.0005')),(5,D('.0002'))):
    o=p[id_]
    assert o['Status']==1 and o['DealAmount']==o['Amount']
    test=o['Price']*10
    if id_==5:
        match=next(r for r in book if o['Time']<r[0]<end and r[1][0][0]<test and r[1][0][1]>=o['Amount']*10)
        assert match[0]==1788480448285
        assert all(r[1][0][0]>test for r in book if o['Time']<=r[0]<match[0])
        fill_time=match[0]
        side='ask'
    else:
        match=book[bisect_right(times,o['Time'])-1]
        quote=match[1 if o['Type']==0 else 2][0]
        assert D(quote[0])/10==o['AvgPrice'] and D(quote[1])/10>=o['Amount']
        assert test>=quote[0] if o['Type']==0 else test<=quote[0]
        fill_time=o['Time']
        side='ask' if o['Type']==0 else 'bid'
    quote=match[1 if side=='ask' else 2][0]
    fee=D(o['Amount'])*100/o['AvgPrice']*rate
    assert o['Price']*10==int(o['Price']*10)
    trading.append((fill_time,o,fee))
    witnesses.append({
       'order_id':id_,'order_type':'buy' if o['Type']==0 else 'sell','offset':'open' if not o['Offset'] else 'close',
       'accepted_model_clock':when(o['Time']),'quote_clock':when(match[0]),'model_fill_mark_clock':when(fill_time),
       'quote_side':side,'top_resting_venue_price':str(D(quote[0])/10),'top_resting_venue_contracts':str(D(quote[1])/10),
       'model_contracts':o['DealAmount'],'stored_limit_usd':str(o['Price']),'model_fill_usd':str(o['AvgPrice']),
       'assumed_fee_rate':str(rate),'calculated_fee_btc':str(fee),
    })
assert all(b[2][0][0]<p[2]['Price']*10 for b in book if p[2]['Time']<=b[0]<=1788480007200)
assert not any(r[6] for r in tape['data'] if r[0]<=end)
entry1,exit1,entry2,exit2=[p[i]['AvgPrice'] for i in (1,3,4,5)]
long_gross=D(100)*(1/entry1-1/exit1)
short_gross=D(200)*(1/exit2-1/entry2)
gross=long_gross+short_gross
fee=sum(r[2] for r in trading)
net=gross-fee
assert abs(net-(post['account']['Stocks']-1))<D('1e-15')
net1=long_gross-trading[0][2]-trading[1][2]
net2=short_gross-trading[2][2]-trading[3][2]
assert net1<0<net2 and abs(net1+net2-net)<D('1e-26')
gross_cash,fees_charged,holding=D(1),D(0),None
series=[]
def eq(book_row):
    if not holding:
        return gross_cash,gross_cash-fees_charged
    n,price,side=holding
    exit_mark=D(book_row[2 if side==0 else 1][0][0])/10
    unreal=D(n)*100*(1/price-1/exit_mark)*(1 if side==0 else -1)
    return gross_cash+unreal,gross_cash+unreal-fees_charged
events=iter(trading)
proceed=next(events,None)
series=[(book[0][0],D(1),D(1))]
for r in book:
    if r[0]>end: break
    while proceed and proceed[0]<=r[0]:
        t,o,charge=proceed
        known=book[bisect_right(times,t)-1]
        series.append((t,*eq(known)))
        if o['Offset']:
            n,price,side=holding
            assert n==o['Amount'] and side!=o['Type']
            gross_cash+=D(n)*100*(1/price-1/o['AvgPrice'])*(1 if side==0 else -1)
            holding=None
        else:
            assert holding is None
            holding=(o['Amount'],o['AvgPrice'],o['Type'])
        fees_charged+=charge
        series.append((t,*eq(known)))
        proceed=next(events,None)
    series.append((r[0],*eq(r)))
assert proceed is None and holding is None and abs(series[-1][2]-(1+net))<D('1e-26')
def drawdown(grid,column):
    peak,dd,dd_pct=D(1),D(0),D(0)
    for r in grid:
        peak=max(peak,r[column])
        dd=max(dd,peak-r[column])
        dd_pct=max(dd_pct,(peak-r[column])/peak*100)
    return dd,dd_pct
gross_dd,_=drawdown(series,1)
net_dd,net_dd_pct=drawdown(series,2)
settle=native_receipts['final-week-delivery']['response']['data'][0]
assert int(settle['ts'])==1788508800000 and settle['details'][0]['insId']=='BTC-USD-260904'
assert settle['details'][0]['px']=='80758.0793433037220285'
boundary={
 'side_rules':'Inverse executable BTC valuation using top bid for a long and top ask for a short on each causal native quote; charges modeled maker/taker fees at fills. The passive fill is marked at the first strictly through quote with sufficient size.',
 'valuation_rows':len(series),'gross_max_drawdown_btc':str(gross_dd),'net_max_drawdown_btc':str(net_dd),
 'net_max_drawdown_pct':str(net_dd_pct),'long_cycle_gross_btc':str(long_gross),'short_reversal_gross_btc':str(short_gross),
 'long_cycle_net_btc':str(net1),'short_reversal_net_btc':str(net2),'gross_btc':str(gross),'fees_btc':str(fee),'net_btc':str(net),
 'native_final_btc':str(post['account']['Stocks']),'reference_one_btc_passive_balance':1,
}
check={'strategy_id':4762,'closed_authored_sequences':1,'closed_position_legs':2,
 'execution_book_witnesses':witnesses,'canceled_unfilled_target_id':2,
 'source_profit_recognition_utc':when(end),'last_trade_before_open':data('tape-derivation.json')['last_pre_start_trade'],
 'trades_printed_in_executed_window':0,'final_exchange_delivery_after_cycle':settle,
 'inverse_accounting':boundary,'engine_proof_sha256':digest('official-engine-first-cycle.json')}
(root/'independent-last-week-cycle.json').write_text(json.dumps(check,indent=2)+'\n',encoding='utf-8')
print(json.dumps(boundary))
