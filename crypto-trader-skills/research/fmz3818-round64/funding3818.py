"""Recover the pre-settlement rate and available derivative mark without future data."""
import csv,gzip,hashlib,json
from datetime import datetime,timezone
from pathlib import Path
p=Path(__file__).parent/'2021-07-01'
coins=('BTC','ETH','TRX','LTC')
day=int(datetime(2021,7,1,tzinfo=timezone.utc).timestamp()*10**6)
clocks={day+i*3600*10**6 for i in (8,16)}
schedule={str(at//1000):[] for at in sorted(clocks)}
for coin in coins:
    s=coin+'-USDT-SWAP'; f=p/f'{s}-funding.csv.gz'
    rates={}; marks={}
    with gzip.open(f,'rt',newline='') as fh:
        for row in csv.DictReader(fh):
            assert row['exchange']=='okex-swap' and row['symbol']==s
            ex,loc=int(row['timestamp']),int(row['local_timestamp'])
            available=max(ex,loc)
            for at in clocks:
                if available>at: continue
                if row['funding_timestamp']==str(at) and row['funding_rate'] and (at not in rates or available>=rates[at][0]):
                    rates[at]=(available,ex,row['funding_rate'])
                if row['mark_price'] and (at not in marks or available>=marks[at][0]):
                    marks[at]=(available,ex,row['mark_price'])
    for at in sorted(clocks):
        ra=rates[at]; ma=marks[at]
        assert max(at-ra[0],at-ma[0])<=10_000_000,(s,at,ra,ma)
        schedule[str(at//1000)].append({'symbol':s,'funding_rate':ra[2],'rate_visible_us':ra[0],
            'mark_price':ma[2],'mark_visible_us':ma[0],'archive_sha256':hashlib.file_digest(f.open('rb'),'sha256').hexdigest()})
(p/'funding3818.json').write_text(json.dumps(schedule,indent=2)+'\n')
print(json.dumps(schedule))
