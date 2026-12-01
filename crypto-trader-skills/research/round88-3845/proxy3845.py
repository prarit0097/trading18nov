from bs4 import BeautifulSoup
from datetime import date, datetime, timedelta, time, UTC
from decimal import Decimal as D
from pathlib import Path
from zoneinfo import ZoneInfo
from bisect import bisect_right
import hashlib, json, math, re

HERE=Path(__file__).resolve().parent
EIA=HERE/'eia-ngc1.html'
page=BeautifulSoup(EIA.read_text(encoding='latin-1'),'html.parser')
settlement={}
for tr in page.select('tr'):
    cols=[x.get_text(' ',strip=True) for x in tr.select('td')]
    if len(cols)!=6 or not re.search(r'^\d{4} [A-Za-z]{3}-\s*\d+ to [A-Za-z]{3}-\s*\d+',cols[0]):
        continue
    s=re.search(r'^(\d{4}) ([A-Za-z]{3})-\s*(\d+)',cols[0])
    monday=datetime.strptime(' '.join(s.groups()),'%Y %b %d').date()
    for delta,close in enumerate(cols[1:]):
        if not close or close in ('NA','--','-'):
            continue
        day=monday+timedelta(days=delta)
        assert day not in settlement
        settlement[day]=D(close)
assert all(settlement[date.fromisoformat(k)]==D(v) for k,v in {
    '2024-01-08':'2.980','2024-01-09':'3.190','2024-01-10':'3.039','2024-01-11':'3.097',
    '2024-01-12':'3.313','2024-01-16':'2.900'}.items())
assert date(2024,1,15) not in settlement

def ema(close,n):
    old=close[0]
    alpha=D(2)/D(n+1)
    result=[]
    for x in close:
        old+=alpha*(x-old)
        result.append(old)
    return result


def wilders(close,n):
    ups=[max(a-b,0) for a,b in zip(close[1:],close)]
    downs=[max(b-a,0) for a,b in zip(close[1:],close)]
    avg_up=sum(ups[:n])/n
    avg_down=sum(downs[:n])/n
    result=[None]*n
    result.append(D(100)-D(100)/(1+avg_up/avg_down) if avg_down!=0 else D(100))
    for u,d in zip(ups[n:],downs[n:]):
        avg_up=((n-1)*avg_up+u)/n
        avg_down=((n-1)*avg_down+d)/n
        result.append(D(100)-D(100)/(1+avg_up/avg_down) if avg_down!=0 else D(100))
    return result


def running(x,n):
    return [sum(w)/n if len(w:=x[max(i-n+1,0):i+1])==n and all(k is not None for k in w) else None
            for i in range(len(x))]


def overview(start):
    rows=[(d,c) for d,c in sorted(settlement.items()) if start<=d<=date(2024,1,16)]
    close=[x[1] for x in rows]
    macd=[a-b for a,b in zip(ema(close,12),ema(close,26),strict=True)]
    macd_signal=running(macd,9)
    rs=wilders(close,14)
    raw=[]
    for i in range(len(rs)):
        frame=rs[max(0,i-13):i+1]
        if len(frame)==14 and all(x is not None for x in frame) and max(frame)>min(frame):
            raw.append((rs[i]-min(frame))*100/(max(frame)-min(frame)))
        else:
            raw.append(None)
    stoch=running(raw,3)
    sig=running(stoch,3)
    result=[]
    for i,(d,c) in enumerate(rows):
        if d<date(2024,1,4): continue
        m=macd[i]>=macd_signal[i]
        s=stoch[i]>=sig[i]
        result.append({'date':d.isoformat(),'settlement':str(c),'macd_positive':m,'stoch_rsi_positive':s,'daily_gate':m and s})
    return len(rows),result


warmups={str(first):overview(first) for first in [date(2020,1,1),date(2021,1,1),date(2022,1,1),date(2023,1,1)]}
assert len({tuple((r['date'],r['daily_gate']) for r in rows) for n,rows in warmups.values()})==1
base=warmups['2020-01-01'][1]
window_start=datetime(2024,1,8,16,tzinfo=UTC)
window_end=datetime(2024,1,15,16,tzinfo=UTC)
clock={}
for label,wall in [('US governmental settlement timestamp proxy',time(14,30)),('NY session-close proxy',time(17))]:
    ny=ZoneInfo('America/New_York')
    stamps=[(datetime.combine(date.fromisoformat(row['date']),wall,tzinfo=ny).astimezone(UTC),row['daily_gate']) for row in base]
    first=[t for t,g in stamps if t<=window_start][-1]
    t=window_start
    minute_counts={'daily_true':0,'daily_false':0}
    while t<window_end:
        _,state=stamps[bisect_right([x for x,_ in stamps],t)-1]
        minute_counts['daily_true' if state else 'daily_false']+=1
        t+=timedelta(minutes=1)
    clock[label]={'at_start_source_bar_time_utc':first.isoformat(),'raw_confirmation_times':[(t.isoformat(),g) for t,g in stamps],
                  'timed_gate_minutes':minute_counts,'note':'Synthetic confirmation clock over daily NYMEX settlement, with carry-forward. Not charted NGAS daily OHLC or native order evaluation.'}
result={'eia_front_month_reference_url':'https://www.eia.gov/dnav/ng/hist/rngc1d.htm',
        'source_sha256':hashlib.file_digest(EIA.open('rb'),'sha256').hexdigest(),
        'warmup_samples_and_recent_states':warmups,'timing_sensitivity':clock,
        'qualification':'NYMEX continuous first-nearby settlement proxy. Lists official settlement marks at 14:30 New York according to EIA metainfo, with no 4h OHLC. Gate is derived for close-based indicator mathematics only. Observed proxy dates and no-score conclusions do not identify FMZ provider, historical FXCM quote roll, calendar carry, or traded outcome.'}
(HERE/'settlement3845.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(warmups['2020-01-01'])
print(clock)
