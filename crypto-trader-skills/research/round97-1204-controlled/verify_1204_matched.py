from bisect import bisect_right
from decimal import Decimal, ROUND_DOWN
from hashlib import sha256
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from zipfile import ZipFile
import csv
import gzip
import io
import json
import sys

ROOT = Path(__file__).resolve().parent
PRIOR = Path(sys.argv[1])
D = lambda x: Decimal(str(x))
ZERO = D(0)
LOT = {1:D('.0001'),2:D('.00001')}
FEE = D('.00075')
BNB_SEED = D('.1')
FROZEN = '2d476fb3ab4bc6aae3877378d6d94eaa02a42e590d8ccbd3c6ccd9ce38edcb54'
R96_COPY = 'fmz-native-round96-1204-maker-btc-dust.json'
assert sha256((PRIOR/R96_COPY).read_bytes()).hexdigest() == FROZEN

sys.dont_write_bytecode = True
helper = spec_from_file_location('prior', PRIOR/'independent_1204_dai.py')
prior = module_from_spec(helper)
helper.loader.exec_module(prior)
prior.same(D(0),D(0))


def load_bnb():
    path = ROOT/'BNBDAI-trades-2022-07-01.zip'
    proofs = json.loads((ROOT/'bnb-fee-input1204.json').read_bytes())
    assert sha256(path.read_bytes()).hexdigest() == proofs[path.name]['sha256']
    assert (ROOT/(path.name+'.CHECKSUM')).read_text().split()[0] == proofs[path.name]['sha256']
    with ZipFile(path) as z, z.open(z.namelist()[0]) as b:
        records = [(int(r[4])*1000,D(r[1]),r[0]) for r in csv.reader(io.TextIOWrapper(b,encoding='utf8'))]
    assert records==sorted(records,key=lambda r:r[0])
    return [x[0] for x in records],records


def assess(case,books,official,bnb):
    if not case['active']:
        assert not (case['makerOrders'] or case['hedgeOrders'])
        return {'scope':'published Test', 'orders':0}
    assert len(case['makerOrders'])==1
    maker=case['makerOrders'][0]
    assert maker['status']==1 and maker['filled']==2
    assert prior.seek(books[0],maker['accepted'])[2][0][0]>D(maker['limit'])
    seed=D(case['initialQuoteCash']).quantize(D('.01'))
    eth, btc, cumulative_cash, dai_fee = ZERO,ZERO,ZERO,ZERO
    bnb_debit=ZERO
    fees=[]
    states=[]
    execution=[]
    used={}
    def fee(t,dai,leg):
        nonlocal dai_fee,bnb_debit
        times,raw=bnb
        k=bisect_right(times,t)-1
        clock,value,trade_id=raw[k]
        assert 0<=t-clock<=10_000_000
        debit=dai/value
        bnb_debit+=debit
        dai_fee+=dai
        fees.append({'leg':leg,'dai_equivalent':str(dai),'bnb':str(debit),
                     'bnb_dai_trade_id':trade_id,'conversion_age_us':t-clock,
                     'historical_bnb_dai_price':str(value)})
        assert bnb_debit<=BNB_SEED
    for item in case['sourceFills']:
        received,event,trade_id,side,px,cap=item['witness']
        assert official[trade_id]==(event,D(px),D(cap),side)
        assert maker['accepted']<event<=received
        assert side=='sell' and D(px)<D(maker['limit'])
        qty, price=D(item['take']),D(maker['limit'])
        assert qty<=D(cap)
        eth+=qty
        cumulative_cash-=qty*price
        fee(received,qty*price*FEE,'ETHDAI')
        states.append((received,eth,btc,cumulative_cash,dai_fee))
    assert eth==2 and cumulative_cash==D('-2187.56')
    for x in case['hedgeOrders']:
        leg,at=x['i'],x['arrived']
        asof,bids,_=prior.seek(books[leg],at)
        assert asof==x['book_end'] and 0<=at-asof<=500_000
        assert at-x['submitted']==case['latency_us']
        input_qty=D(x['original_requested_quantity'])
        qty=D(x['quantity'])
        if input_qty.quantize(LOT[leg],rounding=ROUND_DOWN)!=qty:
            prior.same(input_qty,qty,D('1e-15'))
        orders=[]
        remaining=qty
        for px,amount in bids:
            key=(leg,px)
            available=max(ZERO,amount-used.get(key,ZERO))
            take=min(remaining,available)
            if take==0:
                continue
            used[key]=used.get(key,ZERO)+take
            orders.append((px,take))
            remaining-=take
            if not remaining:
                break
        assert not remaining
        assert orders==[(D(k['price']),D(k['taken'])) for k in x['chunks']]
        credit=sum(p*q for p,q in orders)
        prior.same(credit,x['credit'])
        if leg==1:
            assert ZERO<qty<=eth and qty<=case['max_hedge_eth']
            eth-=qty
            btc+=credit
            fee(at,credit*prior.seek(books[2],at)[1][0][0]*FEE,'ETHBTC')
        else:
            assert ZERO<qty<=btc
            btc-=qty
            cumulative_cash+=credit
            fee(at,credit*FEE,'BTCDAI')
        states.append((at,eth,btc,cumulative_cash,dai_fee))
        execution.append({'leg':leg,'submitted_us':x['submitted'],'arrived_us':at,
                          'market_data_age_us':at-asof,'requested':str(input_qty),
                          'executed':str(qty),'proceeds':str(credit),'levels':[[str(p),str(q)] for p,q in orders]})
    last=case['after_error_hook']
    mark_eth=prior.seek(books[0],last)[1][0][0]
    mark_btc=prior.seek(books[2],last)[1][0][0]
    held=eth*mark_eth+btc*mark_btc
    net=cumulative_cash-dai_fee
    prior.same(eth,case['currentBaseInventory'])
    prior.same(btc,case['intermediateInventory'])
    prior.same(cumulative_cash,case['grossCashPnl'])
    prior.same(dai_fee,case['feeDai'])
    prior.same(net+held,case['equity'][-1]['net'],D('0.0001'))
    open_orders=sum(x['status']==0 for x in case['makerOrders'])
    source_pending=sum(D(x['Amout']) for x in case['sourceState']['OpenOrders'])
    assert source_pending==eth
    flat=not eth and not btc and not open_orders

    # Mark to the displayed bid for every intervening archive update plus modeled fill events.
    mdd=None
    if flat:
        start=case['warmTimestamp']
        end=states[-1][0]
        times={start,end}
        for book in books:
            times.update(t for t in book[0] if start<=t<=end)
        times.update(x[0] for x in states)
        state_i=0
        inventory=(ZERO,ZERO,ZERO,ZERO)
        peak=seed
        absolute_dd=relative_dd=ZERO
        for t in sorted(times):
            while state_i<len(states) and states[state_i][0]<=t:
                _,*inventory=states[state_i]
                state_i+=1
            se,sb,sc,sf=inventory
            prices=[prior.seek(books[i],t)[1] for i in (0,2)]
            # A mark is only admitted if each held unit is covered by a displayed bid.
            depth=[sum(q for _,q in bids) for bids in prices]
            assert se<=depth[0] and sb<=depth[1]
            equity=seed+sc-sf
            for size,bids in zip((se,sb),prices):
                left=size
                for price,cap in bids:
                    take=min(left,cap)
                    equity+=take*price
                    left-=take
                    if not left:
                        break
                assert not left
            peak=max(peak,equity)
            absolute_dd=max(absolute_dd,peak-equity)
            relative_dd=max(relative_dd,(peak-equity)/peak)
        mdd={'displayed_bid_depth_mark_dai':str(absolute_dd),
             'displayed_bid_depth_mark_fraction':str(relative_dd),
             'initial_quote_denominator_dai':str(seed),
             'observed_mark_times':len(times),
             'period_end_us':end}
    return {'max_hedge_eth':case['max_hedge_eth'],'latency_us':case['latency_us'],
            'maker_accepted_us':maker['accepted'],'maker_filled_us':case['sourceFills'][-1]['time'],
            'final_active_order_count':open_orders,'source_pending_eth':str(source_pending),
            'terminal_eth':str(eth),'terminal_btc':str(btc),
            'exact_flat':flat,'gross_dai':str(cumulative_cash),'fee_dai_equivalent':str(dai_fee),
            'net_dai_after_modeled_fees_before_residue_mark':str(net),
            'retained_mark_dai':str(held),'terminal_bid_marked_net_dai':str(net+held),
            'bnb_initial':str(BNB_SEED),'bnb_modeled_debit':str(bnb_debit),'bnb_modeled_remaining':str(BNB_SEED-bnb_debit),
            'fee_conversions':fees,'hedge_orders':execution,'marked_drawdown':mdd,
            'reason_for_terminal_stop':case['reason']}


if __name__=='__main__':
    p=ROOT/'matched1204.json.gz'
    assert p.read_bytes()==(ROOT/'matched-repeat1204.json.gz').read_bytes()
    raw=json.loads(gzip.decompress(p.read_bytes()))
    public=prior.official_rows('ETHDAI')
    assert prior.maker_archive_crosscheck(public)==19273
    books=[prior.capture_books(sym,1656635366500000,1656635371000000) for sym in prior.ROUTE]
    bnb=load_bnb()
    checks=[assess(case,books,public,bnb) for case in raw['cases']]
    full=[r for r in checks[1:] if r['exact_flat']]
    assert len(full)==1 and (full[0]['max_hedge_eth'],full[0]['latency_us'])==(2,40000)
    assert D(full[0]['gross_dai'])==D('9.517653')
    assert D(full[0]['fee_dai_equivalent'])==D('4.93646746125')
    assert D(full[0]['net_dai_after_modeled_fees_before_residue_mark'])==D('4.58118553875')
    result={'raw_repeat_sha256':sha256(p.read_bytes()).hexdigest(),
            'official_maker_trade_matches':19273,'cases':checks}
    (ROOT/'independent-matched1204.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
    print('Independently verified',len(checks),'cases, one flat in-sample sensitivity, deterministic SHA',result['raw_repeat_sha256'])

