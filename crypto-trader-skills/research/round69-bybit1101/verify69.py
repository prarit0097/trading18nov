from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import csv,gzip,json,math

here=Path(__file__).resolve().parent
archive=here.parent.parent/'round66'/'bybit1102'
sha=lambda x:sha256(x).hexdigest()
def read_json(path):
    return json.loads(Path(path).read_bytes())
def filesha(path):
    with Path(path).open('rb') as f:
        return __import__('hashlib').file_digest(f,'sha256').hexdigest()
def G(x):
    return D(str(x))
def approx(a,b,tol=D('1e-13')):
    assert abs(G(a)-G(b))<=tol,(a,b)
def feed(path):
    with gzip.open(path,'rt',newline='') as f:
        for row in csv.DictReader(f):
            assert row['symbol']=='BTCUSD'
            clocks=(int(row['timestamp']),int(row['local_timestamp']))
            yield max(clocks),row

first=(here/'receipt1101.json.gz').read_bytes()
repeat=(here/'repeat1101.json.gz').read_bytes()
assert first==repeat
report=json.loads(gzip.decompress(first))
pre=read_json(here/'scope1101.json')
assert report['alternate_phase']==pre
assert pre['independent_signed_trade_matches_through_scope_bound']==4800
assert pre['start_us']==1654042800000000
assert pre['maximum_end_us']<pre['next_funding_utc_us']
market_bytes=(here/'input1102.json.gz').read_bytes()
assert sha(market_bytes)==report['market_input_sha256']
market=json.loads(gzip.decompress(market_bytes))
for artifact in ('book','quotes','official_trade_crosscheck','trades','marks'):
    data=market['archives'][artifact]
    assert filesha(archive/data['artifact'])==data['sha256']
assert report['source_sha256']=='9cab3994c5fc171d692e601595d51bb6f31c376c9540d9fe50ac86ef574550ea'

def verify_selection(c):
    l2=feed(archive/'l2.csv.gz')
    quote_rows=feed(archive/'quotes.csv.gz')
    bt,b_row=next(l2)
    qt,q_row=next(quote_rows)
    last_q=None
    latest_snapshot=None
    bids,asks={},{}
    fills=[]
    count=0
    for order in c['source_order_requests']:
        accepted=order['accepted_us']
        assert accepted-order['sent_us']==c['latency_ms']*1000
        assert pre['start_us']<=order['sent_us']<=accepted<pre['maximum_end_us']
        while bt<=accepted:
            if b_row['is_snapshot']=='true' and latest_snapshot!=bt:
                bids,asks={},{}
                latest_snapshot=bt
            book=bids if b_row['side']=='bid' else asks
            px=G(b_row['price'])
            qty=int(b_row['amount'])
            if qty: book[px]=qty
            else: book.pop(px,None)
            bt,b_row=next(l2)
        while qt<=accepted:
            last_q=qt,q_row
            qt,q_row=next(quote_rows)
        assert last_q and accepted-last_q[0]<=pre['causal_taker_policy']['max_quote_age_us']
        assert q_row['symbol']=='BTCUSD'
        qstamp,q_data=last_q
        reported=order['staged_quote']
        assert qstamp==reported[0]
        assert 2*G(q_data['bid_price'])==reported[3] and 2*G(q_data['ask_price'])==reported[4]
        assert max(bids)<min(asks)
        assert [int(max(bids)*2),int(min(asks)*2)]==order['full_book_best']
        close=order['direction']=='closebuy'
        assert order['action']==('Sell' if close else 'Buy')
        assert order['input_price']==-1 and order['size']>0
        ladder=bids if close else asks
        remainder=order['size']
        predicted=[]
        for px in sorted(ladder,reverse=close):
            bound=G(order['price_guard_usd'])
            if px<bound if close else px>bound:
                break
            q=min(ladder[px],remainder)
            if q<=0:continue
            predicted.append((px,q,ladder[px]))
            remainder-=q
            if not remainder:break
        assert remainder==0 and order['status']=='filled'
        assert predicted==[(G(f['price']),f['quantity'],f['level_recorded_qty']) for f in order['fills']]
        assert all(f['level_consumed_prior']==0 for f in order['fills'])
        fills.extend(order['fills'])
        count+=1
    assert fills==c['fill_fragments']
    return count

def verify_bars(c):
    on_times={int(x['partial_bar_time'][11:13])*60+int(x['partial_bar_time'][14:16]):x for x in c['reads']}
    flags=c['chart']
    for r in c['reads']:
        partial=int(r['partial_bar_time'][11:13])*60+int(r['partial_bar_time'][14:16])
        assert r['utc_us']>=(pre['day_us']+partial*60_000_000)
        assert len(r['prior_closes'])==10
    for flag in flags:
        minute=(flag['bar_ms']-pre['day_us']//1000)//60000
        assert flag['utc_us']>=flag['bar_ms']*1000
        if flag['key'] in ('OL','CL'):
            r=on_times[minute]
            w=list(map(G,r['prior_closes']))
            latest=w[-1]
            assert latest>sum(w[-5:])/5
            assert latest>sum(w)/10
            assert latest>w[-6]
    final=c['source_final']
    assert final['startTime'] is None
    if c['virtual']:
        assert final['barCnt']==16 and not any(x['key']=='EXT' for x in flags)
        assert c['termination']=='predeclared research cutoff' and final['holdAmount']==2500
        assert not any(x['type']=='operator_stop_fixture' for x in c['commands'])
    else:
        assert final['barCnt']==13 and final['holdAmount']==0 and c['termination']=='source returned'
        assert sum(x['key']=='EXT' for x in flags)==1
        assert len([x for x in c['commands'] if x['type']=='operator_stop_fixture'])==1
        assert len([x for x in c['attach'] if x['kind']=='authored open-list check'])==1

def summary(c):
    fills=verify_selection(c)
    verify_bars(c)
    rate=D('0.0006')
    boot=D('0.2')
    wallet=boot
    gross=D(0)
    fees=D(0)
    position=0
    cost_inverse=D(0)
    carried_fees=D(0)
    cohorts=[]
    remaining=set()
    for order in c['source_order_requests']:
        gross_group,fee_group,opening_group=D(0),D(0),D(0)
        size_group=0
        is_close=order['direction']=='closebuy'
        for f in order['fills']:
            size,px=f['quantity'],G(f['price'])
            fee=D(size)/px*rate
            pnl,open_fee=D(0),D(0)
            if is_close:
                assert position>=size>0
                average_inverse=cost_inverse/position
                pnl=size*(average_inverse-1/px)
                open_fee=carried_fees*size/position
                carried_fees-=open_fee
                cost_inverse-=size*average_inverse
                position-=size
                if not position:
                    cost_inverse=D(0)
                    carried_fees=D(0)
            else:
                cost_inverse+=size/px
                position+=size
                carried_fees+=fee
            gross+=pnl
            fees+=fee
            wallet+=pnl-fee
            size_group+=size
            gross_group+=pnl
            fee_group+=fee
            opening_group+=open_fee
            approx(f['realized_gross_btc'],pnl)
            approx(f['charged_fee_btc'],fee)
            approx(f['allocated_entry_fee_btc'],open_fee)
            assert f['post_inventory']==position
            if position:
                approx(f['post_entry'],D(position)/cost_inverse,D('1e-8'))
        if is_close:
            cohorts.append({'id':order['id'],'size':size_group,'gross':gross_group,'initial_fee':opening_group,'exit_fee':fee_group,'net':gross_group-opening_group-fee_group})
    assert len(cohorts)==1
    match=c['settled_reduction_orders'][0]
    assert cohorts[0]['size']==match['contracts']
    for key,w in [('gross','gross_btc'),('initial_fee','entry_fees_btc'),('exit_fee','exit_fee_btc'),('net','settled_net_btc')]:
        approx(cohorts[0][key],match[w])
    approx(c['final']['wallet_btc'],wallet)
    approx(c['final']['realized_gross_btc'],gross)
    approx(c['final']['all_fees_btc'],fees)
    approx(c['metrics']['remaining_open_fees_btc'],carried_fees)
    assert c['final']['contracts']==position
    unrealized=cost_inverse-position/G(c['final']['mark']) if position else D(0)
    approx(c['final']['unrealized_btc'],unrealized)
    approx(c['final']['equity_btc'],wallet+unrealized)
    prior=c['balances'][0]['utc_us']
    peak=boot
    dd=D(0)
    dd_pct=D(0)
    for row in c['balances']:
        assert prior<=row['utc_us'] and row['mark_timestamp_us']<=row['utc_us']
        value=G(row['wallet_btc'])+(row['contracts']*(1/G(row['entry_harmonic_usd'])-1/G(row['mark'])) if row['contracts'] else 0)
        approx(row['equity_btc'],value)
        assert value>G(row['initial_margin_envelope_btc'])
        assert row['contracts']<=5000
        peak=max(peak,value)
        dd=max(dd,peak-value)
        dd_pct=max(dd_pct,(peak-value)/peak)
        prior=row['utc_us']
    approx(c['metrics']['full_marked_dd_btc'],dd)
    return {
      'latency_ms':c['latency_ms'],'virtual':c['virtual'],'n_reconstructed_market_orders':fills,'n_settled_cohorts':len(cohorts),
      'closed_gross_btc':float(cohorts[0]['gross']),'closed_net_btc':float(cohorts[0]['net']),
      'total_fees_btc':float(fees),'closed_wins':sum(x['net']>0 for x in cohorts),
      'gross_wins':sum(x['gross']>0 for x in cohorts),'closed_net_drawdown_btc':float(max(D(0),-cohorts[0]['net'])),
      'full_marked_dd_btc':float(dd),'full_marked_dd_frac':float(dd_pct),
      'terminal_marked_pnl_btc':float(wallet+unrealized-boot),'end_contracts':position,
      'cutoff_us':c['final']['utc_us'],'settlement_us':match['utc_us'],
    }
summaries=[summary(c) for c in report['cases']+[report['virtual_control']]]
assert all(s['closed_wins']==0 for s in summaries)
out={'id':1101,'replay_deterministic':True,'receipt_sha256':sha(first),'signed_trade_matches_to_official_archive':4800,
     'independent_book_reader_checks_all_submissions':True,'independent_decimal_reconciles_fee_and_marked_equity':True,
     'validation':summaries}
(here/'verify1101.json').write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps(out))
