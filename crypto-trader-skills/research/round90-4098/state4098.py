import csv,hashlib,io,json,itertools
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, UTC
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
R85=HERE.parents[1]/'round85'/'rsi2823'/'public'
START=1673366400000  # 2023-01-11 00:00 UTC+08.
END=1705420800000
DAY=86400000
HOUR=3600000


@dataclass(frozen=True)
class Bar:
    stamp:int
    open:D
    high:D
    low:D
    close:D
    vol:D


def ingest(symbol):
    rows=[]; receipt={}
    for ym in (*(f'2023-{i:02d}' for i in range(1,13)),'2024-01'):
        f=f'{symbol}-1h-{ym}.zip'; p=HERE/f if (HERE/f).is_file() else R85/f
        digest=hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
        assert digest==p.with_suffix('.zip.CHECKSUM').read_text().split()[0]
        receipt[f]=digest
        with ZipFile(p) as package:
            with package.open(package.namelist()[0]) as z:
                rows.extend(Bar(int(r[0]),*map(D,r[1:6])) for r in csv.reader(io.TextIOWrapper(z)) if r[0].isdigit())
    assert all(b.stamp-a.stamp==HOUR for a,b in zip(rows,rows[1:]))
    return rows,receipt


def daybars(rows,start,end,anchor):
    groups=[]
    for _,bars in itertools.groupby((r for r in rows if start<=r.stamp<end),key=lambda r:(r.stamp-anchor)//DAY):
        b=list(bars)
        groups.append((Bar(b[0].stamp,b[0].open,max(x.high for x in b),min(x.low for x in b),b[-1].close,sum(x.vol for x in b)),b[-1].stamp+HOUR))
    assert len(groups)>360
    return groups


def signals(daily,cooldown):
    active=False; inCooldown=False; hi=None; entry=None; result=[]
    for i,(b,end) in enumerate(daily):
        if not active:
            if not inCooldown:
                entry=b.close;hi=b.high;active=True
                result.append((i,'entry',None))
            inCooldown=False
            continue
        hi=max(hi,b.high)
        tp=hi>=entry*D('1.01') and b.low<=hi
        sl=b.low<=entry*D('0.97')
        if tp or sl:
            result.append((i,'close','both' if tp and sl else 'TP' if tp else 'SL'));active=False;inCooldown=cooldown
    return result


def replay(daily,actions,where,offset):
    cash=D(0); fee=D(0); ledger=[]; prev=None
    for idx,side,reason in actions:
        b,t=daily[idx]
        if where=='next-open' and idx+1==len(daily):continue
        px=daily[idx+1][0].open if where=='next-open' else b.close
        px+=offset if side=='entry' else -offset
        if side=='entry':
            assert prev is None
            gross=D(0);prev=px
        else:
            assert prev is not None
            gross=px-prev;prev=None
        cash+=gross; fee+=px*D('.0001')
        ledger.append({'signal_day_start_ms':b.stamp,'signal_complete_ms':t,'side':side,'reason':reason,'price':px,'gross':gross})
    return {'fills':len(ledger),'gross':cash,'fees':fee,'open':prev,'ledger':ledger}


def utc(x):return datetime.fromtimestamp(x/1000,UTC).isoformat()


all_results={}
for sym in ('BTCUSDT','ETHUSDT'):
    rows,receipt=ingest(sym)
    cases=[]
    for date_mode,start,anchor in [('partial UTC first day',START,0),('first complete UTC day',START//DAY*DAY+DAY,0),('UTC+8 day buckets',START,16*HOUR),('whole UTC Jan10 backward expansion',START//DAY*DAY,0)]:
        dk=daybars(rows,start,END,anchor)
        for cooldown in (True,False):
            actions=signals(dk,cooldown)
            for where in ('next-open','same-close'):
                for offset in (D('0'),D('.001')):
                    score=replay(dk,actions,where,offset)
                    cases.append({'mode':date_mode,'start':utc(start),'source_cooldown':cooldown,'fill_policy':where,'price_offset':offset,**score})
    print(sym,[(k['mode'],k['source_cooldown'],k['fill_policy'],k['fills'],str(k['gross']),str(k['fees'])) for k in cases if k['price_offset']==0])
    all_results[sym]={'archive_sha256':receipt,'models':cases}
(HERE/'native4098.json').write_text(json.dumps(all_results,default=str,indent=2)+'\n',encoding='utf-8')
