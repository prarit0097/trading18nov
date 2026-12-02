from bisect import bisect_right
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
import csv, gzip, hashlib, json, sys

root = Path(sys.argv[1])
source = Path(sys.argv[2]); source_pin = '4ab6bfcaef5ef9bae7dba270d7237d94507e360e759b50505dcafc4fc81ae61a'
assert hashlib.sha256(source.read_bytes()).hexdigest() == source_pin
source_text = source.read_text(encoding='utf-8')
assert 'sell1<=lowest20' in source_text and 'buy1>=highest20' in source_text and 'var wait_ms=3000;' in source_text
candles_path = root / 'turtle-quarter-daily.body'
quote_path = root / 'BTC-USD-260925.csv.gz'
quote_pin='ffc93b72088a1bd83c5a8b9d86300afcb4cc1612bc24541d189f5c0bd7b4dab5'
candle_pin='d71d791946d40e8c279df3187ec67ee0426e5150c63e1b09bd4eca712e1a6fe9'
assert hashlib.sha256(candles_path.read_bytes()).hexdigest() == candle_pin
assert hashlib.sha256(quote_path.read_bytes()).hexdigest() == quote_pin
start = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp()) * 1_000_000
day = 86400000
candles = list(reversed(json.loads(candles_path.read_bytes())['data']))
assert len(candles)==51 and all(row[-1]=='1' for row in candles)
assert [int(row[0]) for row in candles]==list(range(start//1000-51*day,start//1000,day))
limits = [(max(D(x[2]) for x in xs), min(D(x[3]) for x in xs)) for xs in (candles[-20:],candles[-21:-1])]
assert limits[0]==limits[1]
high,low = limits[0]
quotes=[]; clocks=[]
with gzip.open(quote_path,'rt',encoding='ascii') as stream:
    for row in csv.DictReader(stream):
        assert row['symbol']=='BTC-USD-260925' and row['exchange']=='okex-futures'
        event,receipt=int(row['timestamp']),int(row['local_timestamp'])
        if not start<=receipt<start+day*1000: continue
        assert event<=receipt
        bid,ask=D(row['bid_price']),D(row['ask_price'])
        assert 0<bid<=ask and min(D(row['ask_amount']),D(row['bid_amount']))>0
        quotes.append((event,receipt,bid,ask,row['bid_amount'],row['ask_amount']))
        clocks.append(receipt)
assert all(a<=b for a,b in zip(clocks,clocks[1:]))
long=[]; short=[]; polls=0
for t in range(start+3_000_000,start+day*1000,3_000_000):
    i=bisect_right(clocks,t)-1; assert i>=0
    event,receipt,bid,ask,bid_size,ask_size=quotes[i]
    witness=dict(poll_utc=datetime.fromtimestamp(t/1e6,timezone.utc).isoformat(),exchange_us=event,receipt_us=receipt,bid=str(bid),ask=str(ask),bid_contracts=bid_size,ask_contracts=ask_size)
    if ask<=low: long.append(witness)
    if bid>=high: short.append(witness)
    polls+=1
assert (polls,len(long),len(short))==(28799,29,0)
report={'round':132,'id':4855,'coverage':[[4855,'Pending · dated BTC daily Turtle entry gate verified','Fifty-one confirmed OKX UTC daily candles and the full July 1 BTC quarter quote tape produce 29 long entry-gate polls and zero short polls. The first ask is 58,398.9 against a 58,420.2 20-day low, with 0.7 contracts displayed. The original botvs_tools library, accepted size, fees and settled lifecycle remain unavailable.']],'results':[],
        'clock_scope':'July 1, 2026 UTC, 00:00:03 to 23:59:57, independent 3-second latest receipt quote clocks. Only previous completed UTC days enter the gate.',
        'parameters':'The author explicitly supports daily and other host periods. D1 UTC and dated September BTC/USD quarter were fixed for this separate lane before screening. Both treatments of the most recent completed candle return the same extrema in this window.',
        'lowest20':str(low),'highest20':str(high),'polls':polls,'long_gate_polls':len(long),'short_gate_polls':len(short),'first_long':long[0],
        'sources':{'source_pin':source_pin,'fmz':'https://www.fmz.com/strategy/157372','okx_daily':{'url':'https://tr.okx.com/api/v5/market/history-candles?instId=BTC-USD-260925&bar=1Dutc&after=1782864000000&before=1778371200000&limit=60','sha256':candle_pin},'quote':{'url':'https://datasets.tardis.dev/v1/okex-futures/quotes/2026/07/01/BTC-USD-260925.csv.gz','sha256':quote_pin}},
        'limitation':'Market inputs demonstrate a gate crossing, before sizing or calling the missing Botvstools library. Original BTC preset, host period and returned fill state are unknown. No synthetic fallback was used to infer any order, fill or close. Displayed quantity gives no proof of account execution.'}
name=root/'round132-4855-btc-daily-gate.json'; name.write_bytes((json.dumps(report,indent=2,ensure_ascii=False)+'\n').encode()); print(hashlib.sha256(name.read_bytes()).hexdigest(),name.stat().st_size,report['first_long'])
