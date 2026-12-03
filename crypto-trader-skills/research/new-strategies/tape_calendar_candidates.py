"""Select two old date ranges by documented calendar overlap only, without market returns."""
from calendar import monthrange
from collections import defaultdict
from datetime import date,datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import gzip,json,sys

ROOT=Path(__file__).resolve().parent
TARGET=ROOT/'tape_calendar_candidates.json'
DAY=timedelta(days=1)


def load(name,pins):
    raw=(ROOT/name).read_bytes();pins[name]=sha256(raw).hexdigest()
    return json.loads(gzip.decompress(raw) if name.endswith('.gz') else raw)


def select():
    dates=defaultdict(set);pins={}
    def add(key,items):
        for t in items:
            if type(t)==int:dates[datetime.fromtimestamp(t,timezone.utc).date()].add(key)
    events=[('inflation_vintage_events.json','events',['t']),('fomc_post_calendar.json.gz','events',['post','placebo']),
            ('gdp_surprise_vintages.json.gz','release',['t']),('claims_move_releases.json.gz','release',['t']),
            ('retarget_move_blocks.json.gz','rows',['t'])]
    for name,section,keys in events:
        rows=load(name,pins)[section];add(name,(r.get(k) for r in rows for k in keys))
    # Original monthly options expiry study includes every last Friday of both years.
    pins['expiry_gap_protocol.md']=sha256((ROOT/'expiry_gap_protocol.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    for m in range(1,13):
        last=date(2025,m,monthrange(2025,m)[1])
        dates[last-DAY*((last.weekday()-4)%7)].add('expiry_gap_protocol.md')
    start=date(2025,1,1);last=date(2025,10,31)
    # Earlier 2025 calendar analyses covered Sep 1-15 and Nov/Dec; annual event
    # scans still touch some dates. 2026 had extensive broad-window registration.
    pool=[]
    while start+9*DAY<=last:
        days=[start+i*DAY for i in range(10)]
        if not any(date(2025,9,1)<=d<=date(2025,9,15) for d in days):
            hits={str(d):sorted(dates[d]) for d in days if dates[d]}
            pool.append((len(hits),sum(map(len,hits.values())),-start.toordinal(),start,hits))
        start+=DAY
    chosen=[]
    for nd,ns,_,d,hits in sorted(pool):
        if any(abs((d-prev).days)<40 for prev,_ in chosen):continue
        chosen.append((d,dict(first=str(d),last=str(d+9*DAY),event_dates=nd,source_dates=ns,overlaps=hits)))
        if len(chosen)==2:break
    return dict(checked_windows=len(pool),eligible_span=['2025-01-01','2025-10-31'],rank='fewest registered event/placebo dates, then source-date pairs, latest dates as tie-break; start dates separated by >=40 days',events=pins,selected=[v for _,v in sorted(chosen)])

if __name__=='__main__':
    value=select()
    if '--write' in sys.argv:TARGET.write_text(json.dumps(value,indent=2,sort_keys=True)+'\n',encoding='utf8')
    assert json.loads(TARGET.read_bytes())==value
    print(value['checked_windows'],value['selected'])
