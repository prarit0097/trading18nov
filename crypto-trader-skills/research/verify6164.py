"""Verify dated Double-Win illustration inputs and instrument-index payout bounds."""
from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
import hashlib,json

from bs4 import BeautifulSoup

p=Path(__file__).parent
guide='guide-20260809221000.html'
image_ref='455500135fe098521421760d07e1e939'
def sha(f): return hashlib.sha256((p/f).read_bytes()).hexdigest()
def load(f): return json.loads((p/f).read_bytes())
def write(f,v):
    (p/f).write_text(json.dumps(v,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8',newline='\n')
def at(s): return int(datetime.fromisoformat(s).timestamp()*1000)
def iso(ms): return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat().replace('+00:00','Z')

source=load('public-index-and-option-data.json')
assert source['products-BTC']['response']['retCode']==source['products-ETH']['response']['retCode']==0
images=load('illustration-probes.json')
img=images[image_ref]
assert img['sha256']==sha(img['filename'])
node=BeautifulSoup((p/guide).read_bytes(),'html.parser')
assert any(x.get('src','').endswith(image_ref+'.png') for x in node.find_all('img'))
settle='2026-07-10T08:00:00+00:00'
finish=at(settle)
minute=60_000
candidates={}
for category,symbol in [('linear','BTCUSDT'),('inverse','BTCUSD')]:
    z=source['index-2026-07-10-'+category]
    result=z['response']['result']
    bars=sorted(result['list'])
    assert result['category']==category and result['symbol']==symbol
    assert [int(x[0]) for x in bars]==list(range(finish-30*minute,finish,minute))
    min_price=[D(r[3]) for r in bars]
    max_price=[D(r[2]) for r in bars]
    for i,r in enumerate(bars):
        assert min_price[i]<=D(r[1])<=max_price[i] and min_price[i]<=D(r[4])<=max_price[i]
    candidates[symbol]={'url':z['url'],'bars':len(bars),'global_low':min(min_price),'global_high':max(max_price),
        'second_mean_lower_bound':sum(min_price)/30,'second_mean_upper_bound':sum(max_price)/30}
joint=[min(x['second_mean_lower_bound'] for x in candidates.values()),
       max(x['second_mean_upper_bound'] for x in candidates.values())]
linear=[candidates['BTCUSDT']['second_mean_lower_bound'],candidates['BTCUSDT']['second_mean_upper_bound']]
option=[]
for strike in (62000,63000,64000):
    z=source['options-july10-USDT-'+str(strike)]
    r=z['response']['result']['list']
    assert len(r)==1 and int(r[0]['deliveryTime'])==finish
    assert r[0]['symbol']==f'BTC-10JUL26-{strike}-C-USDT'
    option.append({'url':z['url'],'contract':r[0]['symbol'],'delivery_price':D(r[0]['deliveryPrice'])})
assert len({r['delivery_price'] for r in option})==1
anchor=option[0]['delivery_price']
assert linear[0]<=anchor<=linear[1] and anchor>candidates['BTCUSD']['second_mean_upper_bound']

entry=load('input-order-index-controls.json')
orderdata=[
    ('A','500','62878.24','62678.24','63078.24','9.54','2026-07-09T10:27:01Z'),
    ('B','100','63052.85','62552.85','63552.85','24.57','2026-07-09T07:56:10Z'),
    ('C','100','63052.85','62552.85','63552.85','24.57','2026-07-09T07:56:06Z'),
    ('D','100','63111.51','62611.51','63611.51','24.56','2026-07-09T07:47:15Z'),
]
def reconstruct(row):
    label,stake,entry_px,lower,upper,leverage,submitted=row
    stake,entry_px,lower,upper,leverage=map(D,(stake,entry_px,lower,upper,leverage))
    assert lower<entry_px<upper and upper-entry_px==entry_px-lower
    assert at(submitted)<finish and joint[0]>upper
    candidates_at_entry={}
    for category in ('linear','inverse'):
        k=('B' if label=='C' else label)+':'+category
        bars=entry[k]['result']['list']
        entry_minute=at(submitted)//minute*minute
        assert sorted(int(x[0]) for x in bars)==[entry_minute-minute,entry_minute,entry_minute+minute]
        b=[min(D(x[3]) for x in bars),max(D(x[2]) for x in bars)]
        candidates_at_entry[category]={'price_range':b,'displayed_entry_within':b[0]<=entry_px<=b[1]}
    assert candidates_at_entry['linear']['displayed_entry_within']
    model=lambda px,lev: stake*lev*(px-upper)/entry_px
    profit=model(anchor,leverage)
    wiggle=D('.01')
    bracket=[model(joint[0],leverage-wiggle),model(joint[1],leverage+wiggle)]
    assert bracket[0]<=profit<=bracket[1] and bracket[0]>0
    return {'label':label,'displayed_status':'Active','displayed_created_utc':submitted,'maturity_utc':iso(finish),
        'stake_usdt':stake,'entry_index_displayed':entry_px,'lower':lower,'upper':upper,'leverage_displayed':leverage,
        'entry_index_crosscheck':candidates_at_entry,'modeled_branch':'upper break',
        'modeled_profit_usdt_at_anchor':profit,'modeled_payout_usdt_at_anchor':stake+profit,
        'modeled_profit_bounds':bracket,'credited_payout_observed':None}
items=[reconstruct(r) for r in orderdata]
assert sum(r['stake_usdt'] for r in items)==800
assert items[0]['entry_index_crosscheck']['linear']['displayed_entry_within']
assert not items[0]['entry_index_crosscheck']['inverse']['displayed_entry_within']
profit=sum(r['modeled_profit_usdt_at_anchor'] for r in items)
bounds=[sum(r['modeled_profit_bounds'][i] for r in items) for i in range(2)]
guide_url='https://web.archive.org/web/20260809221000id_/https://www.bybit.com/zh-MY/help-center/article/How-to-Get-Started-With-Double-Win'
rules='https://www.bybit.com/en/help-center/article/FAQ-Double-Win'
options='https://www.bybit.com/en/help-center/article/Introduction-to-Bybit-Options'
name='nonpine-round66-bybit-double-win-6164'
report={
    'id':6164,'classification':'Dated BTC Double-Win publisher illustration with exact terms and robust modeled close',
    'primary_scope':'Four dated BTC spend legs with one shared July 10, 2026 maturity. No early redemption is modeled.',
    'source_scope':{
       'guide_archive':{'url':guide_url,'sha256':sha(guide)},
       'order_history_image':{'url':img['url'],'sha256':img['sha256']},
       'sample_origin':'Terms are transcribed from Bybit’s public active-order illustration. No environment indicator or completed order receipt is available for these four rows. Account-related fields are excluded.',
       'independently_corroborated_entry':'All displayed order entry prices fall inside the respective Bybit BTCUSDT three-minute ranges. Order A entry 62,878.24 is outside the matching inverse range. This supports the USDT index interpretation but does not authenticate the illustration account.',
       'rules':rules,
       'source_declares_separate_product_fees':False},
    'market_evidence':{
       'index_window_utc':[iso(finish-30*minute),iso(finish)],
       'data_sha256':sha('public-index-and-option-data.json'),'entry_index_controls_sha256':sha('input-order-index-controls.json'),
       'indexes':candidates,'joint_second_average_interval':joint,
       'interval_proof':'Each of the 30 minutes contributes 60 observations to the documented every-second settlement arithmetic mean. Summed minute lows / 30 and summed minute highs / 30 bound a second-weighted average from that feed.',
       'same_time_options_delivery_witness':{'product':'Bybit BTC options with USDT settlement','records':option,'public_option_price':anchor,
           'rules':options,'scope':'Independently settled option price sits inside linear index bounds and outside inverse bounds. It is the model anchor only. The Double-Win order reference is unpublished.'}},
    'modeled_order_outcomes':items,
    'portfolio':{'stake_usdt':800,'expanded_rounding_and_index_sensitivity_usdt':bounds,
       'average_index_option_anchor_usdt':anchor,'modeled_profit_at_anchor_usdt':profit,'modeled_total_payout_at_anchor_usdt':D(800)+profit,
       'separate_product_fees_usdt':0,
       'historical_credited_payout_usdt':None,
       'trade_count_rule':'One maturity cohort of four positively related legs. No independent win-rate estimate.',
       'drawdown':'The terminal cashflow of the modeled cohort is positive. No pre-expiry position value or early redemption series was available.'},
    'public_current_api_control':{
       c:{'url':source['products-'+c]['url'],
          'returned_offers':len(source['products-'+c]['response']['result']['list']),
          'field_limit':'Product metadata covers expiry and some range buffers. It does not return prior individual locked leverage, settlement reference or credited proceeds.'} for c in ('BTC','ETH')},
    'excluded_controls':[
       'October 2023 BTC example in an older guide was linked to a visible testnet asset route.',
       'December 2023 active BTC example was illustrated as a possible early redemption, with no completed receipt.',
       'September 2024 BTC example remains a confirmation-stage forecast and lacks a successful linked fill.',
       'The Double-Win authenticated order-document sample is explicitly testnet and has blank settlement price and P&L.',
       'ETH is a public supported asset. No equivalently complete dated ETH term set was recovered.'
    ]
}
write(name+'.json',report)
result={'id':6164,'group':'Bybit Double-Win dated BTC illustration / hold-to-expiry model',
   'period':'2026-07-09 orders to 2026-07-10 08:00 UTC','market':'Bybit BTC Double-Win',
   'quote_currency':'USDT','exit':'Documented terminal payoff under observed index bounds and no early redemption',
   'interval':'30-minute maturity benchmark, one cohort containing four tickets',
   'trades':1,'unsettled':0,'gross_wins':1,'fee_wins':1,'net_wins':1,
   'gross':float(profit),'fees':0,'after_fees':float(profit),'net':float(profit),'execution':0,'funding':0,
   'gross_dd':0,'fee_dd':0,'net_dd':0,'net_dd_pct':0,
   'realized_gross':float(profit),'realized_after_fees':float(profit),'realized_net':float(profit)}

text='Four dated BTC illustrations from Bybit show one shared maturity. The upper branch applies throughout the observed derivatives index interval. Options delivery anchors the modeled payout. A credited receipt and historical pre-expiry position valuation remain unavailable.'
write(name+'-workbook.json',{'coverage':[[6164,'Tested · dated BTC Double-Win illustrated terminal payout model',text]],
   'results':[result],'source_report':{'path':name+'.json','sha256':sha(name+'.json')}})
print(name+'.json',sha(name+'.json'))
print(name+'-workbook.json',sha(name+'-workbook.json'))
print('Joint index bounds',joint,'anchor',anchor,'profit',profit,'sensitivity',bounds)
