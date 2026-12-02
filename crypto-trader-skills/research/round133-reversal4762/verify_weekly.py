from argparse import ArgumentParser
from bisect import bisect_right
from csv import DictReader
from datetime import datetime,UTC
from decimal import Decimal as D, ROUND_DOWN
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
import gzip
import json
from math import gcd
import re
from zipfile import ZipFile

ap=ArgumentParser()
ap.add_argument('scratch132',type=Path)
ap.add_argument('pinned_source',type=Path)
ap.add_argument('default_proof',type=Path)
args=ap.parse_args()
root=Path(__file__).resolve().parent
def verify(body,digest):
    assert sha256(body).hexdigest()==digest
    return body
raw=verify(args.pinned_source.read_bytes(),'fc2225faba6f0edda82124c2553d88f1fb0521e9c49f5232c5524b35f19938b3')
default_proof=json.loads(args.default_proof.read_bytes())
assert default_proof['source_sha256']==sha256(raw).hexdigest()
settings={**default_proof['publisher_settings']['args']}
for name in ('OpType','OpMode','ReverseMode'):
    settings[name]=int(re.search(rf'^\|{name}\|(\d+)\|',raw.decode(),re.M)[1])
assert all(settings[k]==v for k,v in {'Symbol':'this_week','MarginLevel':10,'OpAmount':1,'OpMode':0,
                           'SlidePrice':.1,'StopProfit':.2,'StopLoss':.1,'Interval':1}.items())
source=re.search(r'\x60{3} javascript[^\n]*\n(.*?)\x60{3}',raw.decode().replace('\r\n','\n'),re.S)[1]
assert sha256(source.encode()).hexdigest()==default_proof['program_sha256']
assert 'exchange.GetName().indexOf("Futures")' in source
assert 'eName == "Futures_CTP"' in source and 'SetPrecision' not in source
assert 'Math.min(tradeAmount - dealAmount, account.Stocks * MarginLevel, 4)' in source
assert 'ticker.Last < reversePrice' in source
assert 'coverPrice = _N(holdPrice * (1 + StopProfit), 4)' in source
assert 'if (!coverId) {\n        StripOrders(exchange);\n        throw' in source
assert 'if (orders.length == 0)' in source
manifest=json.loads((args.scratch132/'market-receipts.json').read_bytes())
quotes_file='BTC-USD-260703.csv.gz'
trades_file='BTC-USD-futureschain-trades-2026-07-01.zip'
for name in [quotes_file,trades_file]:
    verify((args.scratch132/name).read_bytes(),manifest[name]['sha256'])
cut=int(datetime(2026,7,1,0,0,1,tzinfo=UTC).timestamp()*1_000_000)
def wall(us):
    return datetime.fromtimestamp(us/1_000_000,UTC).isoformat(timespec='microseconds')
with gzip.open(args.scratch132/quotes_file,'rt',encoding='ascii') as stream:
    quotes=list(DictReader(stream))
assert all(r['symbol']=='BTC-USD-260703' and int(r['timestamp'])<=int(r['local_timestamp']) for r in quotes)
clocks=[int(r['local_timestamp']) for r in quotes]
assert clocks==sorted(clocks)
def data(cut):
    i=bisect_right(clocks,cut)-1
    assert i>=0
    return quotes[i]
tick=D('.1')
grid_gcd=0
for row in quotes:
    for col in ('bid_price','ask_price'):
        price=D(row[col])
        assert price%tick==0
        grid_gcd=gcd(grid_gcd,int(price/tick))
assert grid_gcd==1
with ZipFile(args.scratch132/trades_file) as z,z.open(z.namelist()[0]) as stream:
    trades=sorted((t for t in DictReader(TextIOWrapper(stream,encoding='ascii')) if t['instrument_name']=='BTC-USD-260703'),
                 key=lambda t:(int(t['created_time']),int(t['trade_id'])))
assert all(D(t['price'])%tick==0 for t in trades)
last=max((r for r in trades if int(r['created_time'])*1000<=cut),key=lambda r:(int(r['created_time']),int(r['trade_id'])))
first=data(cut)
limit=(D(first['ask_price'])+D(str(settings['SlidePrice']))).quantize(D('.0001'),ROUND_DOWN)
qty=min(D(str(settings['OpAmount'])),D(1)*D(str(settings['MarginLevel'])),D(4))
assert qty==1 and limit%tick==0
candidates=[]
for delay in (0,25,100,250):
    observed=data(cut+delay*1000)
    price=D(observed['ask_price'])
    amt=D(observed['ask_amount'])
    target=(price*(1+D(str(settings['StopProfit']))/100)).quantize(D('.0001'),ROUND_DOWN)
    reverse=(price*(1-D(str(settings['StopLoss']))/100)).quantize(D('.0001'),ROUND_DOWN)
    candidates.append({
        'delay_ms':delay,'quote':observed,'limit_marketable_at_observed_price':price<=limit,
        'displayed_size_covers_one_contract':amt>=qty,'maximum_order_price':str(limit),
        'conditional_entry_at_displayed_price':str(price),'source_target_from_displayed_price':str(target),
        'source_stop_from_displayed_price':str(reverse),'target_on_venue_tick':target%tick==0})
assert all(not r['target_on_venue_tick'] for r in candidates if r['limit_marketable_at_observed_price'] and r['displayed_size_covers_one_contract'])
assert candidates[0]['limit_marketable_at_observed_price'] and candidates[0]['displayed_size_covers_one_contract']

# The source rounds down to four decimal places. On a one-decimal entry grid this
# does not change the exact result of the authored 0.2% profit multiplicand.
targets=[(D(i)/10*D('1.002')).quantize(D('.0001'),ROUND_DOWN) for i in range(1,1001)]
assert [i+1 for i,t in enumerate(targets) if t%tick==0]==[500,1000]
native_prints=[r for r in trades if cut<=int(r['created_time'])*1000<cut+12_000_000]
report={
  'strategy_id':4762,'results':[],
  'coverage':[[4762,'Pending · weekly OKX config and price-grid boundary checked',
     'The latest published source accepts the OKX weekly inverse contract. Its first default long limit crosses the causal one-contract book, but the subsequent four-decimal profit price is off the observed 0.1 USD tick in every modeled full-size opportunity at the tested first decision. The dated connector price conversion and venue order lifecycle remain unverified.']],
  'pinned_strategy':{'url':'https://www.fmz.com/strategy/3648','sha256':sha256(raw).hexdigest(),
                     'code_sha256':sha256(source.encode()).hexdigest(),'defaults':settings},
  'venue_config':{'adapter':'Futures_OKCoin','pair':'BTC_USD','contract':'BTC-USD-260703','selector':'this_week',
                  'hypothetical_free_collateral_btc':1,'contract_face_usd':100,'quote_tick_check_usd':'.1',
                  'entry_quantity_contracts':str(qty),'base_fee_currency':'BTC'},
  'prior_sources':{name:manifest[name] for name in (quotes_file,trades_file)},
  'book_and_print_source':{'historic_quote_rows':len(quotes),'historic_weekly_trade_rows_from_july_1_zip':len(trades),
                           'fixed_start_utc':wall(cut),'first_quote':first,
                           'last_exchange_trade_asof':last,'following_12_second_prints':native_prints},
  'conditional_arrival_observations':candidates,
  'analyzed_guard':'Four-decimal target computed with the default 0.2% take profit. On 0.1 USD entry ticks the long target lies on the same tick only if the entry is a multiple of 50 USD. Adapter rounding could change this.',
  'finite_precision_consequence':'The source retries cover placement up to ten times. With no cover ID, it cancels resting orders and throws. Its exit hook also only cancels orders. The source cannot infer a flat position from this failure.',
  'scope':'Feasibility only at the first complete whole second of the previously selected July 1 window. Quotes use provider receipt times, signed trade prints use exchange time and no collector receive time is asserted. No order posted, queue placement, admission, expiry, funding, or fee booked. The amount column is quoted in contracts by the documented OKX adapter while the original cap consumes BTC available collateral, so the check uses 1 BTC explicitly without changing source arithmetic.',
  'references':{
    'fmz_okx_adapter':'https://www.fmz.com/syntax-guide/exchanges/cex/okx',
    'fmz_coin_balance_field':'https://www.fmz.com/syntax-guide/struct/account',
    'issuer_inverse_specs':'https://www.okx.com/en-us/help/expiry-futures',
    'issuer_price_limits':'https://www.okx.com/en-gb/help/iii-price-limit-rules',
    'issuer_inverse_fees':'https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee'
  }
}
payload=(json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode()
(root/'round133-4762-weekly-okx-precision-boundary.json').write_bytes(payload)
print(sha256(payload).hexdigest(), wall(cut), [(i['delay_ms'],i['conditional_entry_at_displayed_price'],i['source_target_from_displayed_price']) for i in candidates])

