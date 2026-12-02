from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import UTC,date,datetime
from hashlib import sha256
from io import TextIOWrapper
import gzip,json,sys
from pathlib import Path
from urllib.request import Request,urlopen

scratch=Path(sys.argv[1])
day=date.fromisoformat(sys.argv[2]) if len(sys.argv)>2 else date(2023,12,1)
hours=int(sys.argv[3]) if len(sys.argv)>3 else 4
assert 1<=hours<=24
step=5_000_000
start=int(datetime(day.year,day.month,day.day,tzinfo=UTC).timestamp()*1_000_000)
end=start+hours*3600*1_000_000-(step if hours==24 else 0)
def stage(symbol):
    url=f'https://datasets.tardis.dev/v1/binance-futures/quotes/{day.strftime('%Y/%m/%d')}/{symbol}USDT.csv.gz'
    observations=[]
    previous=None
    clock=start+step
    seen=0
    with urlopen(Request(url,headers={'User-Agent':'historical-research/1.0'}),timeout=35) as response:
        etag=response.headers.get('ETag')
        with gzip.GzipFile(fileobj=response) as payload:
            for row in csv.DictReader(TextIOWrapper(payload,encoding='ascii',newline='')):
                at=int(row['local_timestamp'])
                assert int(row['timestamp'])<=at and (previous is None or int(previous['local_timestamp'])<=at)
                while clock<at and clock<=end:
                    observations.append({'decision_us':clock,'quote':previous})
                    clock+=step
                if clock>end:
                    break
                previous=row
                seen+=1
                assert seen<5_000_000
    assert clock>end and len(observations)==(end-start)//step
    body=(json.dumps(observations,separators=(',',':'))+'\n').encode()
    output=scratch/f'{symbol}-sampled.json'
    output.write_bytes(body)
    report={'symbol':symbol,'url':url,'etag':etag,'rows_scanned':seen,'observations':len(observations),
            'sample_sha256':sha256(body).hexdigest(),'file':output.name}
    print(report,flush=True)
    return report
with ThreadPoolExecutor(max_workers=2) as pool:
    report=list(pool.map(stage,('BTC','ETH')))
(scratch/('december-tape-receipts.json' if day==date(2023,12,1) else 'june-full-tape-receipts.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


