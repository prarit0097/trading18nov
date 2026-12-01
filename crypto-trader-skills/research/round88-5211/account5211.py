import csv
import hashlib
import io
import json
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from PIL import Image

HERE=Path(__file__).resolve().parent
ARCHIVES='https://data.binance.vision/data/futures/um/monthly'
IMAGE_EXPECTED='240e9b42928c0d6d0ff6625f373a4184b1f3c35ec3d0d45db9b953b7408875ed'
GROSS=D('3743.359936')
FEES=D('20.714466908')
ESTIMATED=D('3725.6783411279976')
GAP=ESTIMATED-(GROSS-FEES)
DAYS=[date(2023,6,18),date(2023,6,20),date(2023,9,29),date(2023,10,1)]
ENTRY_SIZES=(D('1.883'),D('1.919'))


def sha(path):
    return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()


def timestamp(d):
    return int(datetime(d.year,d.month,d.day,tzinfo=UTC).timestamp())*1000


def utc(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat(timespec='milliseconds')


def chart():
    raw=HERE/'publisher5211.png'
    assert sha(raw)==IMAGE_EXPECTED
    image=Image.open(raw).convert('RGB')
    assert image.size==(1749,1899)
    pix=image.load()
    def columns(bbox,c):
        left,top,right,bottom=bbox
        return Counter(x for y in range(top,bottom) for x in range(left,right) if pix[x,y]==c)
    green=(38,166,154)
    blue=(57,96,248)
    magenta=(194,41,243)
    candle=columns((1606,420,1612,685),green)
    assert sorted(candle)==[1607,1608,1609,1610] and len(set(candle.values()))==1
    terminal=D('1608.5')
    peer=columns((1594,433,1600,474),green)
    assert sorted(peer)==[1595,1596,1597,1598]
    assert terminal-(D(min(peer)+max(peer))/2)==12  # two daily bars at six px each
    groups=[((482,663,519,702),blue,D('498.5')),((496,637,520,654),magenta,D('510.5')),
            ((1102,658,1144,695),blue,D('1116.5')),((1119,637,1144,654),magenta,D('1128.5'))]
    selections=[]
    for bbox,color,x in groups:
        hit=columns(bbox,color)
        if color==magenta:
            pos=sorted(c for c,n in hit.items() if n==max(hit.values()))
            assert len(pos)==2 and D(sum(pos))/2==x
        else:
            assert len(hit)==5 and sum(hit.values())==30 and x==D(min(hit))+D('1.5')
        assert (terminal-x)%6==0
        day=date(2023,12,20)-timedelta(days=int((terminal-x)/6))
        selections.append({'x':str(x),'day_utc_inferred':day.isoformat(), 'exact_pixel_histogram':dict(sorted(hit.items()))})
    assert [x['day_utc_inferred'] for x in selections]==[x.isoformat() for x in DAYS]
    line=(124,181,236)
    zones=((range(650,750),range(1558,1572)),(range(930,1030),range(1492,1510)),(range(1500,1600),range(1415,1435)))
    plateau=[]
    for cols,rows in zones:
        found=[y for y in rows if all(pix[x,y]==line for x in cols)]
        assert len(found)==1
        plateau.append(found[0])
    assert plateau==[1567,1499,1421]
    # Allow two pixels for differences of anti-aliased plateau positions.
    before,after,terminal_y=plateau
    first_pnl_band=((D(before-after-2)/D(before-terminal_y+2))*ESTIMATED,
                    (D(before-after+2)/D(before-terminal_y-2))*ESTIMATED)
    return {'pnl_line_y_positions':plateau,'first_closed_equity_step_bounded_usdt':first_pnl_band,
            'sha256':sha(raw),'rightmost_candle_known_from_R53':'2023-12-20 00:00 UTC to 16:00 UTC','terminal_body_x':str(terminal),
            'pixels_per_calendar_day':6,'marker_days':selections,
            'qualification':'Marker columns locate daily chart buckets; manual positioning and synthetic marker semantics do not prove order timestamps, queue priority, sizes, executed quote prices or liquidation.'}


reports={}

def read_archive(prefix,kind,interval,month):
    original=f'BTCUSDT-{interval}-{month}.zip'
    path=HERE/(prefix+original)
    expected=(HERE/(path.name+'.CHECKSUM')).read_text().split()[0]
    assert sha(path)==expected
    url=f'{ARCHIVES}/{kind}/BTCUSDT/'+(interval+'/' if kind!='fundingRate' else '')+original
    reports[path.name]={'source':url,'sha256':expected}
    with ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            return [r for r in csv.reader(io.TextIOWrapper(f)) if r[0].isdigit()]


marks={}
trading={}
funding_zip={}
for m in ('2023-06','2023-09','2023-10'):
    month=read_archive('markPriceKlines-','markPriceKlines','1m',m)
    assert all(int(b[0])-int(a[0])==60000 for a,b in zip(month,month[1:]))
    marks.update({int(r[0]):tuple(map(D,r[1:5])) for r in month})
    month=read_archive('klines-','klines','5m',m)
    assert all(int(b[0])-int(a[0])==300000 for a,b in zip(month,month[1:]))
    trading.update({int(r[0]):tuple(map(D,r[1:5])) for r in month})
    for r in read_archive('','fundingRate','fundingRate',m):
        funding_zip[int(r[0])]=D(r[2])
funding={}
for i in (0,1):
    p=HERE/f'funding-{i}.json'
    for e in json.loads(p.read_text()):
        assert not e['markPrice']
        ms=e['fundingTime']
        r=D(e['fundingRate'])
        assert funding_zip[ms]==r and e['symbol']=='BTCUSDT'
        pms=ms//60000*60000
        neighboring=(marks[pms-60000],marks[pms])
        funding[ms]=(r,min(a[2] for a in neighboring),max(a[1] for a in neighboring))
    reports[p.name]={'source':'https://fapi.binance.com/fapi/v1/fundingRate','sha256':sha(p)}


def price_day(d):
    ms=timestamp(d)
    vals=[trading[x] for x in range(ms,ms+86400000,300000)]
    return min(x[2] for x in vals),max(x[1] for x in vals),vals[0][0],vals[-1][3]


def derivative_credit(open_d,close_d,size,shift=0):
    open_d+=timedelta(days=shift)
    close_d+=timedelta(days=shift)
    o,c=timestamp(open_d),timestamp(close_d)
    day=86400000
    available={ms:data for ms,data in funding.items() if o<=ms<c+day}
    assert len(available)>=3
    open_cuts=[o]+[ms+1 for ms in available if ms<o+day]
    close_cuts=[c]+[ms+1 for ms in available if c<=ms<c+day]
    possible=[]
    for a in open_cuts:
        for b in close_cuts:
            lower=upper=D(0)
            hits=[]
            for ms,(rate,lo,hi) in available.items():
                if not a<=ms<b: continue
                raw=sorted((-size*rate*lo,-size*rate*hi))
                lower+=raw[0]
                upper+=raw[1]
                hits.append(utc(ms))
            possible.append((lower,upper,hits))
    lo=min(possible,key=lambda x:x[0]);hi=max(possible,key=lambda x:x[1]);
    return {'settlement_events_checked':len(available),'event_subsets_tested':len(possible),
            'min_funding_credit_usdt':lo[0],'max_funding_credit_usdt':hi[1],
            'min_scenario_utc':lo[2],'max_scenario_utc':hi[2],
            'mandatory_intermediate_funding_events_utc':[utc(ms) for ms in available if o+day<=ms<c],
            'event_rates_and_bounds':[[utc(ms),*v] for ms,v in available.items()]}


def combine_funding(shift):
    first=derivative_credit(*DAYS[:2],ENTRY_SIZES[0],shift)
    second=derivative_credit(*DAYS[2:],ENTRY_SIZES[1],shift)
    lo=first['min_funding_credit_usdt']+second['min_funding_credit_usdt']
    hi=first['max_funding_credit_usdt']+second['max_funding_credit_usdt']
    return {'shift_days_both_cohorts':shift,'min_usdt':lo,'max_usdt':hi,'observed_residual_inside':lo<=GAP<=hi,
            'first':first,'second':second}


CHART=chart()
PRICE_DAYS={str(d):list(price_day(d)) for d in DAYS}
nominal_funding=combine_funding(0)
assert not nominal_funding['observed_residual_inside']
assert nominal_funding['max_usdt'] < 0 and GAP > 0
funding_by_shift=[combine_funding(shift) for shift in (-1,0,1)]
first_open_ref=D('26508.8')
first_r46_size=ENTRY_SIZES[0]
first_r46_split_gross=first_r46_size*(D('.2')*(D('26773.9')-first_open_ref)+D('.8')*(D('26732.3')-first_open_ref))
assert first_r46_split_gross < CHART['first_closed_equity_step_bounded_usdt'][0]
lo_entry=sum(ENTRY_SIZES[i]*PRICE_DAYS[str(d)][0] for i,d in enumerate(DAYS[::2]))
hi_entry=sum(ENTRY_SIZES[i]*PRICE_DAYS[str(d)][1] for i,d in enumerate(DAYS[::2]))
reported_fee_floor=2*lo_entry*D('0.0007')
turnover_range=(2*lo_entry+GROSS,2*hi_entry+GROSS)
fee_bounds_pct=(D(100)*FEES/turnover_range[1],D(100)*FEES/turnover_range[0])
assert fee_bounds_pct[0] < D('.01') < fee_bounds_pct[1] < D('.07')
assert GROSS%D('.0001')!=0
report={'chart':CHART,'binance_market_receipts':reports,'marker_day_raw_5m_range_low_high_open_close':PRICE_DAYS,
        'ledger':{'gross_usdt':GROSS,'commission_usdt':FEES,'estimated_return_usdt':ESTIMATED,'gross_minus_commission_usdt':GROSS-FEES,
                  'observed_additional_cash_adjustment_usdt':GAP,
                  'entry_btc_label_sizes':ENTRY_SIZES,'entry_notional_range_usdt':[lo_entry,hi_entry],
                  'four_leg_turnover_range_if_closeout_is_pure_trade_pnl_usdt':turnover_range,
                  'implied_flat_fee_pct_if_all_four_share_a_rate':fee_bounds_pct,
                  'commission_at_source_rate_floor_from_entry_notional_only':lo_entry*D('.0007'),
                  'four_leg_fee_at_source_rate_floor':reported_fee_floor,
                  'gross_remainder_mod_exact_binance_price_qty_grid_usdt':GROSS%D('.0001')},
        'funding_sensitivity_under_full_sizes_and_marker_days':funding_by_shift,
        'r46_normalized_first_split_gross_usdt':first_r46_split_gross,
        'scope':'Model holds both printed sizes continuously from some time on each buy marker day until some time on its corresponding close marker day. It enumerates possible contiguous assessments and bounds each mark with adjacent official 1m mark-price ranges. Published marker prices, real fees, balance/PnL component definitions and fill ledger remain uncertain.'}
(HERE/'account5211.json').write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
print('ledger',report['ledger'])
print('nominal full-size funding bounds',nominal_funding['min_usdt'],nominal_funding['max_usdt'])
for v in funding_by_shift: print('shift',v['shift_days_both_cohorts'],v['min_usdt'],v['max_usdt'],v['observed_residual_inside'])
