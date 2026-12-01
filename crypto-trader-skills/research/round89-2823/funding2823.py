import csv
import hashlib
import io
import json
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
from PIL import Image

HERE=Path(__file__).resolve().parent
R85=HERE.parents[1]/'round85'/'rsi2823'/'public'
BASE='https://data.binance.vision/data/futures/um/monthly'
IMAGE='e8604221a1763c7c169c2f0fbb1e2573fbe7e8cefd1d74e14870b4a60fa6b77e'
DAY=86400000
PUBLISHED_FUNDING_GAP=D('-299.6005140150005')
END_DAY=date(2023,11,1)
BOOK=[('Long 1',1,'2023-03-21','2023-05-12','.541'),
      ('Short 1',-1,'2023-06-13','2023-06-21','.574'),
      ('Long 2',1,'2023-06-25','2023-08-17','.476'),
      ('Short 2',-1,'2023-09-13','2023-10-02','.552'),
      ('Long 3',1,'2023-10-23',None,'.464')]


def sha(p): return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()

def ms(day): return int(datetime.combine(day,datetime.min.time(),tzinfo=UTC).timestamp()*1000)

def day(s): return date.fromisoformat(s)

def utc(n): return datetime.fromtimestamp(n/1000,UTC).isoformat(timespec='milliseconds')


im_path=HERE/'publisher2823.png'
assert sha(im_path)==IMAGE
im=Image.open(im_path).convert('RGB')
assert im.size==(1748,1898)
pixel=im.load()

def color_columns(bbox,color):
    x0,y0,x1,y1=bbox
    return Counter(x for y in range(y0,y1) for x in range(x0,x1) if pixel[x,y]==color)


blue=(57,96,248)
purple=(194,41,243)
redarrow=(233,60,75)
redcandle=(239,83,80)
last=color_columns((1607,420,1612,520),redcandle)
assert sorted(last)==[1608,1609,1610,1611]
anchor=D(min(last)+max(last))/2
assert anchor==D('1609.5')

positions=[]
entry_windows=[((255,620,266,640),blue,D('259.5')),((758,605,770,628),redarrow,D('763.5')),
               ((832,550,840,583),blue,D('835.5')),((1312,598,1320,627),redarrow,D('1315.5')),
               ((1552,557,1561,593),blue,D('1555.5'))]
close_windows=[((569,580,577,613),purple,D('571.5')),((804,623,817,674),purple,D('805.5')),
               ((1149,549,1159,574),purple,D('1153.5')),((1427,622,1438,645),purple,D('1429.5')),None]
for row,(start_rect,start_color,start_x),closer in zip(BOOK,entry_windows,close_windows,strict=True):
    name,side,opening,closing,size=row
    assert (anchor-start_x)%6==0 and END_DAY-timedelta(days=int((anchor-start_x)/6))==day(opening)
    start_hist=color_columns(start_rect,start_color)
    mid=int(start_x)
    assert start_hist[mid]>=5 and start_hist[mid+1]>=5, (name,start_x,start_hist)
    item={'campaign':name,'direction':'long' if side==1 else 'short','quantity_from_label':size,
          'entry_date_bucket_utc':opening,'entry_x':start_x,'entry_color_histogram':dict(sorted(start_hist.items()))}
    if closer is not None:
        end_rect,end_color,end_x=closer
        marker_day=END_DAY-timedelta(days=int((anchor-end_x)/6))
        assert 0 <= (day(closing)-marker_day).days <= 1
        hist=color_columns(end_rect,end_color)
        mid=int(end_x)
        assert hist[mid]>=4 and hist[mid+1]>=4, (name, end_x, hist)
        item.update({'close_date_bucket_utc':closing,'close_marker_day_utc':str(marker_day),'close_x':end_x,'close_color_histogram':dict(sorted(hist.items()))})
    positions.append(item)
# The daily price plot's order annotation dates agree with independently spaced lower exposure bands.
for y,col,checks in [(1684,(160,164,239),((472,753),(999,1286),(1658,1698))),
                     (1704,(245,133,160),((932,974),(1437,1539)))]:
    for a,b in checks:
        assert all(pixel[x,y]==col for x in range(a,b+1))
assert all(pixel[x,1713]==(245,133,160) for x in range(932,942))
assert all(pixel[x,1713]!=(245,133,160) for x in range(943,975))

receipts={}
def archive(home,n,prefix,url):
    p=home/(prefix+n)
    check=(home/(p.name+'.CHECKSUM')).read_text().split()[0]
    assert sha(p)==check
    receipts[p.name]={'url':url,'sha256':check}
    with ZipFile(p) as z:
        with z.open(z.namelist()[0]) as f:
            return [a for a in csv.reader(io.TextIOWrapper(f)) if a[0].isdigit()]

history={}
mark={}
for m in range(3,12):
    ym=f'2023-{m:02}'
    name=f'BTCUSDT-fundingRate-{ym}.zip'
    r=archive(HERE,name,'',f'{BASE}/fundingRate/BTCUSDT/{name}')
    history.update({int(v[0]):D(v[2]) for v in r})
    name=f'BTCUSDT-1m-{ym}.zip'
    r=archive(HERE,name,'mark-',f'{BASE}/markPriceKlines/BTCUSDT/1m/{name}')
    mark.update({int(v[0]):tuple(map(D,v[1:5])) for v in r})


def value_bounds(t,credit):
    t0=t//60000*60000
    m0,m1=mark[t0-60000],mark[t0]
    lo,hi=sorted((credit*min(m0[2],m1[2]),credit*max(m0[1],m1[1])))
    return lo,hi,credit*m0[3]


def calc(short_step_fraction):
    by_campaign=[]
    for label,sign,opening,closing,q in BOOK:
        qty=D(q)
        op=ms(day(opening));cl=ms(day(closing)) if closing else ms(day('2023-11-01'))+16*3600000
        rate_events={t:f for t,f in history.items() if op<=t<cl+(DAY if closing else 0)}
        first=[op]+[t+1 for t in rate_events if op<=t<op+DAY]
        ends=([cl]+[t+1 for t in rate_events if cl<=t<cl+DAY]) if closing else [cl]
        timing=[]
        for a in first:
            for z in ends:
                funding=[]
                for t,f in rate_events.items():
                    if a<=t<z:
                        exposure=qty*(1-short_step_fraction) if label=='Short 1' and t>=ms(day('2023-06-15')) else qty
                        funding.append(value_bounds(t,-D(sign)*exposure*f))
                timing.append(([sum(row[i] for row in funding) for i in range(3)],len(funding)))
        by_campaign.append({'name':label,'cash_min':min(v[0][0] for v in timing),'cash_max':max(v[0][1] for v in timing),
                            'cash_nominal_estimate':timing[0][0][2],
                            'events_range':[min(v[1] for v in timing),max(v[1] for v in timing)],'timing_cases':len(timing)})
    lo=sum(v['cash_min'] for v in by_campaign);hi=sum(v['cash_max'] for v in by_campaign)
    return {'short1_step_fraction_at_june15_boundary':short_step_fraction,'net_funding_min':lo,'net_funding_max':hi,
            'native_residual_fit':lo<=PUBLISHED_FUNDING_GAP<=hi,'net_funding_nominal':sum(v['cash_nominal_estimate'] for v in by_campaign),
            'campaign_funding':by_campaign}


scopes=[calc(step) for step in map(D,('0','.05','.0975','.142625'))]
for r in scopes: print(r['short1_step_fraction_at_june15_boundary'],r['net_funding_min'],r['net_funding_max'],r['net_funding_nominal'],r['native_residual_fit'])
qty=D('.464'); notional=D('1391.1370064')*10; inferred_entry=notional/qty; eval_price=inferred_entry+D('1999.329136')/qty
assert inferred_entry==D('29981.401') and eval_price==D('34290.3')
oct_hourly='BTCUSDT-1h-2023-10.zip'
rows=archive(R85,oct_hourly,'',f'{BASE}/klines/BTCUSDT/1h/{oct_hourly}')
h={int(v[0]):D(v[1]) for v in rows}
assert inferred_entry-h[ms(day('2023-10-23'))]==D('.001')
assert eval_price==h[ms(day('2023-10-31'))+16*3600000]
current_free_model=D('50000')-D('3600.033486')-D('13.22532464')+PUBLISHED_FUNDING_GAP-D('1391.1370064')
result={'publisher_image_sha256':IMAGE,'native_cohorts':positions,'exact_lower_exposure_bands':{'long_runs':[(472,753),(999,1286),(1658,1698)],
            'short_runs':[(932,974),(1437,1539)],'first_short_visible_quantity_step':{'step_x_interval':[941,943],'candidate_utc_bucket':'2023-06-15'}},
        'funding_sensitivity':scopes,'native_cash_residual':str(PUBLISHED_FUNDING_GAP),
        'last_position':{'printed_quantity_base_btc':qty,'conditional_open_notional_at_10x':notional,
            'conditional_fill_price':inferred_entry,'verified_oct23_first_hour_open':h[ms(day('2023-10-23'))],
            'conditional_open_pnl_valuation_price':eval_price,'historical_matching_hour_utc':'2023-10-31T16:00:00.000+00:00',
            'screenshot_current_free_usdt':'44694.3','rough_free_balance_from_visible_components':current_free_model,
            'scope':'Formula requires the printed amount and a 10x initial-margin value. The terminal asset row and chart use different native sampling or accounting state. Price identities are conditional, not an exact ledger.'},
        'archives':receipts}
(HERE/'funding2823.json').write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
