from bisect import bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import gzip
from hashlib import sha256
from io import StringIO
from itertools import product
import json
from pathlib import Path
from urllib.request import urlopen

STEP = 16
TICK = 1_000_000
DAYS = ('2021-07-01','2021-08-01')
FAMILIES = ('binance-futures','binance-delivery')
ASSETS = ('BTC','ETH')

def extract(spec):
    day, family, asset = spec
    symbol = asset + ('USDT' if family == FAMILIES[0] else 'USD_PERP')
    url = f"https://datasets.tardis.dev/v1/{family}/liquidations/{day.replace('-', '/')}/{symbol}.csv.gz"
    with urlopen(url, timeout=18) as response:
        raw = response.read(2_000_001)
    assert len(raw) <= 2_000_000
    day_start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())
    times, sides = [], []
    zero_fields=Counter()
    for row in csv.DictReader(StringIO(gzip.decompress(raw).decode('ascii'))):
        exchange_clock = int(row['timestamp'])
        capture_clock = int(row['local_timestamp'])
        assert row['exchange'] == family and row['symbol'] == symbol
        assert row['side'] in ('buy','sell')
        for field in ('amount','price'):
            value=Decimal(row[field])
            assert value >= 0, (spec,row)
            if value == 0:
                zero_fields[field] += 1
        assert exchange_clock <= capture_clock and day_start*TICK <= capture_clock < (day_start+86400)*TICK
        times.append(capture_clock)
        sides.append(row['side'])
    assert times and times == sorted(times)
    return spec, (times, sides, {'url':url,'symbol':symbol,'rows':len(times),
                                'first_recv_us':times[0],'last_recv_us':times[-1],'zero_value_fields':dict(zero_fields),'sha256':sha256(raw).hexdigest()})

def decisions(times,sides,polls):
    out = []
    prior = -1
    for second in polls:
        position = bisect_right(times, second*TICK)-1
        out.append(sides[position] if position > prior else '-')
        prior = position
    return out

def streaming(times,sides,polls):
    pos = 0
    out = []
    for second in polls:
        side = '-'
        while pos < len(times) and times[pos] <= second*TICK:
            side = sides[pos]
            pos += 1
        out.append(side)
    return out

with ThreadPoolExecutor(max_workers=4) as pool:
    data = dict(pool.map(extract,product(DAYS,FAMILIES,ASSETS)))

summary = {}
for day,asset in product(DAYS,ASSETS):
    pair = [data[day,family,asset] for family in FAMILIES]
    # Reset both buffers at the start of the common observed interval.
    begin = max(ts[0] for ts,_,_ in pair)
    end = min(ts[-1] for ts,_,_ in pair)
    clipped = []
    for ts, sides, receipt in pair:
        keep=[(t,s) for t,s in zip(ts,sides,strict=True) if begin <= t <= end]
        clipped.append(tuple(zip(*keep,strict=True)))
    phases = []
    for phase in range(STEP):
        polls=range((begin+TICK-1)//TICK+phase,end//TICK+1,STEP)
        states=[decisions(ts,d,polls) for ts,d in clipped]
        assert states == [streaming(ts,d,polls) for ts,d in clipped]
        counts=Counter(zip(*states,strict=True))
        phases.append({'seconds_offset':phase,'polls':len(polls),
                       'linear_only':sum(counts[s,'-'] for s in ('buy','sell')),
                       'inverse_only':sum(counts['-',s] for s in ('buy','sell')),
                       'both_opposite':counts['buy','sell']+counts['sell','buy'],
                       'both_same':counts['buy','buy']+counts['sell','sell']})
    summary[f'{day}:{asset}']={'common_interval_receipt_micros':[begin,end],'phases':phases}
assert all(min(p['linear_only']+p['inverse_only']+p['both_opposite'] for p in x['phases'])>0 for x in summary.values())
assert any(p['both_opposite'] for x in summary.values() for p in x['phases'])
report={'round':160,'strategy_id':4756,
        'coverage':[[4756,'Pending · source signal routing diverges across two dated captures',
                     'July and August 2021 Binance BTC and ETH liquidation archives produce different source decisions at every tested poll phase. Some simultaneous messages give opposite sides. USD-M and COIN-M are materially different signal inputs. The original template, balance-to-stream binding and closed ledger remain unresolved.']],
        'results':[], 'upstream_strategy':'https://www.fmz.com/strategy/323894',
        'polling_reference':'https://www.fmz.com/syntax-guide/fun/network/dial',
        'archive_reference':'https://docs.tardis.dev/downloadable-csv-files',
        'scope':'Compare latest message received at each 16-second poll on common observed intervals, with empty starting buffers and no prior carry. Each capture is rechecked by binary-search and independent streaming evaluation. Buy prints imply a short strategy signal and sell prints imply long. This tests transport input differences. No helpers, order admission, account data or fills are simulated.',
        'raw_receipts':{':'.join(k):v[2] for k,v in data.items()},'comparisons':summary}
out=Path(__file__).with_name('round160-4756-paired-liquidation-polls.json')
out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
for key,value in summary.items():
    print(key,'opposite poll minimum / maximum',min(p['both_opposite'] for p in value['phases']),max(p['both_opposite'] for p in value['phases']))
print(sha256(out.read_bytes()).hexdigest())
