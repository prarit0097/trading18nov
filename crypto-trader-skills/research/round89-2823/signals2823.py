import csv
import hashlib
import io
import json
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
R85=HERE.parents[1]/'round85'/'rsi2823'/'public'
BOOK={a['entry_date_bucket_utc']:a['direction'] for a in json.loads((HERE/'funding2823.json').read_text(encoding='utf-8'))['native_cohorts']}
MONTHS=('2022-12',*(f'2023-{i:02}' for i in range(1,12)))
BEGIN=date(2023,1,1)
STOP=date(2023,11,1)
NULL=float('nan')


@dataclass(frozen=True)
class Candle:
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float


def load(asset):
    obs=[]
    receipts={}
    for ym in MONTHS:
        name=f'{asset}USDT-1d-{ym}.zip'
        src=R85/name
        sha=hashlib.file_digest(src.open('rb'),'sha256').hexdigest()
        assert sha==(R85/(name+'.CHECKSUM')).read_text().split()[0]
        receipts[name]=sha
        with ZipFile(src) as z:
            with z.open(z.namelist()[0]) as f:
                for r in csv.reader(io.TextIOWrapper(f)):
                    if not r[0].isdigit():continue
                    obs.append(Candle(datetime.fromtimestamp(int(r[0])/1000,UTC).date(),*map(float,r[1:6])))
    assert all((b.day-a.day).days==1 for a,b in zip(obs,obs[1:]))
    return obs,receipts


def group(rows,n,phase):
    days=[None]*len(rows)
    starts=[i for i,row in enumerate(rows) if row.day.toordinal()%n==phase]
    bands=[]
    end_date={}
    for start in starts:
        stop=start+n
        if stop>len(rows):continue
        parts=rows[start:stop]
        i=len(bands)
        bands.append(Candle(parts[0].day,parts[0].open,max(x.high for x in parts),min(x.low for x in parts),parts[-1].close,sum(x.volume for x in parts)))
        for pos in range(start,stop): days[pos]=i
        end_date[i]=parts[-1].day
    return bands,days,end_date


def rma(values,n):
    seed=[]
    last=NULL
    r=[]
    for v in values:
        if not math.isfinite(v):
            r.append(last)
            continue
        if len(seed)<n:
            seed.append(v)
            if len(seed)==n:last=sum(seed)/n
        else:last=(last*(n-1)+v)/n
        r.append(last)
    return r


def rsi(values,n):
    shifts=[NULL]+[b-a for a,b in zip(values,values[1:])]
    up=rma([max(x,0) for x in shifts],n)
    down=rma([max(-x,0) for x in shifts],n)
    return [100-100/(1+x/y) if y>0 else 100 if y==0 else NULL for x,y in zip(up,down,strict=True)]


def indicators(candles):
    closes=[r.close for r in candles]
    tr=[candles[0].high-candles[0].low]+[max(b.high-b.low,abs(b.high-a.close),abs(b.low-a.close)) for a,b in zip(candles,candles[1:])]
    ma=[]
    for i in range(len(candles)):
        v=candles[i-20:i+1] if i>=20 else []
        ma.append(sum((a.high+a.low+a.close)*a.volume/3 for a in v)/sum(a.volume for a in v) if v else NULL)
    return closes,rma(tr,10),rsi(closes,14),ma


def project(values,on_day,days,end_date,which):
    if which=='historical-wrapper':
        selected=days[on_day-1] if on_day else None
    else:
        selected=days[on_day]
        if selected is not None:
            # Confirm strictly before this chart bar decision. The 1D choice below deliberately keeps [1].
            selected-=1
    return NULL if selected is None or selected<0 else values[selected]


def decision(rows, group_days, phase, policy, mode):
    items,days,end=group(rows,group_days,phase)
    Hclose,HATR,HRSI,HMA=indicators(items)
    lags=[project(Hclose,i,days,end,policy) for i in range(len(rows))]
    alt_daily=rsi(lags,14)
    pos=0;trend=1;lastU=lastD=lastClose=lastLine=NULL
    close_events=[];open_events=[]; tracked=[]
    for i,b in enumerate(rows):
        tclose=lags[i]
        atr=project(HATR,i,days,end,policy)
        ma=project(HMA,i,days,end,policy)
        if mode=='nested-prior-htf':
            strength=project([NULL,*HRSI[:-1]],i,days,end,policy)
        elif mode=='chart-merged-rsi':
            strength=alt_daily[i]
        else:
            strength=project(HRSI,i,days,end,policy)
        up=tclose-2*atr;down=tclose+2*atr
        up=max(up,lastU) if lastClose>lastU else up
        down=min(down,lastD) if lastClose<lastD else down
        if tclose>lastD:trend=1
        elif tclose<lastU:trend=-1
        line=up if trend==1 else down
        long=pos!=1 and strength>50 and b.close>ma and b.close>line and line>lastLine
        short=pos!=-1 and strength<50 and b.close<=ma and b.close<line and line<lastLine
        close_long=pos==1 and b.close<line
        close_short=pos==-1 and b.close>line
        active=BEGIN<=b.day<STOP
        if close_long or close_short:
            if active:close_events.append((b.day.isoformat(),'long' if close_long else 'short'))
        if long or short:
            if active:open_events.append((b.day.isoformat(),'long' if long else 'short'))
            pos=1 if long else -1
        if close_long and pos==1 or close_short and pos==-1: pos=0
        if active:
            tracked.append(pos)
        lastU,lastD,lastClose,lastLine=up,down,tclose,line
    n=group_days
    return {'phase':phase,'warmup_first_day_utc':str(rows[0].day),'period_days':n,'projection_policy':policy,'rsi_context_model':mode,
            'open_signals':open_events,'market_close_signals':close_events,'states':{str(i):tracked.count(i) for i in (-1,0,1)},
            'match_native_entry_bucket_exact':sum(BOOK.get(d)==s for d,s in open_events),
            'matches_native_order_count':len(open_events)==len(BOOK),
            'native_entry_bucket_distance_days':{str(d): min((abs((date.fromisoformat(d)-date.fromisoformat(o)).days) for o,side in open_events if side==s),default=None) for d,s in BOOK.items()}}


result={}
for asset in ('BTC','ETH'):
    obs,receipt=load(asset)
    results=[]
    for first in (date(2022,12,1), date(2022,12,15), BEGIN):
        rows=[b for b in obs if b.day>=first]
        for phase in range(4):
            for policy in ('historical-wrapper','previous-confirmed-htf'):
                for mode in ('requested-rsi','nested-prior-htf','chart-merged-rsi'):
                    results.append(decision(rows,4,phase,policy,mode))
        results.append(decision(rows,1,0,'previous-confirmed-htf','requested-rsi'))
    result[asset]={'receipts':receipt,'number_of_scenarios':len(results),'scenario_results':results}
    print(asset,len(results),'4D native exact maximal match',max(r['match_native_entry_bucket_exact'] for r in results if r['period_days']==4),
          'fixed daily intent counts',[(len(r['open_signals']),len(r['market_close_signals'])) for r in results if r['period_days']==1])
report={'scope':'Native source arithmetic mapped to declared alternative same-market barmerge/RSI contexts using confirmed daily archive input. No engine emulation is attributed to the publisher. 4D historical-wrapper projects all completed 4D values as history did except one chart-day [1] delay; causal uses previous 4D throughout host day. Daily fixed diagnostic uses earlier full UTC day, source option Fixed TF / D. No broker fills assumed. Native comparator uses raster date buckets for BTC and is incidental for ETH.',
        'archives':result}
(HERE/'signals2823.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
