"""Recover the original FMZ publisher's weekly level clock from visible plot pixels."""
import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from PIL import Image


SOURCE = '9abb31f19fb652b250a4c3b60cc4657f8c37542bfa94fb4cb4016fc8ac3333bf'
IMAGE = '32319afcec34268517b529fc1088579af4c9a25ce1fddba0bb24424738ebd35a'
SOURCE_URL = 'https://www.fmz.com/strategy/442248'
SCREEN_URL = 'https://www.fmz.com/upload/asset/ef74cb8c02fc0b6d53.png'
BASE_URL = 'https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT'
END_OPEN = datetime(2024,1,31,12,tzinfo=UTC)
END_CENTER_X = 1609
GREEN = (0,230,118)
RED = (255,82,82)
BODY_UP = (28,175,131)
SIX_HOUR = timedelta(hours=6)
WEEK = timedelta(days=7)
# Plotted right-hand series begin at the center of the Thursday candle. Use the
# uninterrupted portions of the opaque high and low strokes between markers.
VISIBLE = (
    (445, 546, 678, (446, 607), (446, 606)),
    (613, 557, 669, (614, 774), (614, 773)),
    (781, 555, 638, (782, 864), (782, 864)),
    (1117, 450, 619, (1149, 1277), (1118, 1277)),
    (1285, 423, 645, (1286, 1447), (1302, 1447)),
    (1453, 600, 727, (1454, 1553), (1454, 1603)),
)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def market(folder, cadence, step):
    output = []
    receipts = []
    for month in ('2023-12','2024-01'):
        path = folder/f'BTCUSDT-{cadence}-{month}.zip'
        digest, name = path.with_suffix('.zip.CHECKSUM').read_text().split()
        assert path.name == name and fingerprint(path) == digest
        with ZipFile(path) as archive:
            [member] = archive.namelist()
            with io.TextIOWrapper(archive.open(member),encoding='ascii') as source:
                rows = [(datetime.fromtimestamp(int(r[0])/1_000,UTC), *map(D,r[1:5]))
                        for r in csv.reader(source) if r[0].isdigit()]
        assert len(rows)==timedelta(days=31)//step
        assert all(a[0] + step == b[0] for a,b in zip(rows,rows[1:]))
        if output:
            assert output[-1][0]+step==rows[0][0]
        output.extend(rows)
        receipts.append({'url':f'{BASE_URL}/{cadence}/{path.name}','sha256':digest,'rows':len(rows)})
    return output,receipts


def extremes(bars,start,end):
    part=[bar for bar in bars if start <= bar[0] < end]
    return max(bar[2] for bar in part), min(bar[3] for bar in part)


def chart_time(pixel_x):
    delta, remainder = divmod(END_CENTER_X-pixel_x,6)
    assert remainder==0
    return END_OPEN-delta*SIX_HOUR


def verify(document,screen,earlier,minute_dir,hour_dir,out):
    assert fingerprint(document)==SOURCE and fingerprint(screen)==IMAGE
    source=document.read_text(encoding='utf-8')
    assert 'tf = input(\'W\'' in source and 'request.security(syminfo.tickerid, tf, high[1])' in source
    assert 'request.security(syminfo.tickerid, tf, low[1])' in source
    report=json.loads(earlier.read_bytes())
    assert report['source_sha256']==SOURCE and report['author_image_sha256']==IMAGE
    assert report['terminal_chart_witness']['opening_utc']==END_OPEN.isoformat()
    screenshot=Image.open(screen).convert('RGB')
    assert screenshot.size==(1751,1891)
    px=screenshot.load()
    quarter,q_manifest=market(minute_dir,'15m',timedelta(minutes=15))
    hours,h_manifest=market(hour_dir,'1h',timedelta(hours=1))
    last=[r for r in quarter if END_OPEN<=r[0]<END_OPEN+timedelta(hours=4)]
    assert len(last)==16 and last[-1][4]==D('43341.8')
    peak=max(quarter,key=lambda x:x[2]); assert peak[2]==D('49027.50')
    assert chart_time(1129)<=peak[0]<chart_time(1129)+SIX_HOUR
    terminal_body=[y for y in range(550,650) if px[END_CENTER_X,y]==BODY_UP]
    assert (min(terminal_body),max(terminal_body))==(589,608)
    # Chart tick spacing is about 58 pixels per 2,000 USDT. The terminal candle
    # pixel bounds cap error from rasterization and the subpixel renderer.
    def estimate_y(price):
        return D('588')-(price-D('43341.8'))*D('.029')

    observed=[]
    for x,high_y,low_y,high_span,low_span in VISIBLE:
        for y,span,color in ((high_y,high_span,GREEN),(low_y,low_span,RED)):
            assert all(px[col,y]==color for col in range(span[0],span[1]+1))
        clock=chart_time(x)
        h,l=extremes(quarter,clock-WEEK,clock)
        assert (h,l)==extremes(hours,clock-WEEK,clock)
        residual=[abs(D(y)-estimate_y(price)) for y,price in [(high_y,h),(low_y,l)]]
        assert clock.hour==0 and clock.weekday()==3 and max(residual)<D('2.1')
        observed.append({'transition_center_x':x,'observed_thursday_utc':clock.isoformat(),
                         'prior_open_utc':(clock-WEEK).isoformat(),'high':h,'low':l,
                         'opaque_high_stroke':(high_y,*high_span),'opaque_low_stroke':(low_y,*low_span),
                         'absolute_pixel_residuals':residual})
    monday=[]
    for item in observed:
        end=datetime.fromisoformat(item['observed_thursday_utc'])-timedelta(days=3)
        h,l=extremes(quarter,end-WEEK,end)
        monday.append({'comparison_week_end_utc':end.isoformat(),'high':h,'low':l,
                       'matches_both_plotted_levels':(h,l)==(item['high'],item['low'])})
    assert sum(x['matches_both_plotted_levels'] for x in monday)<len(observed)
    evidence={
        'id':4774,'source_url':SOURCE_URL,'chart_url':SCREEN_URL,'source_sha256':SOURCE,'image_sha256':IMAGE,
        'earlier_terminal_reference_sha256':fingerprint(earlier),
        'market_archive_manifest':q_manifest+h_manifest,'terminal_bar_open_utc':END_OPEN.isoformat(),
        'largest_exchange_trade_bar_open_utc':peak[0].isoformat(),'terminal_body_pixels':terminal_body,
        'chart_x_step_pixels_per_6h':6,'visible_level_transitions':observed,'comparison_against_previous_monday_clock':monday,
        'interpretation':'Six price bands from the pinned native publisher image match both independent 15-minute and 1-hour Binance archive extrema. Their visible step transitions coincide with the start of Thursday UTC bars and the completed Thursday-to-Thursday week. The crowded January 4 transition was excluded from raster measurement. This anchors chart aggregation; it does not establish short input overrides or the native fill ordering.',
        'coverage':[[4774,'Pending · original Thursday UTC weekly levels verified',
                     'Six readable FMZ plot transitions match prior Thursday-to-Thursday ranges in official 15m and 1h Binance tapes. Previous Monday-week diagnostics use a different clock. The native short quantity, zero-order treatment and fill sequence remain unverified.']],
        'results':[],
    }
    out.write_bytes((json.dumps(evidence,indent=2,ensure_ascii=False,default=str)+'\n').encode())
    print(fingerprint(out))
    print('Verified chart levels',[(r['observed_thursday_utc'],r['high'],r['low']) for r in observed])
    print('Monday matches',sum(x['matches_both_plotted_levels'] for x in monday))


if __name__=='__main__':
    verify(*map(Path,sys.argv[1:]))
