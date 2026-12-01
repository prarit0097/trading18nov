"""Verify the dated Bybit guide pairs and reconstruct their historical payoff bounds."""
import csv
import gzip
import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

from bs4 import BeautifulSoup

root=Path(__file__).parent
root_url='https://www.bybit.com/en/help-center/article/'
archive='https://web.archive.org/web/'
spot='https://public.bybit.com/spot/BTCUSDT/'
def sha(file):
    return hashlib.sha256((root/file).read_bytes()).hexdigest()
def read(file):
    return json.loads((root/file).read_bytes())
def doc(file):
    return BeautifulSoup((root/file).read_bytes(),'html.parser')
def at(date):
    return int(datetime.fromisoformat(date.replace('Z','+00:00')).timestamp()*1000)
def stamp(ms):
    return datetime.fromtimestamp(int(ms)/1000,timezone.utc).isoformat().replace('+00:00','Z')
def write(file,data):
    (root/file).write_text(json.dumps(data,indent=2,ensure_ascii=False,default=str)+'\n',encoding='utf-8',newline='\n')

def market(file,start,end):
    with gzip.open(root/file,'rt',newline='') as f:
        data=list(csv.DictReader(f))
    begin=at(start); stop=at(end)
    selected=[(int(x['timestamp']),D(x['price']),D(x['volume'])) for x in data if begin<=int(x['timestamp'])<stop]
    assert selected==sorted(selected,key=lambda x:x[0]) and selected
    assert all(p>0 and q>0 for _,p,q in selected)
    assert any(int(x['timestamp'])<begin for x in data) and any(int(x['timestamp'])>=stop for x in data)
    prices=[x[1] for x in selected]
    market_volume=sum(x[2] for x in selected)
    return {'window_utc':[start,end],'trade_count':len(selected),'low':min(prices),'high':max(prices),
          'arithmetic_print_average':sum(prices)/len(prices),
          'volume_weighted_print_average':sum(p*q for _,p,q in selected)/market_volume,
          'volume_btc':market_volume,'first_print_utc':stamp(selected[0][0]),'last_print_utc':stamp(selected[-1][0]),
          'sha256':sha(file)}

start='2023-12-15T07:30:00Z'; end='2023-12-15T08:00:00Z'
settled=market('spot-BTC-20231215.csv.gz',start,end)
assert settled['trade_count']==1942 and settled['low']==D('42616.15') and settled['high']==D('42702.99')
assert at(settled['first_print_utc'])-at(start)<4000
assert at(end)-at(settled['last_print_utc'])<4000
check=read('historical-settlement-kline.json')
assert check['retCode']==0 and check['result']['symbol']=='BTCUSDT' and check['result']['category']=='spot'
bars=check['result']['list']
assert sorted(int(x[0]) for x in bars)==list(range(at(start),at(end),60_000))
assert min(D(x[3]) for x in bars)==settled['low'] and max(D(x[2]) for x in bars)==settled['high']
assert sum(D(x[5]) for x in bars)==settled['volume_btc']
order_market=market('spot-BTC-20231211.csv.gz','2023-12-11T09:52:00Z','2023-12-11T09:53:00Z')
assert order_market['low']<=D('42298.8')<=order_market['high']

guide=doc('english-20250313.html')
links={i['src'] for i in guide.find_all('img') if i.get('src')}
locale_links={i['src'] for i in doc('chinese-20250314.html').find_all('img') if i.get('src')}
images=read('illustration-probes.json')
def guide_image(ref):
    x=images[ref]
    english_url=next(u for u in links if u.endswith('refid='+ref))
    assert x['url'] in links|locale_links and x['sha256']==sha(x['filename'])
    return {'url':x['url'],'same_media_ref_in_english_guide':english_url,'sha256':x['sha256']}
illustrations={
    'buy_low_confirm':guide_image('0EM5g00000666ts'),
    'buy_low_success':guide_image('0EM5g00000666tx'),
    'sell_high_order_details':guide_image('0EM5g00000666Lc'),
}
old_terms=' '.join(doc('intro-20240803.html').stripped_strings).lower()
assert 'average of the bybit spot market price in the 30 minutes prior to settlement time' in old_terms
assert '8am utc' in old_terms and '365' in old_terms

def payout(amount,target,apr,direction):
    amount=D(amount); target=D(target); apr=D(apr)
    # One displayed increment on each side covers flooring, rounding or ceiling to two decimals.
    assert direction in ('BuyLow','SellHigh')
    assert settled['low']>target
    annualized=lambda x:1+x*D(3)/D(36500)
    multiplier=target if direction=='SellHigh' else D(1)
    nominal=amount*multiplier*annualized(apr)
    rounding=[amount*multiplier*annualized(apr+s*D('.01')) for s in (-1,1)]
    hold_band=[amount*s for s in (settled['low'],settled['high'])] if direction=='SellHigh' else [amount,amount]
    assert rounding[0]>hold_band[1]
    return {'direction':direction,'term_days':3,'target_usdt_per_btc':target,'public_displayed_apr_percent':apr,
      'amount':amount,'initial_asset':'BTC' if direction=='SellHigh' else 'USDT',
      'resolved_payout_coin':'USDT','formula_payout_usdt_at_displayed_rate':nominal,
      'formula_payout_usdt_with_apr_display_precision_sensitivity':rounding,
      'original_asset_holding_usdt_range':hold_band,
      'formula_edge_vs_holding_usdt_range':[rounding[0]-hold_band[1],rounding[1]-hold_band[0]],
      'credited_amount_observed':None}

buy=payout('15','40500','34.38','BuyLow')
buy.update(order_displayed_utc='2023-12-11T09:52:00Z',maturity_displayed_to_minute_utc='2023-12-15T07:59:00Z',
    auto_reinvest_displayed=True,success_state_displayed=True,
    pre_confirmation_apr_percent=D('33.93'),pre_confirmation_spot_display_usdt=D('42298.8'))
sell=payout('0.00015000','42500','89.19','SellHigh')
sell.update(order_displayed_utc='2023-12-11T08:41:00Z',maturity_displayed_to_minute_utc='2023-12-15T07:59:00Z',
    auto_reinvest_displayed=False,initial_estimated_proceeds_btc=D('0.00015109'),
    display_note='Estimate was shown in active BTC order details and is separate from eventual USDT formula payout.')

before=read('products-before-0800.json')
quotes=read('quotes-expiring-before.json')
after=read('public-after-0800.json')
cut=at('2026-12-01T08:00:00Z')
latest=[]
for coin,product in zip(('BTC','ETH'),('164344','164345'),strict=True):
    p=next(x for x in before[coin]['result']['list'] if x['productId']==product)
    assert p['baseCoin']==coin and p['status']=='SoldOut' and p['duration']=='8h'
    assert int(p['subscribeEndAt'])<before[coin]['time']<cut and int(p['settlementTime'])==cut-1000
    assert quotes[product]['retCode']==after['quote-'+product]['response']['retCode']==180008
    assert quotes[product]['time']<cut<=after['quote-'+product]['response']['time']
    archived_product=after['product-'+coin]['response']
    end_data=next((x for x in archived_product['result']['list'] if x['productId']==product),None)
    cand=after['spot-'+coin]['response']['result']['list']
    assert sorted(int(r[0]) for r in cand)==list(range(cut-1800000,cut,60_000))
    latest.append({'product_id':product,'asset_pair':coin+'/USDT','subscription_end_utc':stamp(p['subscribeEndAt']),
        'reported_end_utc':stamp(p['settlementTime']),'product_status_before':p['status'],
        'product_status_after':end_data['status'] if end_data else None,
        'quotes_before_error':quotes[product]['retCode'],'quotes_after_error':after['quote-'+product]['response']['retCode'],
        'spot_min_max_control':[min(D(r[3]) for r in cand),max(D(r[2]) for r in cand)],
        'notice':'Public spot price range cannot bind a target or APR for this product.'})

name='nonpine-round66-bybit-dual-asset-6162-6163'
report={
  'classification':'Historical public illustration terms plus independently checked settlement price bounds',
  'coverage':[
     [6162,'Pending · dated BTC Buy Low illustration and payout branch verified',
      'Bybit published a Dec 11 2023 success screen for 15 USDT, three days and 34.38% displayed APR, tied to the $40,500 target. Dated venue market data bounds the historical USDT payout model. The credited amount, exact confirmed APR precision and environment are unpublished.'],
     [6163,'Pending · dated BTC Sell High illustration and payout branch verified',
      'Bybit published Dec 11 2023 active order details for 0.00015000 BTC, three days, $42,500 target and 89.19% displayed APR. Dated venue market data bounds conversion to USDT. The credited amount, exact confirmed APR precision and environment are unpublished.']],
  'results':[],
  'historical_models':{'buy_low':buy,'sell_high':sell},
  'model_scope':{
     'instrument':'Bybit BTC/USDT Dual Asset, first illustrated term only',
     'market_condition':'All observed Bybit spot prints and all official 1-minute high/low bars were above both targets during the documented averaging window.',
     'market_reference':'The min and max agree between the Bybit print archive and 30 Bybit 1-minute candles, and total traded BTC agrees. Exact exchange sampling weights are unpublished. Arithmetic and volume-weighted averages are evidence checks rather than a purported booked settlement price.',
     'payoff_assumption':'Displayed APR ± 0.01 percentage point, three contractual yield days and documented simple interest. Cashflow intervals do not include unobserved payout rounding, fees or account credits.',
     'authorship_gap':'Historical screenshots show success or active order details and independently corroborate the Buy Low confirmation market price. They do not identify a production environment or show a completed credit. UUID and incidental account details are omitted.',
     'no_continuation':'Buy Low auto-reinvestment was displayed for 08:05 UTC. The historical model stops at the first maturity.',
     'eth_gap':'No dated historical ETH completed order was recovered. Current expired BTC and ETH products did not return strike or rate.',
  },
  'data_sources':{
     'dated_guide':{'url':archive+'20250313010853id_/'+root_url+'How-to-Get-Started-With-Dual-Asset','sha256':sha('english-20250313.html')},
     'localization_crosscheck':{'url':archive+'20250314065628id_/https://www.bybit.com/zh-MY/help-center/article/How-to-Get-Started-With-Dual-Asset','sha256':sha('chinese-20250314.html')},
     'images':illustrations,
     'rulebook_2024':{'url':archive+'20240803130006id_/'+root_url+'Introduction-to-Dual-Asset','sha256':sha('intro-20240803.html')},
     'old_prints':{'url':spot+'BTCUSDT_2023-12-15.csv.gz',**settled},
     'same_minute_order_market':{'url':spot+'BTCUSDT_2023-12-11.csv.gz',**order_market},
     'same_window_spot_klines':{'endpoint':'https://api.bybit.com/v5/market/kline','params':{'category':'spot','symbol':'BTCUSDT','interval':'1','start':at(start),'end':at(end)-1,'limit':30},'sha256':sha('historical-settlement-kline.json')},
  },
  'matured_public_endpoint_control':{'observations':latest,'raw_capture_sha256':{n:sha(n) for n in ['products-before-0800.json','quotes-expiring-before.json','public-after-0800.json']}},
}
write(name+'.json',report)
print(name+'.json',sha(name+'.json'))
print('The Bybit spot trade range and 30 min kline bounds agree.',settled['trade_count'],settled['low'],settled['high'])
for r in (buy,sell):
    print(r['direction'],r['formula_payout_usdt_at_displayed_rate'],r['formula_edge_vs_holding_usdt_range'])
