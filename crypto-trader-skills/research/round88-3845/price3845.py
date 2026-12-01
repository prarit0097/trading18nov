import csv
import hashlib
import io
import json
import re
from datetime import UTC,datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
BASE='https://data.binance.vision/data/futures/um/monthly'


def utc(ms): return datetime.fromtimestamp(ms/1000,UTC).isoformat(timespec='milliseconds')


def sha(file): return hashlib.file_digest(file.open('rb'),'sha256').hexdigest()


receipts={}

def read_archive(prefix,name,url):
    path=HERE/(prefix+name)
    checksum=(HERE/(path.name+'.CHECKSUM')).read_text().split()[0]
    assert checksum==sha(path)
    receipts[path.name]={'url':url,'sha256':checksum}
    with ZipFile(path) as z:
        with z.open(z.namelist()[0]) as f:
            return [x for x in csv.reader(io.TextIOWrapper(f)) if x[0].isdigit()]


market={}
for kind in ('klines','markPriceKlines'):
    n='BTCUSDT-1m-2024-01.zip'
    rows=read_archive(kind+'-',n,f'{BASE}/{kind}/BTCUSDT/1m/{n}')
    assert len(rows)==44640 and all(int(b[0])-int(a[0])==60000 for a,b in zip(rows,rows[1:]))
    market[kind]={int(r[0]):tuple(map(D,r[1:6])) for r in rows}
universe=market['klines']
terminal=tuple(map(D,('42294.9','42295.4','42278.6','42278.7')))
candidates=[k for k,row in universe.items() if row[:4]==terminal]
assert len(candidates)==1
cut=candidates[0]
print('source terminal',utc(cut),universe[cut])
start=cut+60000-7*86400000
print('calendar start',utc(start),universe[start])
price_open_expected=D('45045.799')
margin=D('4504.5799')
fee=D('4.5045799')
assert price_open_expected==10*margin and fee==price_open_expected*D('.0001')
for minute in range(start,start+20*60000,60000):
    print(utc(minute),universe[minute][:4],market['markPriceKlines'][minute][:4])
print('end marks: ',market['markPriceKlines'][cut][:4])
mark_end=price_open_expected-D('2841.599')
cand=[k for k,row in market['markPriceKlines'].items() if abs(k-cut)<10800000 and row[2]<=mark_end<=row[1]]
print('position_implied_mark',mark_end,'recent minutes',[(utc(k),market['markPriceKlines'][k][:4]) for k in cand[-6:]])

n='BTCUSDT-fundingRate-2024-01.zip'
rates={int(r[0]):D(r[2]) for r in read_archive('',n,f'{BASE}/fundingRate/BTCUSDT/{n}')}
api_file=HERE/'funding-public.json'
public_rows={r['fundingTime']:D(r['fundingRate']) for r in json.loads(api_file.read_text())}
assert all(rates[k]==rate for k,rate in public_rows.items())
base=D('2926.7692466860026')-(D('2841.599')-fee)
print('publisher residual ',base)
settlements=[]
lo=hi=causal=D(0)
for ms,rate in rates.items():
    if not start<=ms<cut+60000: continue
    assert ms in public_rows
    direct=ms//60000*60000
    p0,p1=market['markPriceKlines'][direct-60000],market['markPriceKlines'][direct]
    band=sorted((min(p0[2],p1[2])*rate,max(p0[1],p1[1])*rate))
    candidate=p0[3]*rate
    causal+=candidate
    lo+=band[0];hi+=band[1]
    settlements.append({'time':utc(ms),'short_signed_rate':str(rate),'short_funding_range':list(map(str,band)),
                        'prior_minute_close_credit':str(candidate)})
print('settlements',len(settlements),'credit bounds',lo,hi,'prior_close',causal,'match',lo <= base <= hi)
assert len(settlements)==21
first=rates[start]
first_low,first_high=map(D,settlements[0]['short_funding_range'])
assert first==D('.0001') and settlements[0]['time']==utc(start)
lower_without_open,upper_without_open=lo-first_low,hi-first_high
causal_without_open=causal-D(settlements[0]['prior_minute_close_credit'])
assert lower_without_open<=base<=upper_without_open
assert abs(causal_without_open-base)<D('.004')
assert universe[start][3]-price_open_expected==D('.001')
assert universe[cut][4].quantize(D('.01'))==D('98.05')
assert not market['markPriceKlines'][cut][2]<=mark_end<=market['markPriceKlines'][cut][1]
assert len([x for x in universe if start<=x<cut+60000])==10080
result={'reference_market':'Binance USD-M BTCUSDT','input_receipts':receipts,
        'public_funding_api_sha256':sha(api_file),'public_funding_api_attested_row_count':len(public_rows),
        'native_publisher_chart':{'start_wall_time':'2024-01-09 00:00:00','last_wall_time':'2024-01-15 23:59:00',
            'inferred_wall_time_offset':'+08:00','first_minute_utc':utc(start),'last_minute_utc':utc(cut),'exclusive_end_utc':utc(cut+60000),
            'first_bar':list(universe[start]),'last_bar':list(universe[cut]),'initial_capital_usdt':'50000',
            'open_trades':1,'direction':'short','closed_trades':0,'closeout_profit_usdt':'0',
            'open_position_pnl_usdt':'2841.599','current_margin_usdt':margin,'commission_usdt':fee,
            'estimated_returns_usdt':'2926.7692466860026','publisher_reported_marked_max_drawdown_pct':'7.709'},
        'position_reconciliation':{'source_default_base_qty':1,'notional_implied_by_reported_margin_at_10x':price_open_expected,
            'first_bar_close_minus_implied_sim_entry':D('.001'),'entry_fee_model_frac':'0.0001',
            'implied_mark_calc_1_BTC_short_usdt':mark_end,'official_terminal_mark_range_usdt':list(market['markPriceKlines'][cut][1:3][::-1]),
            'limitation':'The displayed open position P&L does not use the uniquely anchored terminal minute mark under this ledger model. The simulated mark underlying that row is not published.'},
        'funding_reconciliation':{'screenshot_estimated_return_minus_open_pnl_plus_commission':base,
            'open_timestamp_event_excluded':utc(start),'including_opening_boundary_bounds':[lo,hi],
            'post_open_funding_event_count':len(settlements)-1,'post_open_event_bounds_usdt':[lower_without_open,upper_without_open],
            'post_open_previous_mark_minute_estimate_usdt':causal_without_open,
            'post_open_estimate_minus_printed_residual':causal_without_open-base,
            'events':settlements,
            'limitation':'The public rate API and archived rate file agree. For absent rate-specific marks the calculation bounds the exchange mark by preceding and associated one-minute candles. This demonstrates compatibility with ordinary short funding, not exact native receipt.'}}
(HERE/'price3845.json').write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
print('first/last settlements',settlements[0],settlements[-1])
print('exclude open boundary',lower_without_open,upper_without_open,causal_without_open)
