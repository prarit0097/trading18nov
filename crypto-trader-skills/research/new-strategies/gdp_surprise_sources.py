from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode,urljoin
from decimal import Decimal as D,ROUND_HALF_UP
from collections import Counter,defaultdict
from bs4 import BeautifulSoup
import gzip,sys,requests,re,json,openpyxl
import claims_move_sources as cm
from claims_move_sources import read,freeze,sha,NY
ROOT=Path(__file__).resolve().parent
CACHE=Path('F:/Trade-research-scratch/gdp-surprise')
FED_URL='https://www.atlantafed.org/-/media/Project/Atlanta/FRBA/Documents/research-and-data/data/gdpnow/GDPTrackingModelDataAndForecasts.xlsx'
ARCH='https://www.bea.gov/news/archive'
PROTO=ROOT/'gdp_surprise_protocol.md'
DOC=ROOT/'gdp_surprise_vintages.json.gz'
BARS=ROOT/'gdp_surprise_spot.json.gz'
SIGNALS=ROOT/'gdp_surprise_signals.json.gz'
def get(url,file):
    if not file.exists():
        r=requests.get(url,timeout=25);r.raise_for_status();file.write_bytes(r.content)
    return file.read_bytes()
def content(b):return BeautifulSoup(b,'html.parser')
def simple(x):return ' '.join(x.replace('\xa0',' ').split())
def round1(x):return D(str(x)).quantize(D('.1'),rounding=ROUND_HALF_UP)
def clock(page):
    m=re.search(r'(?:EMBARGOED UNTIL RELEASE AT|EMBARGOED UNTIL|FOR RELEASE AT)\s+(\d{1,2}:\d\d)\s*([AP])\.?\s*M\.?\s*(E[S,D]?T)\.?\s*,?\s*(?:[A-Za-z]+,\s*)?([A-Za-z]+\s+\d{1,2},\s*\d{4})',page,re.I)
    if not m:return None
    dt=datetime.strptime(m[4]+' '+m[1]+m[2].upper()+'M','%B %d, %Y %I:%M%p').replace(tzinfo=NY)
    assert m[3].upper() in ('ET',dt.tzname());return int(dt.timestamp()),m[0]
def article(u):
    raw=get(u,CACHE/(sha(u.encode())+'.html'));s=content(raw);body=simple(s.get_text(' ',strip=True));ck=clock(body)
    paras=[simple(p.get_text(' ',strip=True)) for p in s.select('p')];section=next((p for p in paras if re.search(r'(real gross domestic product|real gdp).{0,45}(increased|rose|decreased|declined|fell|grew|contracted)',p,re.I)),None)
    m=re.search(r'(?:real gross domestic product(?:\s*\(GDP\))?|Real GDP)\s+(increased|rose|decreased|declined|fell|grew|contracted)\s+(?:at an annual rate of\s+|at an annualized rate of\s+|by\s+)?([\d.]+)\s*percent',section or '',re.I)
    return dict(url=u,sha256=sha(raw),title=simple(s.title.get_text()),clock=ck[1] if ck else None,event=ck[0] if ck else None,headline=section,actual=str(D(m[2])*(-1 if m[1].lower() in ('decreased','declined','fell','contracted') else 1)) if m else None)
def gather():
    CACHE.mkdir(exist_ok=True,parents=True); wbraw=get(FED_URL,CACHE/'gdp.xlsx');book=openpyxl.load_workbook(CACHE/'gdp.xlsx',read_only=True,data_only=True)
    archive_raw=get(ARCH,CACHE/'bea.html');idx={a.get_text(strip=True):a['value'] for a in content(archive_raw).select('#edit-created-1 option')}
    links=set();sources=[]
    for year in range(2019,2027):
        labels=['advance','initial'] if year in (2019,2025) else ['advance']
        for label in labels:
            u=ARCH+'?'+urlencode(dict(field_related_product_target_id=451,created_1=idx[str(year)],title=label));raw=get(u,CACHE/f'index{year}-{label}.html');s=content(raw)
            found={urljoin(ARCH,a['href']) for a in s.select('a[href]') if f'/news/{year}/' in a['href'] and re.search('gross domestic product|^GDP',a.get_text(strip=True),re.I) and not re.search('state|county|industry',a.get_text(strip=True),re.I)}
            links.update(found);sources.append(dict(url=u,sha256=sha(raw),articles=sorted(found)))
    with ThreadPoolExecutor(8) as ex:news=list(ex.map(article,sorted(links)))
    tracks=[r[:4] for r in list(book['TrackRecord'].values)[1:] if isinstance(r[0],datetime) and datetime(2018,12,31)<=r[0]<=datetime(2026,9,30)]
    archives=defaultdict(list)
    for r in list(book['TrackingArchives'].values)[1:]:
        if isinstance(r[0],datetime) and isinstance(r[1],datetime) and isinstance(r[27],(float,int)):archives[r[1]].append(r)
    rows=[]
    words=['first|1st','second|2nd','third|3rd','fourth|4th']
    for q,tr_fore,tr_actual,tr_date in sorted(tracks):
        num=q.month//3;pattern=rf'(?:{words[num-1]}) quarter(?: and (?:year|annual))?(?: of)?[ ,]+{q.year}'
        item=[n for n in news if re.search(pattern,n['title'],re.I)]
        rec=dict(quarter=q.date().isoformat(),track_forecast=str(tr_fore),track_actual=str(tr_actual),track_date=tr_date.date().isoformat(),state='unknown')
        rows.append(rec)
        if len(item)!=1:rec['reason']=f'{len(item)} matching BEA original titles';continue
        n=item[0];rec['original']=n
        if n['event'] is None or n['actual'] is None:rec['reason']='missing explicit embargo or first-release value';continue
        ed=datetime.fromtimestamp(n['event'],NY);matches=[r for r in archives[q] if r[0].date()<ed.date()]
        if not matches:rec['reason']='missing prior dated forecast';continue
        r=max(matches,key=lambda a:a[0]);rec.update(last_forecast_day=r[0].date().isoformat(),archive_forecast=str(r[27]),archive_actual=str(r[31]),archive_release=str(r[32]))
        if round1(r[27])!=round1(tr_fore) or round1(tr_actual)!=D(n['actual']):rec['reason']='vintage mismatch';continue
        rec.update(day=ed.date().isoformat(),t=n['event']+60,x=str(D(n['actual'])-round1(r[27])),state='verified')
    return dict(protocol=sha(PROTO.read_bytes()),workbook_url=FED_URL,workbook_sha256=sha(wbraw),archive_url=ARCH,archive_sha256=sha(archive_raw),indexes=sources,release=rows,originals=news)
def calculate(rows,bars):
    p={(a['day'],a['symbol']):D(a['change']) for a in bars if a['state']=='verified'};data=[]
    for r in rows:
        q=dict(quarter=r['quarter'],day=r.get('day'),x=r.get('x'),t=r.get('t'),document_state=r['state'],y=None)
        if (q['day'],'BTC') in p and (q['day'],'ETH') in p:q['y']=str((p[q['day'],'BTC']+p[q['day'],'ETH'])/2)
        data.append(q)
    tr=[r for r in data if r['day'] and r['day']<'2025' and r['y'] is not None];div=sum(D(v['x'])**2 for v in tr);b=sum(D(v['x'])*D(v['y']) for v in tr)/div if len(tr)>=16 and div else None
    for v in data:
        f=D(v['x'])*b if v['x'] is not None and b is not None else None
        v.update(prediction=str(f) if f is not None else None,side=(int(f>0)-int(f<0)) if f is not None else None,above_stress=bool(f is not None and abs(f)>D('.00267')))
    return dict(trained=len(tr),beta=str(b) if b is not None else None,events=data)
if __name__=='__main__':
    if '--source' in sys.argv:
        a=gather();print([(r['quarter'],r.get('reason'),r.get('original',{}).get('clock'),r.get('original',{}).get('actual')) for r in a['release'] if r['state']!='verified']); print('total',len(a['release']),'verified',sum(r['state']=='verified' for r in a['release']))
        if '--save' in sys.argv:freeze(DOC,a)
    else:
        a=read(DOC);cm.CACHE=CACHE;records=read(BARS)['records'] if BARS.exists() else None
        if records is None:
            jobs=[(r['day'],r['t'],s) for r in a['release'] if r['state']=='verified' for s in ('BTC','ETH')]
            with ThreadPoolExecutor(8) as e:records=list(e.map(cm.candles,jobs))
            freeze(BARS,dict(releases=sha(DOC.read_bytes()),records=records))
        m=calculate(a['release'],records);freeze(SIGNALS,dict(m,docs=sha(DOC.read_bytes()),bars=sha(BARS.read_bytes())));print(m['trained'],m['beta'],[(v['day'],v['x'],v['above_stress']) for v in m['events'] if v['day'] and v['day']>='2025'])
