from bisect import bisect_right
from decimal import Decimal, ROUND_DOWN
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import gzip
import io
import json

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'archive'
DAY='2022-07-01'
FEE=Decimal('.00075')
D=lambda value: Decimal(str(value))
NEAR=Decimal('0.00000001')
ROUTE=('ETHDAI','ETHBTC','BTCDAI')

def same(a,b,epsilon=NEAR):
    assert abs(D(a)-D(b))<=epsilon,(a,b)

def source_json(name):
    return json.loads((ROOT/name).read_bytes())

def official_rows(symbol):
    file=DATA/f'{symbol}-trades-{DAY}.zip'
    pin=source_json('official-trades1204.json')[file.name]
    assert pin['official_checksum_verified'] is True
    assert sha256(file.read_bytes()).hexdigest()==pin['sha256']
    assert (DATA/(file.name+'.CHECKSUM')).read_text().split()[0]==pin['sha256']
    with ZipFile(file) as z, z.open(f'{symbol}-trades-{DAY}.csv') as raw:
        data=csv.reader(io.TextIOWrapper(raw,encoding='utf8'))
        out={}
        for r in data:
            if r[0]=='id':
                continue
            ident,price,qty,qtotal,time,buyer_maker,*rest=r
            assert buyer_maker in ('True','False')
            assert ident not in out
            out[ident]=(int(time)*1000,D(price),D(qty),'sell' if buyer_maker=='True' else 'buy')
    return out

def capture_books(symbol,start,end):
    f=DATA/f'{DAY}-{symbol}-book_snapshot_5.csv.gz'
    proof=source_json('market-inputs1204.json')[f.name]
    assert sha256(f.read_bytes()).hexdigest()==proof['sha256']
    series=[]
    with gzip.open(f,'rt',encoding='utf-8',newline='') as stream:
        for r in csv.DictReader(stream):
            assert r['symbol']==symbol
            when=max(int(r['timestamp']),int(r['local_timestamp']))
            if when<start:
                continue
            if when>end:
                break
            bids=[(D(r[f'bids[{i}].price']),D(r[f'bids[{i}].amount'])) for i in range(5)
                  if r[f'bids[{i}].price'] and r[f'bids[{i}].amount']]
            asks=[(D(r[f'asks[{i}].price']),D(r[f'asks[{i}].amount'])) for i in range(5)
                  if r[f'asks[{i}].price'] and r[f'asks[{i}].amount']]
            if len(bids)==len(asks)==5 and bids[0][0]<asks[0][0]:
                series.append((when,bids,asks))
    return ([x[0] for x in series],series)

def seek(books,at):
    ts,records=books
    at_index=bisect_right(ts,at)-1
    assert at_index>=0
    return records[at_index]

def maker_archive_crosscheck(public):
    f=DATA/f'{DAY}-ETHDAI-trades.csv.gz'
    n=0
    with gzip.open(f,'rt',encoding='utf8',newline='') as z:
        for r in csv.DictReader(z):
            assert (int(r['timestamp']),D(r['price']),D(r['amount']),r['side'])==public[r['id']]
            n+=1
    assert n==len(public)
    return n

def proof(case,book,official):
    if not case['active']:
        assert not case['makerOrders'] and not case['hedgeOrders']
        return {'case':'published Test','simulated_submissions':0}
    assert len(case['makerOrders'])==1
    order=case['makerOrders'][0]
    assert order['status']==1 and order['filled']==2
    mtime, mb, ma = seek(book[0],order['accepted'])
    assert ma[0][0]>D(order['limit'])
    eth=btc=cash=fee=maker_paid=Decimal(0)
    for f in case['sourceFills']:
        rx,event,ident, side, price,vol=f['witness']
        assert official[ident]==(event,D(price),D(vol),side)
        assert side=='sell' and D(price)<D(order['limit'])
        assert order['accepted']<event<=rx and f['take']<=vol
        eth+=D(f['take'])
        spent=D(f['take'])*D(order['limit'])
        maker_paid+=spent
        fee+=spent*FEE
    assert eth==2 and maker_paid==D(order['paid'])
    walletspend={}
    requests=[]
    for o in case['hedgeOrders']:
        i=o['i']
        at,bids,_=seek(book[i],o['arrived'])
        assert at==o['book_end'] and 0<=o['arrived']-at<=500_000
        assert o['arrived']-o['submitted']==case['latency_us']
        qty=D(o['quantity'])
        quanta={1:Decimal('.0001'),2:Decimal('.00001')}[i]
        computed=D(o['original_requested_quantity']).quantize(quanta,rounding=ROUND_DOWN)
        # Source's average reconstructed from floating point sometimes shows an exact lot as one ULP lower.
        if computed!=qty:
            same(D(o['original_requested_quantity']),qty,Decimal('0.000000000000001'))
        assert qty%quanta==0
        remaining=qty
        total=Decimal(0)
        steps=[]
        for px,amount in bids:
            key=(i,px)
            available=max(Decimal(0),amount-walletspend.get(key,Decimal(0)))
            fill=min(remaining,available)
            if fill<=0:
                continue
            steps.append((px,fill))
            total+=px*fill
            walletspend[key]=walletspend.get(key,Decimal(0))+fill
            remaining-=fill
            if remaining==0:
                break
        assert remaining==0
        assert [(D(s['price']),D(s['taken'])) for s in o['chunks']]==steps
        same(total,o['credit'])
        if i==1:
            assert eth>=qty
            eth-=qty
            btc+=total
            btc_bid=seek(book[2],o['arrived'])[1][0][0]
            fee+=total*btc_bid*FEE
        else:
            assert btc>=qty
            btc-=qty
            cash+=total
            fee+=total*FEE
        requests.append({'leg':i,'source_requested':str(D(o['original_requested_quantity'])),
                         'executed_quantity':str(qty),'notional_received':str(total),'arrival_us':o['arrived'],
                         'age_us':o['arrived']-at,'levels':len(steps)})
    gross=cash-maker_paid
    end=case['after_error_hook']
    mbid=seek(book[0],end)[1][0][0]
    bbid=seek(book[2],end)[1][0][0]
    unrealized=eth*mbid+btc*bbid
    marked=gross-fee+unrealized
    same(eth,case['currentBaseInventory'])
    same(btc,case['intermediateInventory'])
    same(gross,case['grossCashPnl'])
    same(fee,case['feeDai'])
    # The JS runtime stores balance precision of 8 decimals, unlike the independent exact arithmetic.
    same(marked,case['equity'][-1]['net'],Decimal('.0001'))
    assert btc>0 and btc<Decimal('.00001')
    assert case['sourceState']['OpenOrders'][0]['Amout']==1 if eth==1 else not any(
        o['Amout']!=0 for o in case['sourceState']['OpenOrders'])
    return {'case':'venue_precision_and_book_depletion','latency_us':case['latency_us'],
            'maker_fill':{'eth':'2','limit_dai':str(D(order['limit'])),'gross_debit_dai':str(maker_paid),
                         'strict_lower_signed_trade_ids':[f['witness'][2] for f in case['sourceFills']]},
            'executions':requests,'balances':{'ETH':str(eth),'BTC':str(btc)},
            'cash_change_dai_before_fees':str(gross),'quote_equivalent_modeled_fees_dai':str(fee),
            'cash_change_dai_after_fees_without_mark':str(gross-fee),'retained_inventory_mark_dai':str(unrealized),
            'net_after_fees_with_retained_assets_at_bid_dai':str(marked),
            'fully_flat':eth==0 and btc==0}

if __name__=='__main__':
    first=ROOT/'hedged1204.json.gz'
    repeat=ROOT/'hedged-repeat1204.json.gz'
    assert first.read_bytes()==repeat.read_bytes()
    decoded=json.loads(gzip.decompress(first.read_bytes()))
    public=[official_rows(symbol) for symbol in ROUTE]
    tape_count=maker_archive_crosscheck(public[0])
    assert tape_count>1000
    archive_books=[capture_books(sym,1656635366500000,1656635371000000) for sym in ROUTE]
    verified=[proof(c,archive_books,public[0]) for c in decoded['cases'] if c['lot_and_depth_bounded']]
    assert len(verified)==4
    assert [D(row['balances']['ETH']) for row in verified[1:]]==[0,1,0]
    out={'verified_repeat_sha256':sha256(first.read_bytes()).hexdigest(),
         'independent_decimal_venue_replay':verified,'official_maker_prints_signed_crosschecked':tape_count,
         'official_trade_row_counts':dict(zip(ROUTE,map(len,public))),
         'public_execution_limits':'Original JavaScript in a no-network VM with explicitly modeled latency, maker queue, separate fee funding and taker consumption of historical available depth. No actual account or fill ownership is asserted.'}
    (ROOT/'independent1204.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8',newline='\n')
    print('Verified',tape_count,'official maker trade matches, all bounded fills and P&L, and deterministic two-run digest',out['verified_repeat_sha256'])

