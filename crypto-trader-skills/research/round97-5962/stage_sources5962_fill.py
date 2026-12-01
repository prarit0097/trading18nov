from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import sha256
import requests,json
base='https://raw.githubusercontent.com/hummingbot/hummingbot/3351adad0a09f6a57a202219d3e52fe794672421/'
ft='https://data.binance.vision/data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2025-03.zip'
u={
 'binance_perpetual_utils.py':base+'hummingbot/connector/derivative/binance_perpetual/binance_perpetual_utils.py',
 'connector_base.pyx':base+'hummingbot/connector/connector_base.pyx',
 'BTCUSDT-fundingRate-2025-03.zip':ft,
 'BTCUSDT-fundingRate-2025-03.zip.CHECKSUM':ft+'.CHECKSUM',
 'dated-exchangeinfo-cdx.json':'https://web.archive.org/cdx/search/cdx?url=fapi.binance.com/fapi/v1/exchangeInfo&from=2024&to=2025&output=json&filter=statuscode:200',
 'btc-exchangeinfo-current.json':'https://fapi.binance.com/fapi/v1/exchangeInfo',
}

def get(x):
 n,url=x
 r=requests.get(url,timeout=14); q={'url':r.url,'status':r.status_code,'sha256':sha256(r.content).hexdigest()}
 Path(n).write_bytes(r.content)
 return n,q

with ThreadPoolExecutor(max_workers=6) as ex:s=dict(ex.map(get,u.items()))
Path('execution-sources5962-r99.json').write_text(json.dumps(s,indent=2)+'\n',encoding='utf-8')
print(s)
