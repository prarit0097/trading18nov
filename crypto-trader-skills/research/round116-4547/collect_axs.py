from concurrent.futures import ThreadPoolExecutor
from gzip import decompress
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import sys

root = Path(__file__).resolve().parent
quotes = [{'channel': channel, 'symbols': ['axsusdt']} for channel in ('bookTicker', 'trade')]
depth = [{'channel': channel, 'symbols': ['axsusdt']} for channel in ('depthSnapshot', 'depth')]
continuation = 'continuation' in sys.argv[1:]
quote_offsets = (180,195,210,225,240,255,270,285) if continuation else (120,135,150,165)
quote_plans = [(minute, 1, quotes) for minute in quote_offsets]
depth_windows = ((121,286),) if continuation else ((31,90),(91,121))
depth_plans = [(start, min(10, stop-start), depth)
               for first,stop in depth_windows for start in range(first, stop, 10)]

def capture(plan):
    offset,minutes,filters=plan
    query=urlencode(dict(from_='2022-06-01',offset=offset,sliceSize=minutes,
                         filters=json.dumps(filters,separators=(',',':')))).replace('from_=','from=',1)
    url='https://api.tardis.dev/v1/data-feeds/binance-futures?'+query
    mode='quote' if filters is quotes else 'depth'
    path=root/f'tardis-axsusdt-20220601-{mode}{offset:03}-{offset+minutes-1:03}.jsonl'
    if path.exists():
        blob=path.read_bytes()
        assert blob and blob.endswith(b'\n')
    else:
        with urlopen(Request(url,headers={'Accept-Encoding':'gzip'}),timeout=22) as response:
            compressed=response.read(16_000_001)
            assert response.status==200 and 0<len(compressed)<16_000_001
            gzip=response.headers.get('Content-Encoding')=='gzip'
        blob=decompress(compressed) if gzip else compressed
        assert 0<len(blob)<80_000_000 and blob.endswith(b'\n')
        tmp=path.with_suffix('.part')
        tmp.write_bytes(blob)
        tmp.replace(path)
    record={'file':path.name,'url':url,'offset_min':offset,'span_min':minutes,
            'channels':[item['channel'] for item in filters],
            'bytes':len(blob),'sha256':sha256(blob).hexdigest()}
    print(path.name,len(blob),record['sha256'],flush=True)
    return record

def save(mode,rows):
    raw=(json.dumps(rows,indent=2)+'\n').encode()
    (root/f'axs-{mode}-manifest.json').write_bytes(raw)
    print('manifest',mode,sha256(raw).hexdigest(),flush=True)

with ThreadPoolExecutor(max_workers=5) as pool:
    save('quotes-continuation' if continuation else 'quotes',list(pool.map(capture,quote_plans)))
    save('depth-continuation' if continuation else 'depth',list(pool.map(capture,depth_plans)))

