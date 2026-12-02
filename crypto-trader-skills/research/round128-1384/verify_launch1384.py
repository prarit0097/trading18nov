from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime
from decimal import Decimal as D, ROUND_DOWN
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote
from urllib.request import urlopen
from zipfile import ZipFile

scratch, catalog, previous = map(Path,sys.argv[1:])
prior=json.loads(previous.read_bytes())
source=next(r['source'] for r in prior['disposition'] if r['id']==1384)
ref,name=unquote(source.split('/blob/',1)[1]).split('/',1)
with ZipFile(catalog) as z:
    raw=z.read(f'strategies-{ref}/{name}')
assert sha256(raw).hexdigest()=='b53c9680909c6640b0af00566160eec148e90d8a25b285b33d0b8ea506bbcf13'
body=re.search(r"``` python\n(.*?)\n```",raw.decode().replace('\r\n','\n'),re.S)[1]
compiled=compile(body,'pinned FMZ #1384','exec')
plan=scratch/'launch-archive-plan.json'
def timestamp(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat()
def download(receipt):
    name=scratch/receipt['file']
    if not name.is_file():
        with urlopen(receipt['archive'],timeout=22) as stream:
            payload=stream.read(200_001)
        assert len(payload)==receipt['bytes'] and sha256(payload).hexdigest()==receipt['sha256']
        name.write_bytes(payload)
    assert sha256(name.read_bytes()).hexdigest()==receipt['sha256']
    with ZipFile(name) as z,z.open(z.namelist()[0]) as stream:
        records=[r.decode('ascii').strip().split(',') for r in stream if r.split(b',',1)[0].isdigit()]
    assert all(len(r)==8 for r in records)
    assert all((int(a[5]),int(a[0]))<(int(b[5]),int(b[0])) for a,b in zip(records,records[1:]))
    return receipt,records

class EndOfInitialWindow(Exception):
    pass

def qualify(item):
    receipt,rows=item
    start=int(datetime.fromisoformat(receipt['scheduled_utc']).timestamp()*1000)
    earlier=[r for r in rows if int(r[5])<start]
    assert rows and not earlier
    first=rows[0]
    horizon=int(first[5])+120_000
    window=[r for r in rows if start<=int(r[5])<horizon]
    assert int(first[0])==0
    opening=D(first[1])
    moments=[int(r[5]) for r in window]
    requests=[]
    class HistoricalHost:
        def __init__(self):
            self.now=moments[0]
            self.decimals=None
        def GetAccount(self):
            return {'Stocks':0}
        def GetCurrency(self):
            return receipt['symbol']
        def GetTicker(self):
            r=window[bisect_right(moments,self.now)-1] if requests else first
            return {'Last':D(r[1])}
        def SetPrecision(self,price,amount):
            assert (price,amount)==(1,0)
            self.decimals=amount
        def Buy(self,price,amount):
            self.record('buy','quote',price,amount)
        def Sell(self,price,amount):
            self.record('sell','base',price,amount)
        def record(self,side,unit,price,amount):
            assert price==-1 and self.decimals==0
            requests.append({'utc':timestamp(self.now),'side':side,'unit':unit,
                'unrounded':str(amount),'documented_rounded':str(amount.quantize(D(1),rounding=ROUND_DOWN))})
            return None
        def Sleep(self,ms):
            self.now+=ms
            if self.now>=horizon:
                raise EndOfInitialWindow
    fake=HistoricalHost()
    context={'exchange':fake,'XX':D(200),'Log':lambda *args:None,'Sleep':fake.Sleep}
    exec(compiled,context)
    returned=True
    try:
        context['main']()
    except EndOfInitialWindow:
        returned=False
    buys=[r for r in requests if r['side']=='buy']
    sales=[r for r in requests if r['side']=='sell']
    assert len(buys)==5 and len(sales)<=1
    assert bool(sales)==returned and (not sales or fake.now>=moments[0]+15000)
    positive=[r for r in buys if D(r['documented_rounded'])>0]
    if receipt['date'].startswith('2023'):
        assert 200<opening and not positive
        assert not sales or D(sales[0]['documented_rounded'])==0
    return {**receipt,'daily_aggregate_rows':len(rows),'rows_before_scheduled_open':len(earlier),
            'initial_two_minute_rows':len(window),'lowest_print_in_window':str(min(D(r[1]) for r in window)), 'first_print_delay_ms':int(first[5])-start,'first_print':{'aggregate_id':int(first[0]),
                'price':str(opening),'quantity':first[2],'first_trade_id':int(first[3]),
                'last_trade_id':int(first[4]),'utc':timestamp(int(first[5]))},
            'calls':requests,'positive_buy_requests_after_precision':len(positive),
            'source_returned_in_window':returned,
            'positive_requests_not_admitted_by_fixture':len(positive),
            'scope':'Zero initial inventory. Quantities and control flow only. No positive order is simulated as filled.'}

with ThreadPoolExecutor(max_workers=4) as pool:
    evidence=list(pool.map(qualify,pool.map(download,json.loads(plan.read_bytes()))))
steps=(1,2,4,8,16)
ratio=sum(D(1)/step for step in steps)
rounded_small_cases={k:sum((3*(k+1)-1)//step for step in steps) for k in (1,2)}
assert rounded_small_cases=={1:8,2:15} and ratio*4<D(8)
assert all(D(x['lowest_print_in_window'])>D(8) for x in evidence)
out={'id':1384,'results':[],'coverage':[[1384,
     'Pending · BTC and ETH launch transfers produce zero-sized orders',
     'Four dated price series match issuer checksums. At the BTC/FDUSD and ETH/FDUSD opens, the unmodified default 200 sizing produces five sub-unit quote amounts that truncate to zero under the documented FMZ live-adapter precision. The amount bound also shows that changing only the initial budget cannot cover a nonzero fixed sale at the observed BTC and ETH price levels. Original DAR execution remains unverified.']],
     'pinned_source':source,'pinned_source_sha256':sha256(raw).hexdigest(),
     'archive_plan_sha256':sha256(plan.read_bytes()).hexdigest(),
     'historical_checks':evidence,
     'inventory_bound':{'five_quote_amount_multipliers':['1','1/2','1/4','1/8','1/16'],
          'rounded_sale_base':'k = floor(a/3), where a = XX / opening last',
          'quote_spend_upper_bound_at_k_1_and_k_2':rounded_small_cases,
          'maximum_quote_per_requested_base_unit_at_k_ge_3':str(ratio*4),
          'necessary_ask_bound_for_full_sale':'At least one executable buy price must be at or below 8 quote units per base unit, even before fees.',
          'scope':'Each observed launch print exceeds 8. The archive supplies prints and no historical liquidity below that bound is asserted.'},
     'allowance_scope':'The official FMZ host documents automatic truncation in live exchange adapters and explicitly excludes SetPrecision from its own backtest. This offline fixture uses that documented live-call convention. It does not claim venue admission or directions for the native FMZ backtest.',
     'sources':{'fdusd_launch':'https://www.binance.com/en/support/announcement/detail/0e4155610e6f4e8bbaaa332545dc43a2',
                'usdc_launch':'https://www.binance.com/en/support/announcement/detail/360020702932',
                'fmz_precision':'https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision',
                'fmz_market_side':'https://www.fmz.com/syntax-guide/exchanges/cex/binance',
                'venue_quote_rule_history':'https://github.com/binance/binance-spot-api-docs/blob/master/CHANGELOG.md#2019-11-13',
                'venue_execution_data':'https://github.com/binance/binance-public-data'}}
(scratch/'round128-1384-launch-precision.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print([(x['symbol'],x['first_print']['price'],x['first_print']['utc'],x['positive_buy_requests_after_precision'],x['source_returned_in_window']) for x in evidence],flush=True)


