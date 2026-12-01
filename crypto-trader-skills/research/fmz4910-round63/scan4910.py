"""Scan exact OKX candles for original #4910 two-sided regime coverage."""

import csv
import io
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
SYMBOL='ETH-USD-260925'
D=86_400_000
M=1_800_000


def utc(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat()


def rows():
    data={}
    for name in ['aug','sep']:
        with ZipFile(ROOT/(name+'-candles.zip')) as archive:
            filename,=archive.namelist()
            reader=csv.DictReader(io.TextIOWrapper(archive.open(filename),encoding='utf-8-sig'))
            for r in reader:
                if r['instrument_name']!=SYMBOL: continue
                assert r['confirm']=='1'
                ms=int(r['open_time'])
                assert ms not in data
                p=[int(Decimal(r[k])*100) for k in ('open','high','low','close')]
                assert Decimal(r['vol_quote'])==Decimal(r['vol'])*10
                data[ms]=[*p,int(Decimal(r['vol']))]
    starts=sorted(data)
    assert all(b-a==60_000 for a,b in zip(starts,starts[1:]))
    return sorted(data.items())


def aggregate(candles,period,offset):
    parts={}
    for t,(_,h,l,_,_) in candles:
        start=(t-offset)//period*period+offset
        if start not in parts: parts[start]=[h,l,1]
        else:
            item=parts[start]
            item[0]=max(item[0],h); item[1]=min(item[1],l); item[2]+=1
    return {t:[h,l] for t,(h,l,count) in parts.items() if count==period//60_000}


def regime(db,mb,t,offset):
    day=(t-offset)//D*D+offset; half=t//M*M
    d=[db[day-i*D] for i in range(1,6)]
    m=[mb[half-i*M] for i in range(1,21)]
    high,low=max(r[0] for r in d),min(r[1] for r in d)
    mhigh,mlow=max(r[0] for r in m),min(r[1] for r in m)
    if mhigh>high and mlow<low:
        return 30 if (mhigh+mlow)*100<(high+low)*97 else 20 if (mhigh+mlow)*100>(high+low)*103 else 10
    return 20 if mhigh>high else 30 if mlow<low else 10


if __name__=='__main__':
    candles=rows()
    half=aggregate(candles,M,0)
    boundary=int(datetime(2026,9,1,tzinfo=UTC).timestamp())*1000
    cuts={}
    for name,offset in [('UTC',0),('UTC+8',16*3600*1000)]:
        daily=aggregate(candles,D,offset)
        spans=[]
        for t in range(boundary,candles[-1][0]-M,M):
            if t not in half: continue
            r=regime(daily,half,t,offset)
            if spans and spans[-1][2]==r: spans[-1][1]=t+M
            else: spans.append([t,t+M,r])
        cuts[name]=spans
        print(name,[[utc(a),utc(b),s] for a,b,s in spans])
    (ROOT/'regime-ranges.json').write_text(json.dumps(cuts,indent=2)+'\n',encoding='utf8')
