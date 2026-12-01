import calendar
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

out = Path(sys.argv[1])
target_us = 1669852860100000
filters = [{'channel':channel,'symbols':['btcusdt']} for channel in ('depth','depthSnapshot')]
params = urlencode({'from':'2022-12-01T00:00:00.000Z','offset':0,'sliceSize':2,'filters':json.dumps(filters,separators=(',',':'))})
url = 'https://api.tardis.dev/v1/data-feeds/binance?' + params
body_file = out/'binance-btc-depth-prefix.ndjson'

def iso_us(value):
    seconds,fraction = value.rstrip('Z').partition('.')[::2]
    return calendar.timegm(datetime.fromisoformat(seconds).timetuple())*1_000_000 + int(fraction.ljust(6,'0')[:6])

with urlopen(Request(url,headers={'Accept-Encoding':'gzip','User-Agent':'archive-verification/1.0'}),timeout=16) as response:
    assert response.headers.get('Content-Encoding')=='gzip'
    receipt={'url':url,'status':response.status,'content_encoding':response.headers['Content-Encoding'],'target_arrival_us':target_us}
    seen = {}
    with gzip.GzipFile(fileobj=response) as incoming, body_file.open('wb') as output:
        last = None
        while not last or last <= target_us:
            line=incoming.readline(524289)
            if not line:
                break
            assert len(line) <= 524288 and output.tell()+len(line) <= 3_000_000
            output.write(line)
            if not line.strip():
                seen['disconnect']=seen.get('disconnect',0)+1
                continue
            t,text=line.split(b' ',1)
            local_us = iso_us(t.decode())
            assert last is None or last <= local_us
            last = local_us
            data=json.loads(text)
            ch=data.get('stream','none')
            seen[ch]=seen.get(ch,0)+1
            if seen[ch]==1:
                print(t.decode(),ch,list(data),list(data.get('data',{})))
        receipt.update(last_capture_us=last,channels=seen)
assert last > target_us, 'Archive did not bracket target'
payload=body_file.read_bytes()
receipt.update(bytes=len(payload),sha256=hashlib.sha256(payload).hexdigest())
(out/'bounded-capture.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt))
