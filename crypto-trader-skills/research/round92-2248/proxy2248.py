import csv
from bisect import bisect_right
from datetime import datetime, date, timedelta, UTC, time
from zoneinfo import ZoneInfo
from decimal import Decimal as D
from collections import Counter
from pathlib import Path

NY=ZoneInfo("America/New_York")
ROOT=Path(__file__).resolve().parent
START=datetime(2023,11,13,16,tzinfo=UTC)
END=datetime(2023,11,15,2,tzinfo=UTC)


def sma(series,n):
    return [sum(w)/n if len(w:=series[max(0,i+1-n):i+1])==n and None not in w else None
            for i in range(len(series))]


def ema(series,n):
    value=series[0]
    out=[]
    a=D(2)/D(n+1)
    for close in series:
        value+=(close-value)*a
        out.append(value)
    return out


def rsi(x,n):
    avg_g=avg_l=D(0)
    out=[None]*n
    for i,(a,b) in enumerate(zip(x,x[1:]),start=1):
        change=b-a
        g=max(change,D(0));l=max(-change,D(0))
        if i<=n:
            avg_g+=g/n;avg_l+=l/n
        else:
            avg_g=((n-1)*avg_g+g)/n;avg_l=((n-1)*avg_l+l)/n
        if i>=n:out.append(D(100)-(D(100)/(1+avg_g/avg_l)) if avg_l else D(100) if avg_g else D(50))
    return out


def gates(candles):
    price=[r[2] for r in candles]
    ma=[a-b for a,b in zip(ema(price,12),ema(price,26))]
    ms=sma(ma,9)
    rs=rsi(price,14)
    raw=[]
    for i,v in enumerate(rs):
        w=rs[max(0,i-13):i+1]
        raw.append((v-min(w))*100/(max(w)-min(w)) if len(w)==14 and None not in w and max(w)>min(w) else None)
    s=sma(raw,3);z=sma(s,3)
    return [(o,c,px,None if ms[i] is None or z[i] is None else ma[i]>=ms[i] and s[i]>=z[i],
             None if ms[i] is None else ma[i]-ms[i],
             None if z[i] is None else s[i]-z[i]) for i,(o,c,px) in enumerate(candles)]


def daily_csv(p):
    source=list(csv.DictReader(p.open(encoding="utf-8")))
    assert source[0]["date"]=="1996-08-16"
    bars=[]
    for r in source:
        d=date.fromisoformat(r["date"])
        if not date(2020,1,1)<=d<=date(2023,11,16):
            continue
        previous=d-timedelta(days=1)
        local_open=datetime.combine(previous,time(18),NY)
        local_close=datetime.combine(d,time(17),NY)
        # Clip generic continuous series to the observed daily future session clock only.
        bars.append((local_open.astimezone(UTC),local_close.astimezone(UTC),D(r["close"])))
    return bars


def hourly_csv(p,offset):
    source=list(csv.DictReader(p.open(encoding="utf-8")))
    out={}
    for r in source:
        t=datetime.strptime(r["datetime_et"],"%Y-%m-%d %H:%M").replace(tzinfo=NY)
        assert t.hour!=17
        opened=t.replace(minute=0,hour=t.hour)-timedelta(hours=(t.hour-offset)%4)
        end=min(opened+timedelta(hours=4),t.replace(hour=17)) if t.hour<17 and opened.hour<17 else opened+timedelta(hours=4)
        o=opened.astimezone(UTC); c=end.astimezone(UTC)
        out[o]=(c,D(r["close"]))
    return [(o,c,p) for o,(c,p) in sorted(out.items())]


def merged(d1,h4,dmode,hmode):
    tc=(dmode,hmode)
    feed=(d1,h4)
    slot=[[x[i] for x in stream] for i,stream in zip(tc,feed)]
    rows=[]
    t=START+timedelta(minutes=3)
    while t<=END:
        i=bisect_right(slot[0],t)-1
        j=bisect_right(slot[1],t)-1
        d,h=d1[i],h4[j]
        assert d[3] is not None and h[3] is not None
        rows.append((t,d[3],h[3],d[1],h[1]))
        t+=timedelta(minutes=3)
    side=0
    orders=[]
    for t,d,h,dc,hc in rows:
        if t>=END:continue
        aim=1 if d and h else -1 if not d and not h else 0
        if aim and aim!=side:
            orders.append((t,aim,dc,hc))
            side=aim
    return rows,orders


if __name__=="__main__":
    days=gates(daily_csv(ROOT/'wti-daily.csv'))
    print('CL daily',[(str(x[1]),str(x[2]),x[3],str(x[4]),str(x[5])) for x in days if START-timedelta(days=5)<x[1]<END+timedelta(days=2)])
    for a in (0,2,3):
        h4=gates(hourly_csv(ROOT/'wti-60m.csv',a))
        print('H4',a,[(str(x[0]),str(x[1]),str(x[2]),x[3]) for x in h4 if START-timedelta(hours=4)<=x[1]<END+timedelta(hours=4)])
        for d,h in ((1,1),(0,0)):
            rows,orders=merged(days,h4,d,h)
            print('proxy mode',a,d,h,'rows gates',Counter(row[1:3] for row in rows),'orders',orders)
