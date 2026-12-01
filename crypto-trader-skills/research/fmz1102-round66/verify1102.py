"""Verify causal maker order behavior and every measured inverse ledger field."""
from bisect import bisect_left,bisect_right
from collections import defaultdict
from decimal import Decimal as D
import gzip,hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).parent

def read(n):
    with gzip.open(ROOT/n,'rt') as f: return json.load(f)
def sha(n):
    with (ROOT/n).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def eq(x,y,eps=1e-10):
    assert math.isclose(float(x),float(y),rel_tol=0,abs_tol=eps),(x,y)
def d(x): return D(str(x))
def marks_find(data,clock,clocks):
    return data[bisect_right(clocks,clock)-1]

market=read('input1102.json.gz')
native=read('receipt1102.json.gz')
assert native['pinned_market_data_sha256']==sha('input1102.json.gz')
assert sha('receipt1102.json.gz')==sha('repeat1102.json.gz')
assert native['matching']=='strict' if 'matching' in native else True
assert native['scope']==[market['scope_start_us'],market['scope_end_us']]
begin,end=native['scope']
policy=native['trading_policy']
assert policy['madeFee']==.0001
assert len(market['trades'])==market['archives']['official_trade_crosscheck']['rows_used']==7358
assert not any(begin<int(t)<=end for t in market['funding_nominal_times'])
for dataset in market['archives'].values():
    assert sha(dataset['artifact'])==dataset['sha256']
qclocks=[r[0] for r in market['quotes']]
mclocks=[r[0] for r in market['mark_prices']]
tclocks=[r[0] for r in market['trades']]

def verify(r):
    delay=r['delay_ms']*1000
    rows=r['requests']
    assert all(a['sent']+delay==a['at'] and a['at']<=b['sent'] for a,b in zip(rows,rows[1:]))
    actions=[x for x in rows if x['method']=='POST']
    assert len(actions)==len(r['decisions'])
    assert all(x['args']['symbol']=='BTCUSD' for x in actions)
    bid,ask=(dict(market['book_before_warmup'][s]) for s in ('bid','ask'))
    cursor=0
    for a,order in zip(actions,r['decisions'],strict=True):
        while cursor<len(market['book']) and market['book'][cursor][0]<=a['at']:
            _,ex,actual,reset,side,px,qty=market['book'][cursor]
            if reset: bid.clear(); ask.clear()
            table=bid if side==1 else ask
            if qty: table[px]=qty
            else: table.pop(px,None)
            assert max(ex,actual)<=a['at']
            cursor+=1
        assert cursor-1==order['observed_book_index']
        p=order['limit']*2
        assert order['qty']==int(a['args']['qty'])>=1
        assert order['limit']==int(a['args']['price']) and a['args']['time_in_force']=='PostOnly'
        assert order['side']==(1 if a['args']['side']=='Buy' else -1)
        assert order['accepted']==a['at']
        assert (p<min(ask) if order['side']>0 else p>max(bid))
        assert order['observed_bbo']==[max(bid)/2,min(ask)/2]
        q=marks_find(market['quotes'],a['at'],qclocks)
        assert q[0]<=a['at'] and a['at']-q[0]<=policy['freshQuoteAge']
        assert q[3]/2==float(order['quote_bbo']['bid_price']) and q[4]/2==float(order['quote_bbo']['ask_price'])
        expected=bid if order['side']>0 else ask
        visible=p>=min(bid) if order['side']>0 else p<=max(ask)
        assert order['visibleQueueAtSubmit']==(expected.get(p,0) if visible else None)
    assert all(x['id'] in {r['id'] for r in r['decisions']} for x in r['final_orders'])
    expected_fills=[]
    for order in r['final_orders']:
        accepted=order['accepted']; close=order.get('canceled_us',end)
        bias=order['side']
        remaining=order['qty']
        port=market['trades'][bisect_right(tclocks,accepted):bisect_right(tclocks,close)]
        assert accepted<=close
        if close!=end:
            assert any(row['at']==close and row['method']=='CANCEL' and row['args']['id']==order['id'] for row in rows)
        for trade in port:
            visible,exchange,recv,side,price,qty,_=trade
            if exchange<=accepted or side==bias or (price-2*order['limit'])*bias>=0: continue
            used=min(qty,remaining)
            assert used>0 and price!=2*order['limit']
            expected_fills.append([order['id'],trade,used,remaining-used])
            remaining-=used
            if not remaining: break
        assert remaining==order['remaining']
    actual_fills=[[f['id'],f['public_trade'],f['qty'],f['remaining']] for f in r['fills']]
    assert sorted(expected_fills,key=lambda x:(x[1][0],x[0]))==sorted(actual_fills,key=lambda x:(x[1][0],x[0]))
    debits=defaultdict(int)
    for _,trade,qty,_ in actual_fills:
        debits[trade[-1]]+=qty
        assert debits[trade[-1]]<=trade[-2]
    s=r['seed']
    q=marks_find(market['quotes'],begin,qclocks)
    price=math.floor(q[3]/2)/2+math.floor(q[4]/2)/2
    assert price==s['seed_entry_price'] and q==s['quote']
    target=(60000-price)/90000+.3
    eq(s['base_asset_share'],target)
    wallet=d(market['boot_wallet_btc'])
    pos=-round((1-target)*float(wallet)*price)
    assert pos==-s['short_usd_qty']==-1475
    avg=d(price)
    realized=D(0); sumfee=D(0); fee_pool=D(0)
    init_mark=d(marks_find(market['mark_prices'],begin,mclocks)[3])
    init_equity=wallet+pos*(1/avg-1/init_mark)
    eq(init_equity,s['absolute_mark_pnl_is_from_initial_equity'])
    snapshots=[(begin,wallet,pos,avg,realized)]
    closed={}
    for f in r['fills']:
        assert pos==f['old_pos']
        eq(avg,f['old_entry'])
        delta=f['side']*f['qty']
        px=d(f['price'])
        fee=f['qty']/px*d(policy['madeFee'])
        closes=min(abs(pos),f['qty']) if pos*delta<0 else 0
        assert closes==f['closed_qty']
        pnl=closes*(1/avg-1/px)*(1 if pos>0 else -1) if closes else D(0)
        if closes:
            old_fee=fee_pool*closes/abs(pos)
            fee_pool-=old_fee
            close_fee=fee*closes/f['qty']
            totals=closed.setdefault(f['id'],{'gross':D(0),'fees':D(0),'qty':0,'t':0})
            totals['gross']+=pnl
            totals['fees']+=old_fee+close_fee
            totals['qty']+=closes
            totals['t']=f['public_trade'][0]
        if pos*delta>0:
            avg=(abs(pos)+f['qty'])/(abs(pos)/avg+f['qty']/px)
        if not pos or (pos*delta<0 and f['qty']>abs(pos)): avg=px
        pos+=delta
        if not pos: avg=D(0)
        fee_pool+=fee*(f['qty']-closes)/f['qty']
        realized+=pnl
        sumfee+=fee
        wallet+=pnl-fee
        eq(fee,f['fee'])
        eq(pnl,f['gross'])
        snapshots.append((f['public_trade'][0],wallet,pos,avg,realized))
    cursor=0
    peak=init_equity
    max_dd=D(0)
    for obs in r['ledger']:
        while cursor+1<len(snapshots) and snapshots[cursor+1][0]<=obs['time'] and snapshots[cursor][2]!=obs['size']:
            cursor+=1
        if cursor+1<len(snapshots) and snapshots[cursor+1][0]<obs['time']:
            cursor=bisect_left([x[0] for x in snapshots],obs['time'])-1
        when,wallet_so_far,q,a,real=snapshots[cursor]
        assert when<=obs['time'] and q==obs['size']
        mx=d(marks_find(market['mark_prices'],obs['time'],mclocks)[3])
        equity=wallet_so_far+(q*(1/a-1/mx) if q else 0)
        eq(mx,obs['mark'])
        eq(equity,obs['equity'])
        eq(wallet_so_far,obs['wallet'])
        eq(real,obs['realized'])
        assert equity>d(obs['margin'])
        peak=max(peak,equity)
        max_dd=max(max_dd,(peak-equity)/peak)
    m=r['summary']
    eq(m['total_maker_fees_btc'],sumfee)
    eq(m['realized_gross_btc'],realized)
    eq(m['realized_less_all_fees_btc'],realized-sumfee)
    eq(m['marked_dd_ratio'],max_dd)
    final_equity=wallet+pos*(1/avg-1/d(marks_find(market['mark_prices'],end,mclocks)[3]))
    eq(m['marked_net_btc'],final_equity-init_equity)
    assert m['closed_reduction_orders']==len(closed) and m['cutoff_size']==pos
    assert m['matched_contract_qty']==sum(x[2] for x in actual_fills)
    closed_groups=[]
    for ident,rdata in closed.items():
        closed_groups.append({'id':ident,'closed_quantity':rdata['qty'],'fill_visible_us':rdata['t'],
                          'gross':str(rdata['gross']),'fees_allocated':str(rdata['fees']),
                          'net':str(rdata['gross']-rdata['fees'])})
    print('Verified',r['delay_ms'],'ms',len(actions),'quotes',len(actual_fills),'strict fills',len(closed_groups),'closed reductions',flush=True)
    return {'delay_ms':r['delay_ms'],'verified_post_only_orders':len(actions),'verified_strict_fill_fragments':len(actual_fills),
       'verified_mark_observations':len(r['ledger']),'closed_groups_with_pro_rata_maker_fees':closed_groups}

proof={'receipt_sha256':sha('receipt1102.json.gz'),'staged_data_sha256':sha('input1102.json.gz'),'checks':[verify(r) for r in native['results']]}
(ROOT/'verify1102.json').write_text(json.dumps(proof,indent=2)+'\n')
