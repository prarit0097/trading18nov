from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from PIL import Image
import csv, io, json, numpy as np

URLS = {
  'spot':'https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2020-04.zip',
  'perp':'https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1m/BTCUSDT-1m-2020-04.zip',
}
HASHES = {
  'spot':'83e052ee74ede21aa617830c121ce052e5f29b735710fe65159fc594b2028301',
  'perp':'f45228183c21030fc3a787109eada99187d9ba8c4d5d7ea5c178967150fa7467',
}
utc = timezone.utc
base = int(datetime(2020,4,9,tzinfo=utc).timestamp()/60)

def minute_lanes(venue):
    path = Path(f'{venue}-BTCUSDT-1m-2020-04.zip')
    assert sha256(path.read_bytes()).hexdigest() == HASHES[venue]
    with ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            values = []
            for row in csv.reader(io.TextIOWrapper(f)):
                if not row[0].isdigit():
                    continue
                values.append((int(row[0])//60000,*map(float,row[1:5])))
    values = np.asarray(values)
    values=values[(base-3*1440<=values[:,0])&(values[:,0]<base+8*1440)]
    assert np.all(np.diff(values[:,0])==1), np.where(np.diff(values[:,0])!=1)[0]
    return int(values[0,0]), values[:,1:]

def kucoin_spot_minute_lanes():
    manifest=json.loads(Path('kucoin-spot-manifest.json').read_bytes())
    values=[]
    for record in manifest:
        payload=Path(record['file']).read_bytes()
        assert sha256(payload).hexdigest()==record['sha256']
        response=json.loads(payload)
        for ts,o,c,h,l,*_ in response['data']:
            values.append((int(ts)//60,float(o),float(h),float(l),float(c)))
    values=np.asarray(sorted(values))
    assert np.all(np.diff(values[:,0])==1)
    return int(values[0,0]), values[:,1:]

chart = Path('chart.png')
assert sha256(chart.read_bytes()).hexdigest() == '9912106910583ccac61c4e2f5e9bae21a589a955374e3fc83fe2b58295f657cb'
pix=np.asarray(Image.open(chart)).astype('int16')
r,g,b=(pix[:,:,i] for i in range(3))
bright_candles=((r>180)&(g<50)&(b<70))|((g>=65)&(r<60)&(b<75))
bright_candles[:95,:]=bright_candles[1160:,:]=False
x0=497.0
px_per_day=366.0
price_axis=lambda y:7400+(147-y)/1.17

columns = []
observed_hi = []
observed_lo = []
for x in range(151,2694):
    ys=np.flatnonzero(bright_candles[:,x])
    if ys.size:
        columns.append(x)
        observed_hi.append(price_axis(ys.min()))
        observed_lo.append(price_axis(ys.max()))
columns=np.asarray(columns)
observed_hi=np.asarray(observed_hi)
observed_lo=np.asarray(observed_lo)
observed_mid=(observed_hi+observed_lo)/2
display_minutes=base+(columns-x0)/px_per_day*1440
assert len(columns)>2400

def find_model(venue):
    min0, mins=kucoin_spot_minute_lanes() if venue=="KuCoin spot" else minute_lanes(venue)
    candidates=[]
    for width in (1,3,5,10,15,30,60):
        off=(-min0)%width
        a=mins[off:]
        a=a[:len(a)//width*width].reshape(-1,width,4)
        kls=np.column_stack((a[:,0,0],a[:,:,1].max(axis=1),a[:,:,2].min(axis=1),a[:,-1,3]))
        med=(kls[:,1]+kls[:,2])/2
        first=min0+off
        best=None
        for delta in range(-900,901):
            ids=np.floor((display_minutes+delta-first)/width).astype('int64')
            residual=med[ids]-observed_mid
            mae=float(np.mean(abs(residual)))
            if best is None or mae<best[0]:
                best=(mae,delta,ids,residual)
        _,delta,ids,residual=best
        candidates.append({
           'bar_minutes':width,'add_minutes_to_chart_labels_for_utc_including_bar_phase':delta,
           'mean_abs_midwick_diff_usd':round(float(np.mean(abs(residual))),4),
           'median_abs_midwick_diff_usd':round(float(np.median(abs(residual))),4),
           'mean_signed_midwick_diff_usd':round(float(np.mean(residual)),4),
           'rmse_midwick_usd':round(float(np.sqrt(np.mean(residual**2))),4),
           'fraction_within_5_usd':round(float(np.mean(abs(residual)<=5)),5),
           'mean_abs_high_diff_usd':round(float(np.mean(abs(kls[ids,1]-observed_hi))),4),
           'mean_abs_low_diff_usd':round(float(np.mean(abs(kls[ids,2]-observed_lo))),4),
        })
    return candidates

extremes = []
for j,x in enumerate(range(131,2693,366),8):
    ys,_=np.where(bright_candles[:,x:x+366])
    extremes.append({'display_date':f'2020-04-{j:02d}', 'top_y_pixel':int(ys.min()), 'bottom_y_pixel':int(ys.max()),'high_estimate_usd':round(float(price_axis(ys.min())),4),'low_estimate_usd':round(float(price_axis(ys.max())),4)})
models={v:find_model(v) for v in (*URLS,'KuCoin spot')}
report={'chart_coordinates':{'x_first_labeled_midnight':x0,'x_distance_per_day':px_per_day,'y_first_price_label':147,'first_price_label':7400,'px_per_usd':1.17},
        'raster_columns':int(len(columns)),'extremes':extremes,
        'archive':{v:{'url':URLS[v],'sha256':HASHES[v],'provider_checksum':URLS[v]+'.CHECKSUM'} for v in URLS},
        'minute_tape_candidates':models,'kucoin_spot_archive':json.loads(Path('kucoin-spot-manifest.json').read_bytes()),
        'limitations':'Pixel antialiasing, candle widths and multiple prices per x affect approximate levels. Agreement is not venue proof. The time shift combines timezone and candle placement phase.'}

window_compare=[]
native={s:{x[0]//60000:x[1:5] for x in json.loads(Path('kucoin-'+s+'-480.json').read_bytes())['data']} for s in ('XBTUSDM','XBTUSDTM')}
archives={'Binance '+s:minute_lanes(s) for s in URLS}
archives['KuCoin spot']=kucoin_spot_minute_lanes()
for start in range(base-960,base+6*1440,480):
    finish=start+480
    mask=(display_minutes>=start)&(display_minutes<finish)
    if mask.sum() < 118:
        continue
    top=float(observed_hi[mask].max())
    bottom=float(observed_lo[mask].min())
    witness={'window_start_utc':datetime.fromtimestamp(start*60,utc).isoformat(),'chart_column_count':int(mask.sum()),'estimated_high':round(top,5),'estimated_low':round(bottom,5),'markets':{}}
    for symbol,bars in native.items():
        o,h,l,c=bars[start]
        witness['markets'][symbol]={'high':h,'low':l,'high_error':round(h-top,5),'low_error':round(l-bottom,5)}
    for venue,(origin,bars) in archives.items():
        window=bars[start-origin:finish-origin]
        assert len(window)==480
        h=float(window[:,1].max())
        l=float(window[:,2].min())
        witness['markets'][venue]={'high':h,'low':l,'high_error':round(h-top,5),'low_error':round(l-bottom,5)}
    window_compare.append(witness)
assert len(window_compare)>=19
summary={}
for symbol in window_compare[0]['markets']:
    high=[w['markets'][symbol]['high_error'] for w in window_compare]
    low=[w['markets'][symbol]['low_error'] for w in window_compare]
    summary[symbol]={
       'absolute_mean_error_high':round(float(np.mean(np.abs(high))),5),
       'absolute_mean_error_low':round(float(np.mean(np.abs(low))),5),
       'absolute_median_error_high':round(float(np.median(np.abs(high))),5),
       'absolute_median_error_low':round(float(np.median(np.abs(low))),5),
       'count_high_and_low_within_4_usd':sum(abs(x)<=4 and abs(y)<=4 for x,y in zip(high,low)),
    }
report['window_comparisons_8h_utc']={'windows':window_compare,'summary':summary,'interpretation':'Candlestick color pixel extremes include stroke width and antialiasing. Close agreement supports venue attribution. It cannot establish order venue, fills or parameters.'}

Path('chart-raster-receipt.json').write_bytes((json.dumps(report,indent=2)+'\n').encode())
print(json.dumps({v:min(m,key=lambda r:r['mean_abs_midwick_diff_usd']) for v,m in models.items()},indent=2))
