from collections import defaultdict
from csv import DictReader
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import gzip
from hashlib import file_digest
import json
from pathlib import Path

D=Decimal
HERE=Path(__file__).resolve().parent
MINUTE=60_000


def stamp(day,t):
    return int(datetime.fromisoformat(day+'T'+t+'+00:00').timestamp())*1000


def klines(label,product):
    data=[json.loads((HERE/f'{label}-{product}-{host}.json').read_bytes())['result']['list']
          for host in ('api.bybit.com','api.bybitglobal.com')]
    assert data[0]==data[1]
    rows=sorted(data[0],key=lambda r:int(r[0]))
    assert all(int(y[0])-int(x[0])==MINUTE for x,y in zip(rows,rows[1:]))
    return dict((int(row[0]),tuple(map(D,row[1:]))) for row in rows)


def load_spot(symbol,day,lo,hi):
    prev=None; ticks=[]
    path=HERE/f'{symbol}_{day}.csv.gz'
    with gzip.open(path,'rt',encoding='utf-8',newline='') as f:
        for row in DictReader(f):
            t=int(row['timestamp']); p=D(row['price']); q=D(row['volume'])
            key=(t,int(row['id']))
            if t < lo:
                prev=(key,p,q)
                continue
            if t >= hi: break
            ticks.append((key,p,q))
    assert prev and ticks and all(a[0]<b[0] for a,b in zip(ticks,ticks[1:]))
    return [prev,*ticks]


def stats(data,start,end):
    prior=[(t,p,q) for (t,_),p,q in data if t<start]
    observed=[(t,p,q) for (t,_),p,q in data if start<=t<end]
    lst_t=start; lst_p=prior[-1][1]; weight=D(0)
    for t,p,_ in observed:
        weight+=(t-lst_t)*lst_p
        lst_t,lst_p=t,p
    weight+=(end-lst_t)*lst_p
    prices=[p for _,p,_ in observed]
    size=sum(q for _,_,q in observed)
    return {'raw_prints':len(observed),'raw_low':min(prices),'raw_high':max(prices),
            'last_trade_twap':weight/(end-start), 'print_arithmetic':sum(prices)/len(prices),
            'trade_vwap':sum(p*q for _,p,q in observed)/size}


def minute_stats(kp,a,b):
    rows=[row for t,row in kp.items() if a<=t<b]
    assert (b-a)//MINUTE==len(rows)
    return {'low':min(row[2] for row in rows),'high':max(row[1] for row in rows),
            'minute_open_mean':sum(r[0] for r in rows)/len(rows),
            'minute_close_mean':sum(r[3] for r in rows)/len(rows),
            'minute_hlc3_mean':sum(sum(r[j] for j in (1,2,3))/3 for r in rows)/len(rows)}


def evidence(symbol,day,label):
    a,b=stamp(day,'07:27:00'),stamp(day,'08:03:00')
    tape=load_spot(symbol,day,a,b)
    spot,index=klines(label,'spot'),klines(label,'index')
    by_minute=defaultdict(list)
    for (t,_),p,q in tape[1:]: by_minute[t//MINUTE*MINUTE].append((p,q))
    matches=[]
    for t in range(a,b,MINUTE):
        prices=[p for p,q in by_minute[t]]
        assert prices
        rebuilt=(prices[0],max(prices),min(prices),prices[-1])
        actual=spot[t][:4]
        matches.append(rebuilt==actual)
    windows={}
    for a_clock,b_clock in [('07:29:00','07:59:00'),('07:30:00','08:00:00'),('07:27:00','08:03:00')]:
        st,en=stamp(day,a_clock),stamp(day,b_clock)
        windows[a_clock+'-'+b_clock]={'signed_spot':stats(tape,st,en),'spot':minute_stats(spot,st,en),
                'index':minute_stats(index,st,en)}
    return {'maturity_date':day,'complete_minutes':len(matches),'raw_ohlc_identical_minutes':sum(matches),'windows':windows}


if __name__=='__main__':
    books=[(evidence('BTCUSDT','2026-07-10','july-maturity'),None)]
    for dd,tag,reported in [('2026-02-28','mnt-feb28','0.6186'),('2026-03-03','mnt-mar03','0.6669'),('2026-03-04','mnt-mar04','0.6813')]:
        books.append((evidence('MNTUSDT',dd,tag),D(reported)))
    for e,native in books:
        print(e['maturity_date'],e['complete_minutes'],e['raw_ohlc_identical_minutes'],flush=True)
        for k,x in e['windows'].items():
            values=[(method,str(v)) for part,stats_of_part in x.items() for method,v in stats_of_part.items()
                    if isinstance(v,D) and native and v.quantize(D('.0001'),rounding=ROUND_HALF_UP)==native and ('mean' in method or 'twap' in method or 'vwap' in method)]
            print(k,x['signed_spot'], 'native',native,'matches',values,flush=True)
