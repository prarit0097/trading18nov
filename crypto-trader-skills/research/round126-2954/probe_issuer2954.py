from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

root=Path(sys.argv[1])
def probe(trigger):
    day=trigger['day']
    url=f'https://data.binance.vision/data/futures/um/daily/bookTicker/BTCUSDT/BTCUSDT-bookTicker-{day}.zip.CHECKSUM'
    try:
        with urlopen(url,timeout=12) as res:
            line=res.read(512).decode('ascii')
        value=line.split()[0]
        assert len(value)==64 and int(value,16)>=0
        return {'day':day,'url':url,'http':200,'sha256':value}
    except HTTPError as exc:
        return {'day':day,'url':url,'http':exc.code}
    except (URLError,TimeoutError) as exc:
        return {'day':day,'url':url,'error':type(exc).__name__}
with ThreadPoolExecutor(max_workers=4) as pool:
    report=list(pool.map(probe,json.loads((root/'later-triggers.json').read_bytes())))
(root/'later-issuer-quote-probe.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print([(x['day'],x.get('http'),x.get('error')) for x in report],flush=True)
