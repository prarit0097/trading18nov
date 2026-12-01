"""Build exact public market replay data for the predeclared 45-minute window."""
import csv,gzip,hashlib,json
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
ROOT=Path(__file__).parent
DAY=int(datetime(2022,6,1,tzinfo=timezone.utc).timestamp()*1000000)
START=DAY+600_000_000
STOP=DAY+3300_000_000
SOURCE='https://datasets.tardis.dev/v1/bybit/'
PRODUCT='/2022/06/01/BTCUSD.csv.gz'

def read(name):
    with gzip.open(ROOT/(name+'.csv.gz'),'rt',newline='') as f:
        yield from csv.DictReader(f)
def clocks(row):
    assert row['symbol']=='BTCUSD'
    ex,recv=int(row['timestamp']),int(row['local_timestamp'])
    return max(ex,recv),ex,recv
def px2(s):
    p=D(s)*2
    assert p==int(p)
    return int(p)
def amount(s):
    q=D(s)
    assert q==int(q) and q>=0
    return int(q)
def summary(name,used,first,last,url):
    p=ROOT/(name+'.csv.gz')
    with p.open('rb') as f:
        h=hashlib.file_digest(f,'sha256').hexdigest()
    return {'artifact':p.name,'sha256':h,'archive_or_range_bytes':p.stat().st_size,
            'rows_used':used,'first_used_utc_us':first,'end_verified_utc_us':last,'url':url}

quotes=[]; book=[]; trades=[]; marks=[]; proven={}
for r in read('quotes'):
    seen,ex,recv=clocks(r)
    if seen>STOP: break
    if seen>=START-30_000_000:
        q=[seen,ex,recv,px2(r['bid_price']),px2(r['ask_price']),amount(r['bid_amount']),amount(r['ask_amount'])]
        assert q[3]<q[4] and q[5]>0 and q[6]>0
        quotes.append(q)
assert seen>STOP and quotes[0][0]<START and quotes[-1][0]>STOP-5_000_000
proven['quotes']=summary('quotes',len(quotes),quotes[0][0],seen,SOURCE+'quotes'+PRODUCT)

# Reconstruct the market book before start and retain raw nominal event clocks.
bid={}; ask={}; snap=None; first_snapshot=None
for r in read('l2'):
    vis,ex,recv=clocks(r)
    if vis>STOP: break
    px=px2(r['price']); q=amount(r['amount']); side=1 if r['side']=='bid' else -1
    assert r['side'] in ('bid','ask')
    image=r['is_snapshot']=='true'
    reset=image and snap!=vis
    if image:
        if reset:
            snap=vis
            first_snapshot=first_snapshot or vis
        assert snap==vis
    if not first_snapshot: continue
    if vis<START-30_000_000:
        if reset:
            bid={}; ask={}
        dst=bid if side==1 else ask
        if q: dst[px]=q
        else: dst.pop(px,None)
    else:
        book.append([vis,ex,recv,int(reset),side,px,q])
assert vis>STOP and len(bid)>0 and len(ask)>0 and first_snapshot<START-30_000_000
proven['book']=summary('l2',len(book),book[0][0],vis,SOURCE+'incremental_book_L2'+PRODUCT)
for r in read('trades'):
    vis,ex,recv=clocks(r)
    if vis>STOP: break
    if vis>=START-30_000_000:
        assert r['side'] in ('buy','sell')
        trades.append([vis,ex,recv,1 if r['side']=='buy' else -1,px2(r['price']),amount(r['amount']),r['id']])
assert vis>STOP and trades
proven['trades']=summary('trades',len(trades),trades[0][0],vis,SOURCE+'trades'+PRODUCT)
byid={r[6]:r for r in trades}
assert len(byid)==len(trades)
matched=[]
for r in read('official'):
    ts=int(D(r['timestamp'])*1000000)
    if ts>STOP: break
    if r['trdMatchID'] not in byid: continue
    x=byid[r['trdMatchID']]
    assert r['symbol']=='BTCUSD'
    assert x[4]==px2(r['price']) and x[5]==amount(r['size'])
    assert x[3]==(1 if r['side']=='Buy' else -1)
    assert abs(x[1]-ts)<1_000_000
    matched.append(x[6])
assert ts>STOP and set(matched)==set(byid) and len(matched)==len(byid)
proven['official_trade_crosscheck']=summary('official',len(matched),trades[0][0],ts,
    'https://public.bybit.com/trading/BTCUSD/BTCUSD2022-06-01.csv.gz')
funding=Counter()
for r in read('ticker'):
    vis,ex,recv=clocks(r)
    if vis>STOP: break
    if vis>=START-30_000_000 and r['mark_price']:
        marks.append([vis,ex,recv,float(r['mark_price'])])
        if r['funding_timestamp']:
            funding[int(r['funding_timestamp'])]+=1
assert vis>STOP and marks and all(not START<k<=STOP for k in funding)
proven['marks']=summary('ticker',len(marks),marks[0][0],vis,SOURCE+'derivative_ticker'+PRODUCT)
for band in (quotes,book,trades,marks):
    assert all(a[0]<=b[0] for a,b in zip(band,band[1:]))
output={'scope_start_us':START,'scope_end_us':STOP,'boot_wallet_btc':.12,
        'archives':proven,'book_before_warmup':{'bid':list(bid.items()),'ask':list(ask.items())},
        'quotes':quotes,'book':book,'trades':trades,'mark_prices':marks,
        'funding_nominal_times':dict(funding),'first_snapshot_us':first_snapshot}
(ROOT/'input1102.json.gz').write_bytes(gzip.compress(json.dumps(output,separators=(',',':')).encode(),mtime=0))
print({k:v['rows_used'] for k,v in proven.items()})
print('Funding nominal times',funding,'book initial top',max(bid)/2,min(ask)/2)
