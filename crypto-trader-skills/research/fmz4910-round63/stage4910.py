"""Authenticate the source and reconstruct exact dated OKX book/trade inputs."""

import bisect
import csv
import gzip
import hashlib
import io
import json
import tarfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

from scan4910 import SYMBOL, aggregate, rows

ROOT=Path(__file__).resolve().parent
SOURCE='https://www.fmz.com/strategy/171038'
ARCHIVE='https://static.okx.com/cdn/okex/traderecords'
BOOK='https://static.okx.com/cdn/okx/match/orderbook/pro/L2/400lv/daily'
TARDIS='https://datasets.tardis.dev/v1/okex-futures'
DAY=86_400_000
HALF=1_800_000
INPUT_FIRST=int(datetime(2026,9,10,12,53,tzinfo=UTC).timestamp())*1000
BEGIN=INPUT_FIRST+120_000
END=int(datetime(2026,9,11,16,30,tzinfo=UTC).timestamp())*1000


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code():
    pinned=ROOT/'4910.md'
    assert sha(pinned)=='e8c15d088cbb9ec303f5ca24baed5054aed6ce38f1a8d9a92341f42c8538ae96'
    js=pinned.read_text(encoding='utf8').split('``` javascript\n',1)[1].split('\n```',1)[0].rstrip()
    path=ROOT/'author-171038.html'
    raw=path.read_text(encoding='utf-8')
    marker='window.__reactRouterContext.streamController.enqueue('
    i=raw.rfind(marker,0,raw.rfind('function bullOper'))
    envelope=json.loads(json.JSONDecoder().raw_decode(raw[i+len(marker):])[0])
    assert js==envelope[envelope.index('source')+1].replace('\r\n','\n').rstrip()
    args={r[0]:r[3] for r in json.loads(envelope[envelope.index('args')+1])}
    assert args=={'Interval':10,'mnum':20,'initRatio':.5,'dnum':5}
    assert all(not t in js for t in ['fetch(','require(','eval(','Function('])
    return js,args,{'url':SOURCE,'pinned_sha256':sha(pinned),'publisher_sha256':sha(path),
                    'body_sha256':hashlib.sha256(js.encode()).hexdigest()}


def integer(x,factor):
    value=D(x)*factor
    assert value==int(value),(x,factor)
    return int(value)


def book_archive(day, lo, hi, top, use_all=False):
    path=ROOT/f'depth-{day}.tar.gz'
    bids,asks={},{}
    bp,ap=[],[]
    records=[]
    before=None
    source_count=Counter()
    last=-1
    with tarfile.open(path,'r|gz') as archive:
        for m in archive:
            if not m.name.startswith(SYMBOL+'-'):
                continue
            with archive.extractfile(m) as file:
                for line in file:
                    x=json.loads(line)
                    t=int(x['ts'])
                    assert t>=last and x['instId']==SYMBOL
                    last=t
                    if t>=hi:
                        break
                    source_count[x['action']]+=1
                    if x['action']=='snapshot':
                        bids,asks,bp,ap={},{},[],[]
                    else:
                        assert x['action']=='update' and source_count['snapshot']
                    for key,side,prices in [('bids',bids,bp),('asks',asks,ap)]:
                        for p,q,_ in x[key]:
                            px=integer(p,100)
                            size=integer(q,1)
                            present=px in side
                            if size:
                                side[px]=size
                                if not present:
                                    bisect.insort(prices,px)
                            elif present:
                                del side[px]
                                prices.pop(bisect.bisect_left(prices,px))
                    if not bp or not ap or bp[-1]>=ap[0]:
                        if t>=lo:
                            source_count['crossed_or_empty']+=1
                        after=None
                    else:
                        after=[[p,bids[p]] for p in reversed(bp[-top:])],[[p,asks[p]] for p in ap[:top]]
                    if t>=lo and (use_all or after!=before or not records):
                        records.append([t,*after] if after else [t,None,None])
                    before=after
            break
    assert source_count['snapshot'] and records
    return records,{'url':f'{BOOK}/202609{day}/ETH-USD-futureschain-L2orderbook-400lv-2026-09-{day}.tar.gz',
                    'sha256':sha(path),'archive_rows_processed':dict(source_count),
                    'retained_depth_events':len(records),'first_ms':records[0][0],'last_ms':records[-1][0]}


def map_quote():
    start=int(datetime(2026,9,1,tzinfo=UTC).timestamp())*1000
    stop=start+4*3600*1000
    proof,info=book_archive('01',start,stop,1,True)
    native=(ROOT/'260925-09-01-quotes.csv.gz')
    observation={}
    same_price=same_size=opposite=count=0
    with gzip.open(native,'rt',newline='') as file:
        for ex,symbol,ts,local,ask_q,ask,bid,bid_q in list(csv.reader(file))[1:]:
            assert (ex,symbol)==('okex-futures',SYMBOL)
            t=int(ts)//1000
            if not start<=t<stop:
                continue
            observation[t]=[integer(bid,100),integer(bid_q,1),integer(ask,100),integer(ask_q,1)]
    for t,bid,ask in proof:
        if not bid or t not in observation:
            continue
        quote=observation[t]
        b,q_b=bid[0]; a,q_a=ask[0]
        count+=1
        if (b,a)==(quote[0],quote[2]):
            same_price+=1
            same_size+=(q_b,q_a)==(quote[1],quote[3])
        opposite+=(b,a)==(quote[2],quote[0])
    assert count>100 and same_price/count>.90 and opposite==0,(count,same_price,same_size,opposite)
    return {'official':info,'third_party_quotes_url':f'{TARDIS}/quotes/2026/09/01/{SYMBOL}.csv.gz',
            'third_party_quotes_sha256':sha(native),'same_timestamp_states':count,
            'matched_published_bbo':same_price,'matched_price_and_quantity':same_size,
            'matched_inverted_bbo':opposite}


def tape_and_candle_check(candles):
    path=ROOT/'sep-trades.zip'
    month_from=int(datetime(2026,9,9,tzinfo=UTC).timestamp())*1000
    month_until=int(datetime(2026,9,12,tzinfo=UTC).timestamp())*1000
    all_trades=defaultdict(list)
    active=[]
    with ZipFile(path) as z:
        name,=z.namelist()
        for row in csv.DictReader(io.TextIOWrapper(z.open(name),encoding='utf-8-sig')):
            if row['instrument_name']!=SYMBOL:
                continue
            t=int(row['created_time'])
            if not month_from<=t<month_until:
                continue
            assert row['source']=='0' and row['side'] in ('buy','sell')
            q=integer(row['size'],1); p=integer(row['price'],100)
            rec=[t,int(row['trade_id']),int(row['side']=='buy'),p,q]
            all_trades[t//60_000*60_000].append(rec)
            if INPUT_FIRST<=t<END:
                active.append(rec)
    assert len(active)>100 and len({r[1] for r in active})==len(active)
    test=0
    for t,b in candles:
        if not month_from<=t<month_until:
            continue
        pts=sorted(all_trades.get(t, []))
        if pts:
            pr=[r[3] for r in pts]
            assert [pr[0],max(pr),min(pr),pr[-1],sum(r[4] for r in pts)]==b
        else:
            assert b[4]==0
        test+=1
    return sorted(active),{'url':f'{ARCHIVE}/trades/monthly/202609/ETH-USD-futureschain-trades-2026-09.zip?v=1001',
                           'sha256':sha(path),'scoped_trades':len(active),'official_candles_trade_reconciled':test}


if __name__=='__main__':
    script,args,pinned=code()
    sha_docs={month:{'url':f'{ARCHIVE}/candlesticks/monthly/2026{idx}/ETH-USD-futureschain-candlesticks-2026-{idx}.zip',
                      'sha256':sha(ROOT/f'{month}-candles.zip')} for month,idx in [('aug','08'),('sep','09')]}
    audit=map_quote()
    print('quote reconciliation',audit,flush=True)
    candles=rows()
    traded,tape_provenance=tape_and_candle_check(candles)
    book_data={}
    for d in ('10','11'):
        rows_book,details=book_archive(d,INPUT_FIRST,END,8)
        book_data[d]=(rows_book,details)
        print(d,details,flush=True)
    all_book=[row for d in book_data.values() for row in d[0]]
    assert all(a[0]<=b[0] for a,b in zip(all_book,all_book[1:]))
    assert all_book[0][0]<BEGIN and all_book[-1][0]>=END-5000
    assert all(x[1] and x[2] for x in all_book)
    expiry=candles[-1][0]+60_000
    assert expiry==int(datetime(2026,9,25,8,tzinfo=UTC).timestamp())*1000 and END<expiry
    scope={'source':script,'arguments':args,'contract':SYMBOL,'begin':BEGIN,'end':END,'expiry':expiry,
           'books':all_book,'trades':traded,'d1':{str(offset):aggregate(candles,DAY,offset) for offset in [0,57600000]},
           'm30':aggregate(candles,HALF,0),
           'provenance':{'source':pinned,'official_book':{d:k[1] for d,k in book_data.items()},
                         'independent_side_certificate':audit,'official_trades':tape_provenance,'official_candles':sha_docs}}
    wire=json.dumps(scope,ensure_ascii=False,separators=(',',':')).encode()
    (ROOT/'input4910.json.gz').write_bytes(gzip.compress(wire,mtime=0))
    print('input_sha256',sha(ROOT/'input4910.json.gz'),flush=True)
